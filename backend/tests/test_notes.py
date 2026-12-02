"""Notes : contexte, transactions et routes HTTP sur bases temporaires."""

from note_fixtures import plain_note
from aninote.models.note_content import NoteContent
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.dossier import DossierCreate
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.models.note import NoteBase, NoteCreateRequest, NoteStaffLinkRequest
from aninote.models.staff.staff import StaffAttachRequest
from aninote.storage import dossiers, notes, sources, staff
from aninote.storage.database import open_database


class NoteStorageTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "notes.sqlite3"
        self.dossier = dossiers.create_dossier(DossierCreate.model_validate({
            "name": "Franchise fictive", "anime_entries": [
                {"anilist_id": 1001, "title": "Saison 1"}, {"anilist_id": 1002, "title": "Saison 2"},
            ],
        }), path=self.path)
        self.dossier = staff.attach_staff(self.dossier.franchise.id, self.dossier.anime_entries[0].anime_entry.id,
                                         StaffAttachRequest(name="Animator"), path=self.path)
        self.franchise_id = self.dossier.franchise.id
        self.anime_id = self.dossier.anime_entries[0].anime_entry.id
        self.staff_id = self.dossier.staff[0].id
        self.source = sources.create_source(self.franchise_id, SourceCreateRequest(
            url="https://example.com/article", title="Article", anime_entry_id=self.anime_id,
        ), path=self.path)

    def create(self, **fields):
        return notes.create_note(self.franchise_id, NoteCreateRequest(
            **{"category": "misc", "content": plain_note("  Texte personnel\n"), **fields},
        ), path=self.path)

    def test_creation_modification_relecture_et_dates(self):
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z'")
        created = self.create(source_id=self.source.id)
        self.assertEqual(created.anime_entry_id, self.anime_id)
        self.assertEqual(created.content.plain_text, "  Texte personnel\n")
        with open_database(self.path) as connection:
            connection.execute("UPDATE notes SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?", (created.id,))
        edited = notes.update_note(self.franchise_id, created.id, NoteBase(
            category="animation", title="Analyse", content=plain_note("  Nouvelle note\n\n"),
        ), path=self.path)
        self.assertEqual(edited.created_at, created.created_at)
        self.assertEqual(edited.source_id, self.source.id)
        self.assertEqual(edited.anime_entry_id, self.anime_id)
        self.assertEqual(edited.content.plain_text, "  Nouvelle note\n\n")
        self.assertGreater(edited.updated_at.year, 2000)
        dossier = dossiers.get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(dossier.notes, [edited])
        self.assertGreater(dossier.franchise.updated_at.year, 2000)

    def test_notes_generales_et_sources_generales_restent_generales(self):
        general = sources.create_source(self.franchise_id, SourceCreateRequest(
            url="https://example.com/general", title="Général",
        ), path=self.path)
        self.assertIsNone(self.create().anime_entry_id)
        self.assertIsNone(self.create(source_id=general.id).anime_entry_id)
        with self.assertRaises(notes.NoteContextError):
            self.create(source_id=general.id, anime_entry_id=self.anime_id)

    def test_contexte_invalide_annule_toute_ecriture(self):
        other = dossiers.create_dossier(DossierCreate.model_validate({
            "name": "Autre", "anime_entries": [{"anilist_id": 2001, "title": "Autre œuvre"}],
        }), path=self.path)
        other = staff.attach_staff(other.franchise.id, other.anime_entries[0].anime_entry.id,
                                   StaffAttachRequest(name="Autre personne"), path=self.path)
        other_source = sources.create_source(other.franchise.id, SourceCreateRequest(
            url="https://example.com/other", title="Autre",
        ), path=self.path)
        before = dossiers.get_dossier(self.franchise_id, path=self.path)
        for fields in (
            {"anime_entry_id": other.anime_entries[0].anime_entry.id},
            {"source_id": other_source.id}, {"source_id": 9999},
            {"source_id": self.source.id, "anime_entry_id": self.dossier.anime_entries[1].anime_entry.id},
            {"staff_id": other.staff[0].id}, {"staff_id": 9999}, {"category": "staff"},
        ):
            with self.subTest(fields=fields), self.assertRaises(notes.NoteContextError):
                self.create(**fields)
        self.assertEqual(dossiers.get_dossier(self.franchise_id, path=self.path), before)

    def test_unicite_staff_et_modification_protegent_la_note_existante(self):
        fields = {"anime_entry_id": self.anime_id, "staff_id": self.staff_id}
        first = self.create(category="staff", **fields)
        second = self.create(**fields)
        with self.assertRaises(notes.NoteContextError):
            self.create(category="staff", **fields)
        with self.assertRaises(notes.NoteContextError):
            notes.update_note(self.franchise_id, second.id, NoteBase(category="staff", content=plain_note("Doublon")), path=self.path)
        edited = notes.update_note(self.franchise_id, first.id, NoteBase(category="staff", content=plain_note("Correction")), path=self.path)
        self.assertEqual(edited.content.plain_text, "Correction")
        self.assertEqual(len(dossiers.get_dossier(self.franchise_id, path=self.path).notes), 2)

    def test_suppression_retire_references_et_libere_source(self):
        note = self.create(source_id=self.source.id)
        with open_database(self.path) as connection:
            connection.execute("INSERT INTO note_staff_links VALUES (?, ?)", (note.id, self.staff_id))
        with self.assertRaises(sources.SourceInUseError):
            sources.delete_source(self.franchise_id, self.source.id, path=self.path)
        notes.delete_note(self.franchise_id, note.id, path=self.path)
        dossier = dossiers.get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(dossier.notes, [])
        self.assertEqual(dossier.note_staff_links, [])
        sources.delete_source(self.franchise_id, self.source.id, path=self.path)

    def test_note_referencee_ne_peut_pas_devenir_note_staff(self):
        note = self.create(source_id=self.source.id, staff_id=self.staff_id)
        with open_database(self.path) as connection:
            connection.execute("INSERT INTO note_staff_links VALUES (?, ?)", (note.id, self.staff_id))
        with self.assertRaises(notes.NoteContextError):
            notes.update_note(self.franchise_id, note.id, NoteBase(category="staff", content=plain_note("Personnel")), path=self.path)
        self.assertEqual(dossiers.get_dossier(self.franchise_id, path=self.path).notes[0].category, "misc")


    def test_associations_multiples_sans_copie_et_note_personnelle(self):
        note = self.create(source_id=self.source.id)
        first = notes.add_staff_link(self.franchise_id, note.id, NoteStaffLinkRequest(staff_name="Nouvelle personne"), path=self.path)
        second = notes.add_staff_link(self.franchise_id, note.id, NoteStaffLinkRequest(staff_id=self.staff_id), path=self.path)
        dossier = dossiers.get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(len(dossier.notes), 1)
        self.assertEqual(len(dossier.note_staff_links), 2)
        self.assertIn(first.staff.id, {member.id for member in dossier.staff})
        with self.assertRaises(notes.NoteLinkConflictError):
            notes.add_staff_link(self.franchise_id, note.id, NoteStaffLinkRequest(staff_id=second.staff.id), path=self.path)
        personal = self.create(category="staff", anime_entry_id=self.anime_id, staff_id=first.staff.id)
        notes.remove_staff_link(self.franchise_id, note.id, first.staff.id, path=self.path)
        dossier = dossiers.get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(len(dossier.notes), 2)
        self.assertEqual(len(dossier.note_staff_links), 1)
        self.assertIn(personal, dossier.notes)
        self.assertIn(first.staff.id, {member.id for member in dossier.staff})

    def test_association_refuse_note_personnelle_et_personne_hors_dossier(self):
        personal = self.create()
        with self.assertRaises(notes.NoteContextError):
            notes.add_staff_link(self.franchise_id, personal.id, NoteStaffLinkRequest(staff_name="Ne pas créer"), path=self.path)
        documentary = self.create(source_id=self.source.id)
        with open_database(self.path) as connection:
            foreign_id = connection.execute("INSERT INTO staff (name) VALUES ('Hors dossier') RETURNING id").fetchone()["id"]
            before = connection.execute("SELECT COUNT(*) FROM staff").fetchone()[0]
        with self.assertRaises(notes.NoteContextError):
            notes.add_staff_link(self.franchise_id, documentary.id, NoteStaffLinkRequest(staff_id=foreign_id), path=self.path)
        with patch("aninote.storage.notes.touch_dossier", side_effect=RuntimeError("Échec simulé")):
            with self.assertRaises(RuntimeError):
                notes.add_staff_link(self.franchise_id, documentary.id, NoteStaffLinkRequest(staff_name="À annuler"), path=self.path)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM staff").fetchone()[0], before)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM note_staff_links").fetchone()[0], 0)

    def test_noms_identiques_ne_fusionnent_pas_les_personnes(self):
        note = self.create(source_id=self.source.id)
        first = notes.add_staff_link(self.franchise_id, note.id, NoteStaffLinkRequest(staff_name="Homonyme"), path=self.path)
        second = notes.add_staff_link(self.franchise_id, note.id, NoteStaffLinkRequest(staff_name="Homonyme"), path=self.path)
        self.assertNotEqual(first.staff.id, second.staff.id)


class NoteApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "api.sqlite3"
        dossier = dossiers.create_dossier(DossierCreate.model_validate({
            "name": "HTTP", "anime_entries": [{"anilist_id": 1001, "title": "Œuvre"}],
        }), path=self.path)
        self.franchise_id = dossier.franchise.id
        self.base = f"/dossiers/{self.franchise_id}/notes"
        for module, operation in ((notes, "create_note"), (notes, "update_note"), (notes, "delete_note"),
                                  (notes, "add_staff_link"), (notes, "remove_staff_link"),
                                  (dossiers, "get_dossier")):
            original = getattr(module, operation)
            self.enterContext(patch.object(module, operation, partial(original, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ))

    async def test_parcours_http_complet(self):
        created = await self.api.post(self.base, json={"category": "animation", "content": plain_note("  Analyse\n")})
        self.assertEqual(created.status_code, 201)
        note = created.json()
        self.assertEqual(NoteContent.model_validate(note["content"]).plain_text, "  Analyse\n")
        edited = await self.api.put(f"{self.base}/{note['id']}", json={"category": "misc", "content": plain_note("Corrigé")})
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["created_at"], note["created_at"])
        reread = await self.api.get(f"/dossiers/{self.franchise_id}")
        self.assertEqual(reread.json()["notes"], [edited.json()])
        deleted = await self.api.delete(f"{self.base}/{note['id']}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual((await self.api.delete(f"{self.base}/{note['id']}")).status_code, 404)

    async def test_validation_et_absences(self):
        for body in (
            {"category": "misc", "content": plain_note(" \n\t")}, {"category": "unknown", "content": plain_note("Texte")},
            {"category": "staff", "content": plain_note("Texte")},
            {"category": "misc", "content": plain_note("Texte"), "source_id": 999},
            {"category": "misc", "content": plain_note("Texte"), "anime_entry_id": 2**63},
        ):
            with self.subTest(body=body):
                response = await self.api.post(self.base, json=body)
                self.assertEqual(response.status_code, 422)
                self.assertIsInstance(response.json()["detail"], list)
        payload = {"category": "misc", "content": plain_note("Texte")}
        self.assertEqual((await self.api.post("/dossiers/999/notes", json=payload)).status_code, 404)
        self.assertEqual((await self.api.put(f"{self.base}/999", json=payload)).status_code, 404)
        created = (await self.api.post(self.base, json=payload)).json()
        self.assertEqual((await self.api.put(f"{self.base}/{created['id']}", json={**payload, "source_id": 1})).status_code, 422)
        self.assertEqual((await self.api.delete(f"/dossiers/999/notes/{created['id']}")).status_code, 404)

    async def test_associations_http_et_contexte_general(self):
        source = sources.create_source(self.franchise_id, SourceCreateRequest(url="https://example.com/", title="Général"), path=self.path)
        note = (await self.api.post(self.base, json={"category": "misc", "content": plain_note("Texte unique"), "source_id": source.id})).json()
        base = f"{self.base}/{note['id']}/staff-links"
        for body in ({}, {"staff_id": 1, "staff_name": "Deux choix"}, {"staff_name": "  "}):
            self.assertEqual((await self.api.post(base, json=body)).status_code, 422)
        assigned = await self.api.post(base, json={"staff_name": "Personne locale"})
        self.assertEqual(assigned.status_code, 201)
        member = assigned.json()["staff"]
        self.assertEqual((await self.api.post(base, json={"staff_id": member["id"]})).status_code, 409)
        dossier = (await self.api.get(f"/dossiers/{self.franchise_id}")).json()
        self.assertEqual(len(dossier["notes"]), 1)
        self.assertIsNone(dossier["notes"][0]["anime_entry_id"])
        self.assertEqual(dossier["staff"], [member])
        self.assertEqual((await self.api.delete(f"{base}/{member['id']}")).status_code, 204)
        self.assertEqual((await self.api.delete(f"{base}/{member['id']}")).status_code, 404)
        self.assertEqual((await self.api.post(f"{self.base}/999/staff-links", json={"staff_name": "Absent"})).status_code, 404)
