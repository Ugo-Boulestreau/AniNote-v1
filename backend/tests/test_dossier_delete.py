"""Suppression complète et isolation des dossiers partageant une œuvre."""

from note_fixtures import plain_note
from functools import partial
from pathlib import Path
import sqlite3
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
from test_dossier_storage import populate_dossier


class DossierDeleteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "delete.sqlite3"
        original = populate_dossier(self.path)
        self.fid = original.franchise.id
        self.sid = original.staff[0].id
        self.unique_id, self.shared_id = [item.anime_entry.id for item in original.anime_entries]
        staff.attach_staff(self.fid, self.unique_id, StaffAttachRequest(staff_id=self.sid), path=self.path)
        staff.write_credit(self.fid, self.unique_id, self.sid, CreditBase(role="Storyboard"), path=self.path)
        notes.create_note(self.fid, NoteCreateRequest(
            anime_entry_id=self.unique_id, staff_id=self.sid, category="staff", content=plain_note("Note personnelle")), path=self.path)
        notes.add_staff_link(self.fid, original.notes[0].id, NoteStaffLinkRequest(staff_id=self.sid), path=self.path)
        source = sources.create_source(self.fid, SourceCreateRequest(
            title="Documentation générale", url="https://example.com/general"), path=self.path)
        notes.create_note(self.fid, NoteCreateRequest(source_id=source.id, category="misc", content=plain_note("Note documentaire générale")), path=self.path)
        notes.create_note(self.fid, NoteCreateRequest(category="misc", content=plain_note("Note générale")), path=self.path)
        self.original = dossiers.get_dossier(self.fid, path=self.path)
        self.enterContext(patch.object(dossiers, "delete_dossier",
                                      partial(dossiers.delete_dossier, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}"

    async def test_delete_removes_dossier_contents_and_keeps_staff(self):
        response = await self.api.delete(self.url)
        self.assertEqual(response.status_code, 204, response.text)
        self.assertEqual(response.content, b"")
        self.assertIsNone(dossiers.get_dossier(self.fid, path=self.path))
        self.assertEqual(dossiers.list_dossiers(path=self.path), [])
        with open_database(self.path) as connection:
            for table in ("franchises", "franchise_anime_entries", "franchise_staff", "anime_entries",
                          "credits", "sources", "notes", "note_staff_links"):
                self.assertEqual(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
            self.assertEqual(connection.execute("SELECT id FROM staff").fetchone()[0], self.sid)
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    async def test_shared_work_and_credits_preserved_until_last_dossier_deleted(self):
        other = dossiers.create_dossier(DossierCreate.model_validate({
            "name": "Autre dossier", "anime_entries": [
                {"anilist_id": 1001, "title": "Saison 1"},
                {"anilist_id": 1003, "title": "Autre œuvre"},
            ],
        }), path=self.path)
        other_id = other.franchise.id
        staff.attach_staff(other_id, self.shared_id, StaffAttachRequest(staff_id=self.sid), path=self.path)
        source = sources.create_source(other_id, SourceCreateRequest(
            anime_entry_id=self.shared_id, title="À conserver", url="https://example.com/other"), path=self.path)
        note = notes.create_note(other_id, NoteCreateRequest(source_id=source.id, category="misc", content=plain_note("Texte conservé")), path=self.path)
        notes.add_staff_link(other_id, note.id, NoteStaffLinkRequest(staff_id=self.sid), path=self.path)
        other = dossiers.get_dossier(other_id, path=self.path)
        self.assertEqual((await self.api.delete(self.url)).status_code, 204)
        self.assertEqual(dossiers.get_dossier(other_id, path=self.path), other)
        with open_database(self.path) as connection:
            self.assertIsNone(connection.execute("SELECT id FROM anime_entries WHERE id = ?", (self.unique_id,)).fetchone())
            self.assertEqual([row[0] for row in connection.execute("SELECT anime_entry_id FROM credits")], [self.shared_id])
        self.assertEqual((await self.api.delete(f"/dossiers/{other_id}")).status_code, 204)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM anime_entries").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM credits").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT id FROM staff").fetchone()[0], self.sid)

    async def test_delete_cleans_legacy_orphan_credits_without_deleting_unrelated_anime(self):
        with open_database(self.path) as connection:
            aid = connection.execute("INSERT INTO anime_entries(anilist_id,title) VALUES (999,'Indépendante') RETURNING id").fetchone()[0]
            cid = connection.execute("INSERT INTO credits(anime_entry_id,staff_id,role) VALUES (?,?,'Animation') RETURNING id", (aid, self.sid)).fetchone()[0]
        self.assertEqual((await self.api.delete(self.url)).status_code, 204)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT id FROM anime_entries").fetchone()[0], aid)
            self.assertIsNone(connection.execute("SELECT id FROM credits WHERE id = ?", (cid,)).fetchone())
            self.assertEqual(connection.execute("SELECT id FROM staff").fetchone()[0], self.sid)

    async def test_missing_and_invalid_ids(self):
        self.assertEqual((await self.api.delete("/dossiers/999")).status_code, 404)
        for value in ("0", "-1", "abc", str(2**63)):
            self.assertEqual((await self.api.delete(f"/dossiers/{value}")).status_code, 422)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
        self.assertEqual((await self.api.delete(self.url)).status_code, 204)
        self.assertEqual((await self.api.delete(self.url)).status_code, 404)

    async def test_failure_rolls_back_deleted_rows(self):
        with open_database(self.path) as connection:
            connection.execute("""
                CREATE TRIGGER prevent_franchise_delete BEFORE DELETE ON franchises
                BEGIN SELECT RAISE(ABORT, 'Échec simulé'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Échec simulé"):
            dossiers.delete_dossier(self.fid)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
