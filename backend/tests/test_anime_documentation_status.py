"""Documentation propre à une œuvre dans un dossier, sans état global modifiable."""

from functools import partial
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.documentation import AnimeDocumentationStatusRequest
from aninote.models.dossier.dossier import DossierAnimeOrder
from aninote.models.anime.anime import AnimeEntryBase
from aninote.storage import dossiers
from aninote.storage.database import open_database
from test_dossier_storage import example_draft, populate_dossier


class AnimeDocumentationStatusTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "documentation.sqlite3"
        self.original = populate_dossier(self.path)
        self.fid = self.original.franchise.id
        self.aid = self.original.anime_entries[0].anime_entry.id
        self.enterContext(patch.object(dossiers, "set_anime_documentation_status",
                                      partial(dossiers.set_anime_documentation_status, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}/anime/{self.aid}/documentation-status"

    async def test_defaults_and_status_changes_are_local_even_for_shared_entries(self):
        self.assertTrue(all(entry.documentation_status == "todo" for entry in self.original.anime_entries))
        other = dossiers.create_dossier(example_draft(), path=self.path)
        for status in ("in_progress", "documented", "todo"):
            response = await self.api.put(self.url, json={"documentation_status": status})
            self.assertEqual(response.status_code, 200, response.text)
            saved = dossiers.get_dossier(self.fid, path=self.path)
            self.assertEqual(response.json(), saved.anime_entries[0].model_dump(mode="json"))
            self.assertEqual(saved.anime_entries[0].documentation_status, status)
            self.assertEqual(saved.anime_entries[0].anime_entry, self.original.anime_entries[0].anime_entry)
            self.assertEqual(saved.anime_entries[1], self.original.anime_entries[1])
            self.assertEqual(saved.model_dump(exclude={"franchise", "anime_entries"}),
                             self.original.model_dump(exclude={"franchise", "anime_entries"}))
            self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)
            summary = next(item for item in dossiers.list_dossiers(path=self.path) if item.franchise.id == self.fid)
            self.assertCountEqual(summary.documentation_statuses, [status, "todo"])

    async def test_all_entries_are_available_for_aggregation_and_state_survives_reorder(self):
        for included in self.original.anime_entries:
            dossiers.set_anime_documentation_status(self.fid, included.anime_entry.id,
                AnimeDocumentationStatusRequest(documentation_status="documented"))
        ids = [entry.anime_entry.id for entry in self.original.anime_entries]
        reordered = dossiers.reorder_anime_entries(self.fid, DossierAnimeOrder(anime_entry_ids=ids[::-1]), path=self.path)
        self.assertEqual([e.documentation_status for e in reordered.anime_entries], ["documented", "documented"])
        self.assertEqual(dossiers.list_dossiers(path=self.path)[0].documentation_statuses, ["documented", "documented"])

    async def test_invalid_values_and_missing_context(self):
        for body in ({}, {"documentation_status": "finished"}, {"documentation_status": None},
                     {"documentation_status": 1}, {"documentation_status": "todo", "extra": True}):
            self.assertEqual((await self.api.put(self.url, json=body)).status_code, 422)
        for url in (f"/dossiers/999/anime/{self.aid}/documentation-status", f"/dossiers/{self.fid}/anime/999/documentation-status"):
            self.assertEqual((await self.api.put(url, json={"documentation_status": "todo"})).status_code, 404)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)

    async def test_added_or_reattached_entry_starts_at_todo(self):
        for included in self.original.anime_entries:
            dossiers.set_anime_documentation_status(self.fid, included.anime_entry.id,
                AnimeDocumentationStatusRequest(documentation_status="documented"))
        dossiers.remove_anime_entry(self.fid, self.aid, path=self.path)
        self.assertEqual(dossiers.list_dossiers(path=self.path)[0].documentation_statuses, ["documented"])
        original_entry = self.original.anime_entries[0].anime_entry
        added = dossiers.add_anime_entry(self.fid, AnimeEntryBase(anilist_id=original_entry.anilist_id,
                                         title=original_entry.title), path=self.path)
        self.assertEqual([entry.documentation_status for entry in added.anime_entries], ["documented", "todo"])

    async def test_same_status_preserves_modification_date(self):
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?", (self.fid,))
        before = dossiers.get_dossier(self.fid, path=self.path)
        await self.api.put(self.url, json={"documentation_status": "todo"})
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), before)
        await self.api.put(self.url, json={"documentation_status": "documented"})
        self.assertGreater(dossiers.get_dossier(self.fid, path=self.path).franchise.updated_at.year, 2000)

    async def test_sql_constraint_and_transaction_rollback(self):
        with open_database(self.path) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE franchise_anime_entries SET documentation_status = 'invalid'")
            connection.execute("""
                CREATE TRIGGER prevent_franchise_update BEFORE UPDATE ON franchises
                BEGIN SELECT RAISE(ABORT, 'Échec simulé'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Échec simulé"):
            dossiers.set_anime_documentation_status(self.fid, self.aid,
                AnimeDocumentationStatusRequest(documentation_status="documented"))
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
