"""Lecture globale d’une personne, sans fusion des notes ni crédits inventés."""

from note_fixtures import plain_note
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.dossier import DossierCreate
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.models.note import NoteCreateRequest, NoteStaffLinkRequest
from aninote.models.staff.staff import CreditBase, StaffAttachRequest
from aninote.storage import dossiers, notes, sources, staff
from aninote.storage.database import open_database
from test_dossier_storage import example_draft


class StaffDetailTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "staff-detail.sqlite3"
        first = dossiers.create_dossier(example_draft(), path=self.path)
        self.fid = first.franchise.id
        self.aid, self.other_aid = [entry.anime_entry.id for entry in first.anime_entries]
        first = staff.attach_staff(self.fid, self.aid, StaffAttachRequest(name="Personne étudiée"), path=self.path)
        self.sid = first.staff[0].id
        first = staff.attach_staff(self.fid, self.aid, StaffAttachRequest(name="Autre personne"), path=self.path)
        self.other_sid = next(member.id for member in first.staff if member.id != self.sid)
        for credit in (CreditBase(role="Storyboard", scope="episodes", episode_numbers=[3, 1, 2]),
                       CreditBase(role="Animation", scope="sequence", sequence_label="Opening")):
            staff.write_credit(self.fid, self.aid, self.sid, credit, path=self.path)
        staff.write_credit(self.fid, self.aid, self.other_sid, CreditBase(role="Réalisation"), path=self.path)
        second = dossiers.create_dossier(DossierCreate(name="Deuxième dossier", anime_entries=example_draft().anime_entries), path=self.path)
        self.second_fid = second.franchise.id
        staff.attach_staff(self.second_fid, self.aid, StaffAttachRequest(staff_id=self.sid), path=self.path)
        staff.attach_staff(self.second_fid, self.other_aid, StaffAttachRequest(staff_id=self.sid), path=self.path)
        self.personal_notes = []
        for fid in (self.fid, self.second_fid):
            self.personal_notes.append(notes.create_note(fid, NoteCreateRequest(
                anime_entry_id=self.aid, staff_id=self.sid, category="staff",
                content=plain_note(f"  Note du dossier {fid}.\n    Texte conservé.\n")), path=self.path))

        source = sources.create_source(self.fid, SourceCreateRequest(
            anime_entry_id=self.aid, title="Article de travail", url="https://example.com/article"), path=self.path)
        self.article_note = notes.create_note(self.fid, NoteCreateRequest(
            source_id=source.id, staff_id=self.sid, category="misc", content=plain_note("Mention documentaire partagée")), path=self.path)
        for sid in (self.sid, self.other_sid):
            notes.add_staff_link(self.fid, self.article_note.id, NoteStaffLinkRequest(staff_id=sid), path=self.path)
        general = sources.create_source(self.second_fid, SourceCreateRequest(
            title="Source générale", url="https://example.com/general"), path=self.path)
        self.general_note = notes.create_note(self.second_fid, NoteCreateRequest(
            source_id=general.id, category="misc", content=plain_note("Mention générale sans saison")), path=self.path)
        notes.add_staff_link(self.second_fid, self.general_note.id, NoteStaffLinkRequest(staff_id=self.sid), path=self.path)
        self.source_ids = {source.id, general.id}

        unrelated = dossiers.create_dossier(DossierCreate(name="Sans cette personne", anime_entries=example_draft().anime_entries), path=self.path)
        self.unrelated_fid = unrelated.franchise.id
        ignored = sources.create_source(self.fid, SourceCreateRequest(
            anime_entry_id=self.aid, title="Sans rapport", url="https://example.com/other"), path=self.path)
        self.ignored_note = notes.create_note(self.fid, NoteCreateRequest(
            source_id=ignored.id, staff_id=self.other_sid, category="misc", content=plain_note("Concerne seulement l’autre personne")), path=self.path)
        for name in ("get_staff_detail", "list_staff", "list_staff_gallery"):
            self.enterContext(patch.object(staff, name, partial(getattr(staff, name), path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))

    async def test_full_profile_keeps_shared_credits_unique_and_personal_contexts_distinct(self):
        response = await self.api.get(f"/staff/{self.sid}")
        self.assertEqual(response.status_code, 200, response.text)
        detail = staff.get_staff_detail(self.sid)
        self.assertEqual(response.json(), detail.model_dump(mode="json"))
        self.assertEqual(detail.staff.id, self.sid)
        self.assertEqual(len(detail.credits), 2)
        self.assertEqual(len({credit.id for credit in detail.credits}), 2)
        self.assertTrue(all(credit.staff_id == self.sid for credit in detail.credits))
        self.assertEqual(detail.credits[0].episode_numbers, [1, 2, 3])
        self.assertEqual(detail.credits[1].sequence_label, "Opening")
        self.assertEqual({entry.id for entry in detail.anime_entries}, {self.aid, self.other_aid})
        self.assertEqual({dossier.id for dossier in detail.dossiers}, {self.fid, self.second_fid})
        self.assertNotIn(self.unrelated_fid, {dossier.id for dossier in detail.dossiers})
        self.assertEqual(len(detail.staff_memberships), 3)
        self.assertEqual({(m.franchise_id, m.anime_entry_id) for m in detail.staff_memberships},
                         {(self.fid, self.aid), (self.second_fid, self.aid), (self.second_fid, self.other_aid)})
        for note in self.personal_notes:
            self.assertIn(note, detail.notes)

    async def test_documentary_notes_are_deduplicated_and_general_notes_keep_no_anime(self):
        detail = staff.get_staff_detail(self.sid)
        self.assertEqual(len([note for note in detail.notes if note.id == self.article_note.id]), 1)
        self.assertIn(self.general_note, detail.notes)
        self.assertIsNone(next(note for note in detail.notes if note.id == self.general_note.id).anime_entry_id)
        self.assertNotIn(self.ignored_note.id, {note.id for note in detail.notes})
        self.assertEqual({source.id for source in detail.sources}, self.source_ids)
        self.assertTrue(all(link.staff_id == self.sid for link in detail.note_staff_links))
        self.assertEqual({link.note_id for link in detail.note_staff_links}, {self.article_note.id, self.general_note.id})

    async def test_mention_only_person_has_context_but_no_invented_credit_or_membership(self):
        assignment = notes.add_staff_link(self.second_fid, self.general_note.id,
            NoteStaffLinkRequest(staff_name="Personne simplement mentionnée"), path=self.path)
        detail = staff.get_staff_detail(assignment.staff.id)
        self.assertEqual(detail.credits, [])
        self.assertEqual(detail.staff_memberships, [])
        self.assertEqual(detail.anime_entries, [])
        self.assertEqual(detail.notes, [self.general_note])
        self.assertEqual([dossier.id for dossier in detail.dossiers], [self.second_fid])
        self.assertEqual([source.id for source in detail.sources], [self.general_note.source_id])

    async def test_identity_without_references_is_readable_and_names_are_not_merged(self):
        with open_database(self.path) as connection:
            sid = connection.execute("INSERT INTO staff(name) VALUES ('Personne étudiée') RETURNING id").fetchone()[0]
        detail = staff.get_staff_detail(sid)
        self.assertEqual(detail.staff.id, sid)
        for field in ("credits", "anime_entries", "dossiers", "staff_memberships", "notes", "sources", "note_staff_links"):
            self.assertEqual(getattr(detail, field), [], field)

    async def test_source_only_reference_keeps_its_context_without_loading_unrelated_notes(self):
        with open_database(self.path) as connection:
            sid = connection.execute("INSERT INTO staff(name) VALUES ('Référence directe historique') RETURNING id").fetchone()[0]
            connection.execute("UPDATE sources SET staff_id = ? WHERE id = ?", (sid, self.article_note.source_id))
        detail = staff.get_staff_detail(sid)
        self.assertEqual(detail.notes, [])
        self.assertEqual(detail.credits, [])
        self.assertEqual([entry.id for entry in detail.anime_entries], [self.aid])
        self.assertEqual([source.id for source in detail.sources], [self.article_note.source_id])
        self.assertEqual([dossier.id for dossier in detail.dossiers], [self.fid])

    async def test_presence_without_credit_is_visible(self):
        dossier = staff.attach_staff(self.unrelated_fid, self.other_aid, StaffAttachRequest(name="Sans rôle connu"), path=self.path)
        sid = dossier.staff[0].id
        detail = staff.get_staff_detail(sid)
        self.assertEqual(detail.credits, [])
        self.assertEqual(len(detail.staff_memberships), 1)
        self.assertEqual(detail.staff_memberships[0].franchise_id, self.unrelated_fid)
        self.assertEqual([entry.id for entry in detail.anime_entries], [self.other_aid])

    async def test_last_detachment_removes_global_credits_but_keeps_identity(self):
        staff.detach_staff(self.fid, self.sid, path=self.path)
        detail = staff.get_staff_detail(self.sid)
        self.assertEqual(len(detail.credits), 2)
        self.assertEqual([item.id for item in detail.dossiers], [self.second_fid])
        staff.detach_staff(self.second_fid, self.sid, path=self.path)
        remaining = await self.api.get(f"/staff/{self.sid}")
        self.assertEqual(remaining.status_code, 200)
        self.assertEqual(remaining.json()["staff"]["id"], self.sid)
        self.assertEqual(remaining.json()["credits"], [])
        self.assertEqual(remaining.json()["dossiers"], [])
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM credits WHERE staff_id=?", (self.sid,)).fetchone()[0], 0)

    async def test_unknown_and_invalid_ids_and_identity_list_contract(self):
        self.assertEqual((await self.api.get("/staff/999999")).status_code, 404)
        for value in ("0", "-1", "invalid", str(2**63)):
            self.assertEqual((await self.api.get(f"/staff/{value}")).status_code, 422)
        identities = (await self.api.get("/staff")).json()
        self.assertTrue(all(set(member) == {"id", "name", "anilist_id"} for member in identities))

    async def test_read_is_repeatable_and_does_not_modify_database(self):
        before = self.path.read_bytes()
        first = (await self.api.get(f"/staff/{self.sid}")).json()
        second = (await self.api.get(f"/staff/{self.sid}")).json()
        self.assertEqual(first, second)
        self.assertEqual(self.path.read_bytes(), before)

    async def test_gallery_uses_stored_membership_covers_even_without_credit(self):
        with open_database(self.path) as connection:
            connection.execute("UPDATE anime_entries SET details = ? WHERE id = ?",
                ('{"cover_image":"https://example.com/cover.jpg"}', self.aid))
            connection.execute("UPDATE anime_entries SET details = ? WHERE id = ?",
                ('{"cover_image":"https://example.com/no-credit.jpg"}', self.other_aid))
            self.assertIsNone(connection.execute("SELECT id FROM credits WHERE staff_id=? AND anime_entry_id=?", (self.sid, self.other_aid)).fetchone())
        before = self.path.read_bytes()
        response = await self.api.get("/staff/gallery")
        self.assertEqual(response.status_code, 200, response.text)
        entry = next(item for item in response.json() if item["id"] == self.sid)
        self.assertEqual(set(entry["cover_images"]), {"https://example.com/cover.jpg", "https://example.com/no-credit.jpg"})
        self.assertEqual(len(entry["cover_images"]), 2)
        self.assertEqual(set(entry), {"id", "name", "anilist_id", "cover_images"})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(all(set(item) == {"id", "name", "anilist_id"} for item in (await self.api.get("/staff")).json()))

    async def test_gallery_limits_covers_to_three_and_keeps_mention_only_people(self):
        assignment = notes.add_staff_link(self.second_fid, self.general_note.id,
            NoteStaffLinkRequest(staff_name="Personne sans participation"), path=self.path)
        with open_database(self.path) as connection:
            for index in range(4):
                aid = connection.execute("INSERT INTO anime_entries(anilist_id, title, details) VALUES (?, ?, ?) RETURNING id",
                    (50000 + index, f"Œuvre {index}", f'{{"cover_image":"https://example.com/{index}.jpg"}}')).fetchone()[0]
                connection.execute("INSERT INTO franchise_anime_entries(franchise_id, anime_entry_id, position) VALUES (?, ?, ?)", (self.fid, aid, index + 2))
                connection.execute("INSERT INTO franchise_staff(franchise_id, anime_entry_id, staff_id) VALUES (?, ?, ?)", (self.fid, aid, self.sid))
        response = (await self.api.get("/staff/gallery")).json()
        person = next(item for item in response if item["id"] == self.sid)
        mention = next(item for item in response if item["id"] == assignment.staff.id)
        self.assertEqual(person["cover_images"], [f"https://example.com/{index}.jpg" for index in range(3)])
        self.assertEqual(mention["cover_images"], [])

    async def test_cover_uses_stored_root_even_without_staff_context(self):
        with open_database(self.path) as connection:
            connection.execute("""INSERT INTO anime_entries(anilist_id, title, details)
                VALUES (9999, 'Racine sans participation', '{"cover_image":"https://example.com/root.jpg"}')""")
            connection.execute("""UPDATE franchises SET root_anilist_id = 9999,
                default_cover_image = 'https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/root.jpg',
                cover_image = '/covers/manual.jpg' WHERE id = ?""", (self.fid,))
        response = await self.api.get(f"/staff/{self.sid}")
        self.assertEqual(response.status_code, 200)
        detail = response.json()
        dossier = next(item for item in detail["dossiers"] if item["id"] == self.fid)
        self.assertEqual(dossier["default_cover_image"], "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/root.jpg")
        self.assertEqual(dossier["cover_image"], "/covers/manual.jpg")
        self.assertNotIn(9999, {item["anilist_id"] for item in detail["anime_entries"]})
        other = next(item for item in detail["dossiers"] if item["id"] == self.second_fid)
        self.assertIsNone(other["default_cover_image"])
