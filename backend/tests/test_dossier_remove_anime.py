"""Retrait d’une œuvre : isolation, intégrité et dernière œuvre protégée."""

from note_fixtures import plain_note
from functools import partial
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.anime.anime import AnimeEntryBase
from aninote.models.dossier.dossier import DossierCreate
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.models.note import NoteCreateRequest, NoteStaffLinkRequest
from aninote.models.staff.staff import StaffAttachRequest
from aninote.storage import dossiers, notes, sources, staff
from aninote.storage.database import open_database
from test_dossier_storage import populate_dossier


class DossierRemoveAnimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "remove-anime.sqlite3"
        original = populate_dossier(self.path)
        self.fid = original.franchise.id
        self.target = original.anime_entries[1].anime_entry
        self.sid = original.staff[0].id
        notes.add_staff_link(self.fid, original.notes[0].id, NoteStaffLinkRequest(staff_id=self.sid), path=self.path)
        notes.create_note(self.fid, NoteCreateRequest(anime_entry_id=self.target.id, staff_id=self.sid,
                          category="staff", content=plain_note("Note personnelle du staff")), path=self.path)
        source = sources.create_source(self.fid, SourceCreateRequest(title="Source générale", url="https://example.com/general"), path=self.path)
        notes.create_note(self.fid, NoteCreateRequest(source_id=source.id, content=plain_note("Note générale"), category="misc"), path=self.path)
        self.original = dossiers.get_dossier(self.fid, path=self.path)
        self.enterContext(patch.object(dossiers, "remove_anime_entry", partial(dossiers.remove_anime_entry, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}/anime/{self.target.id}"

    async def test_removes_scoped_contents_but_preserves_staff_and_general_data(self):
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?", (self.fid,))
        response = await self.api.delete(self.url)
        self.assertEqual(response.status_code, 200, response.text)
        saved = dossiers.get_dossier(self.fid, path=self.path)
        self.assertEqual(response.json(), saved.model_dump(mode="json"))
        self.assertEqual(saved.anime_entries, self.original.anime_entries[:1])
        self.assertEqual(saved.sources, [s for s in self.original.sources if s.anime_entry_id is None])
        self.assertEqual(saved.notes, [n for n in self.original.notes if n.anime_entry_id is None])
        self.assertEqual(saved.note_staff_links, [])
        self.assertEqual(saved.staff_memberships, [])
        self.assertEqual(saved.franchise.root_anilist_id, self.original.franchise.root_anilist_id)
        self.assertGreater(saved.franchise.updated_at.year, 2000)
        with open_database(self.path) as connection:
            self.assertIsNone(connection.execute("SELECT id FROM anime_entries WHERE id = ?", (self.target.id,)).fetchone())
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM credits").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT id FROM staff").fetchone()[0], self.sid)
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    async def test_shared_anime_credits_and_other_dossier_are_untouched(self):
        other = dossiers.create_dossier(DossierCreate(name="Autre dossier", anime_entries=[
            AnimeEntryBase(anilist_id=self.target.anilist_id, title=self.target.title)]), path=self.path)
        other = staff.attach_staff(other.franchise.id, other.anime_entries[0].anime_entry.id,
                                   StaffAttachRequest(staff_id=self.sid), path=self.path)
        self.assertEqual((await self.api.delete(self.url)).status_code, 200)
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)
        with open_database(self.path) as connection:
            self.assertIsNotNone(connection.execute("SELECT id FROM anime_entries WHERE id = ?", (self.target.id,)).fetchone())
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM credits").fetchone()[0], 1)

    async def test_removing_first_entry_compacts_positions_and_preserves_order(self):
        third = AnimeEntryBase(anilist_id=1003, title="Saison 3")
        dossiers.add_anime_entry(self.fid, third, path=self.path)
        first = self.original.anime_entries[0].anime_entry.id
        response = await self.api.delete(f"/dossiers/{self.fid}/anime/{first}")
        self.assertEqual(response.status_code, 200, response.text)
        saved = dossiers.get_dossier(self.fid, path=self.path)
        self.assertEqual([e.position for e in saved.anime_entries], [0, 1])
        self.assertEqual([e.anime_entry.anilist_id for e in saved.anime_entries], [1001, 1003])
        self.assertEqual(saved.notes, self.original.notes)
        self.assertEqual(saved.sources, self.original.sources)

    async def test_last_entry_is_rejected_without_modification(self):
        await self.api.delete(self.url)
        before = dossiers.get_dossier(self.fid, path=self.path)
        last = before.anime_entries[0].anime_entry.id
        response = await self.api.delete(f"/dossiers/{self.fid}/anime/{last}")
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), before)

    async def test_missing_wrong_context_and_invalid_ids_do_not_change_data(self):
        for url in (f"/dossiers/999/anime/{self.target.id}", f"/dossiers/{self.fid}/anime/999"):
            self.assertEqual((await self.api.delete(url)).status_code, 404)
        for value in ("0", "-1", "invalid", str(2**63)):
            self.assertEqual((await self.api.delete(f"/dossiers/{self.fid}/anime/{value}")).status_code, 422)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)

    async def test_failure_rolls_back_notes_links_and_all_other_deleted_rows(self):
        with open_database(self.path) as connection:
            connection.execute("""
                CREATE TRIGGER prevent_anime_delete BEFORE DELETE ON anime_entries
                BEGIN SELECT RAISE(ABORT, 'Échec simulé'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Échec simulé"):
            dossiers.remove_anime_entry(self.fid, self.target.id)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
