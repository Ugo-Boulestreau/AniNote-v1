"""Rattachements explicites et crédits multi-épisodes, sans réseau."""

from note_fixtures import plain_note
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3
import unittest
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from aninote.main import app
from aninote.models.dossier.dossier import Dossier, DossierCreate
from aninote.models.note import NoteCreateRequest
from aninote.models.staff.staff import CreditBase, StaffAttachRequest
from aninote.storage import dossiers, notes, staff
from aninote.storage.database import DatabaseSchemaError, open_database
from aninote.storage.dossiers import create_dossier, get_dossier


def staff_draft(**fields) -> DossierCreate:
    return DossierCreate.model_validate({
        "name": "Staff fictif", "anime_entries": [{"anilist_id": 1001, "title": "Saison fictive"}],
        **fields,
    })


def populated_staff_dossier(path, credits=(), staff_id=None):
    dossier = create_dossier(staff_draft(), path=path)
    request = StaffAttachRequest(name="Personne fictive") if staff_id is None else StaffAttachRequest(staff_id=staff_id)
    dossier = staff.attach_staff(dossier.franchise.id, dossier.anime_entries[0].anime_entry.id, request, path=path)
    for fields in credits:
        dossier = staff.write_credit(dossier.franchise.id, dossier.anime_entries[0].anime_entry.id,
                                     dossier.staff[0].id, CreditBase.model_validate(fields), path=path)
    return dossier


class CreditModelTests(unittest.TestCase):
    def test_episodes_tries_sans_doublon_et_role_libre(self):
        credit = CreditBase(role="Animation de créatures", scope="episodes", episode_numbers=[3, 0, 1, 3, 2])
        self.assertEqual(credit.episode_numbers, [0, 1, 2, 3])
        self.assertEqual(credit.role, "Animation de créatures")
        self.assertEqual(CreditBase().episode_numbers, [])
        self.assertEqual(CreditBase(role="Storyboard", scope="sequence", sequence_label=" Opening 2 ").sequence_label,
                         "Opening 2")

    def test_numeros_entiers_et_combinaisons_de_portee(self):
        invalid = [
            {"scope": "episodes"}, {"scope": "episodes", "episode_numbers": [1], "sequence_label": "Opening"},
            {"scope": "anime", "episode_numbers": [1]}, {"scope": "anime", "sequence_label": "Opening"},
            {"scope": "sequence"}, {"scope": "sequence", "sequence_label": " "},
            {"scope": "sequence", "sequence_label": "Ending", "episode_numbers": [1]}, {"scope": "unknown"},
        ]
        invalid.extend({"scope": "episodes", "episode_numbers": [number]}
                       for number in (-1, 1.5, "2", True, 2**53))
        for fields in invalid:
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                CreditBase.model_validate(fields)

class StaffStorageTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "staff.sqlite3"

    def test_personne_sans_note_credit_ou_role_retrouvee_apres_reouverture(self):
        dossier = create_dossier(staff_draft(), path=self.path)
        dossier = staff.attach_staff(dossier.franchise.id, dossier.anime_entries[0].anime_entry.id,
                                     StaffAttachRequest(name="Personne fictive"), path=self.path)
        reread = get_dossier(dossier.franchise.id, path=self.path)
        self.assertEqual(reread, dossier)
        self.assertEqual(len(reread.staff), 1)
        self.assertEqual(reread.credits, [])
        self.assertEqual(reread.notes, [])
        membership = reread.staff_memberships[0]
        self.assertEqual(membership.staff_id, reread.staff[0].id)
        self.assertEqual(membership.anime_entry_id, reread.anime_entries[0].anime_entry.id)
        with self.assertRaisesRegex(ValidationError, "qu'une fois"):
            Dossier.model_validate({**reread.model_dump(), "staff_memberships": [membership, membership]})
        with self.assertRaisesRegex(ValidationError, "rattachement"):
            Dossier.model_validate({**reread.model_dump(), "staff_memberships": [{"staff_id": 9999, "anime_entry_id": 1}]})

    def test_credit_unique_pour_plusieurs_episodes_et_plusieurs_portees(self):
        created = populated_staff_dossier(self.path, [
            {"role": "Storyboard", "scope": "episodes", "episode_numbers": [3, 1, 2, 2]},
            {"role": "Animation d'effets", "scope": "sequence", "sequence_label": "Opening 2"},
            {"role": "Direction de l'animation"},
        ])
        self.assertEqual(get_dossier(created.franchise.id, path=self.path), created)
        self.assertEqual(len(created.credits), 3)
        self.assertEqual(len(created.staff_memberships), 1)
        self.assertEqual(created.credits[0].episode_numbers, [1, 2, 3])
        self.assertEqual(created.credits[1].sequence_label, "Opening 2")
        self.assertEqual(created.credits[2].scope, "anime")
        with open_database(self.path) as connection:
            rows = connection.execute("SELECT episode_numbers FROM credits ORDER BY id")
            self.assertEqual([json.loads(row[0]) for row in rows], [[1, 2, 3], [], []])
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_schema WHERE name = 'credit_episodes'").fetchone())
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM credits").fetchone()[0], 3)

    def test_reutilisation_preserve_role_portee_et_episodes_corriges(self):
        fields = {"role": "Storyboard", "scope": "episodes", "episode_numbers": [1, 2, 3],
                  "provider": "catalogue_fictif", "external_reference": "credit-1"}
        first = populated_staff_dossier(self.path, [fields])
        edited = staff.update_credit(
            first.franchise.id, first.anime_entries[0].anime_entry.id, first.staff[0].id, first.credits[0].id,
            CreditBase.model_validate({**fields, "role": "Rôle corrigé", "episode_numbers": [4, 6]}), path=self.path,
        )
        second = populated_staff_dossier(self.path, staff_id=first.staff[0].id)
        self.assertEqual(second.credits, [edited])
        self.assertEqual(second.credits[0].id, first.credits[0].id)
        self.assertEqual(second.credits[0].role, "Rôle corrigé")
        self.assertEqual(second.credits[0].episode_numbers, [4, 6])
        self.assertEqual(get_dossier(first.franchise.id, path=self.path).credits, second.credits)

    def test_retrait_local_ne_reapparait_pas_via_les_credits_globaux(self):
        first = populated_staff_dossier(self.path, [{"role": "Storyboard", "scope": "episodes", "episode_numbers": [1, 2, 3]}])
        second = populated_staff_dossier(self.path, staff_id=first.staff[0].id)
        staff.detach_staff(first.franchise.id, first.staff[0].id, path=self.path)
        reread = get_dossier(first.franchise.id, path=self.path)
        self.assertEqual(reread.staff_memberships, [])
        self.assertEqual(reread.staff, [])
        self.assertEqual(reread.credits, [])
        self.assertEqual(get_dossier(second.franchise.id, path=self.path), second)
        with self.assertRaises(notes.NoteContextError):
            notes.create_note(first.franchise.id, NoteCreateRequest(
                category="staff", anime_entry_id=first.anime_entries[0].anime_entry.id,
                staff_id=first.staff[0].id, content=plain_note("Personne retirée"),
            ), path=self.path)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM credits").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM staff").fetchone()[0], 1)
            self.assertEqual(json.loads(connection.execute("SELECT episode_numbers FROM credits").fetchone()[0]), [1, 2, 3])

    def test_credit_modifie_revalide_avant_ecriture(self):
        before = populated_staff_dossier(self.path)
        credit = CreditBase(scope="episodes", episode_numbers=[1])
        credit.episode_numbers.append(-1)
        with self.assertRaises(ValidationError):
            staff.write_credit(before.franchise.id, before.anime_entries[0].anime_entry.id, before.staff[0].id, credit, path=self.path)
        self.assertEqual(get_dossier(before.franchise.id, path=self.path), before)

    def test_anciennes_versions_refusees_sans_migration(self):
        with open_database(self.path):
            pass
        for version in (3, 4, 5, 6, 7, 8, 9, 10):
            with self.subTest(version=version):
                with closing(sqlite3.connect(self.path)) as connection:
                    connection.execute(f"PRAGMA user_version = {version}")
                with self.assertRaisesRegex(DatabaseSchemaError, f"Version du schéma {version}"):
                    get_dossier(1, path=self.path)


class StaffContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_contrat_creation_puis_ajout_personne_et_credit(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "contract.sqlite3"
        self.enterContext(patch.object(dossiers, "create_dossier", partial(create_dossier, path=path)))
        self.enterContext(patch.object(dossiers, "get_dossier", partial(get_dossier, path=path)))
        for name in ("attach_staff", "write_credit"):
            self.enterContext(patch.object(staff, name, partial(getattr(staff, name), path=path)))
        api = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))
        body = staff_draft().model_dump(mode="json")
        created = await api.post("/dossiers", json=body)
        self.assertEqual(created.status_code, 201)
        result = created.json()
        for field in ("staff", "staff_memberships", "credits", "sources", "notes", "note_staff_links"):
            self.assertEqual(result[field], [])
        for field in ("staff", "credits", "sources", "notes", "staff_memberships"):
            legacy = await api.post("/dossiers", json={**body, field: []})
            self.assertEqual(legacy.status_code, 422)
            self.assertTrue(any(error["type"] == "extra_forbidden" and error["loc"] == ["body", field]
                                for error in legacy.json()["detail"]))
        fid, aid = result["franchise"]["id"], result["anime_entries"][0]["anime_entry"]["id"]
        attached = await api.post(f"/dossiers/{fid}/anime/{aid}/staff", json={"name": "Personne fictive"})
        self.assertEqual(attached.status_code, 201)
        sid = attached.json()["staff"][0]["id"]
        credited = await api.post(f"/dossiers/{fid}/anime/{aid}/staff/{sid}/credits", json={
            "role": "Storyboard", "scope": "episodes", "episode_numbers": [3, 1, 2, 2],
        })
        self.assertEqual(credited.status_code, 201)
        self.assertEqual(credited.json()["credits"][0]["episode_numbers"], [1, 2, 3])
        self.assertEqual(credited.json()["staff_memberships"], [{"anime_entry_id": aid, "staff_id": sid}])
        reread = await api.get(f"/dossiers/{fid}")
        self.assertEqual(reread.json(), credited.json())
        invalid = await api.post(f"/dossiers/{fid}/anime/{aid}/staff/{sid}/credits", json={"scope": "episodes", "episode_numbers": []})
        self.assertEqual(invalid.status_code, 422)
