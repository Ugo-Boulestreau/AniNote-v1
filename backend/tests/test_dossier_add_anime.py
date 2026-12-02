"""Création depuis un import, ajout d’œuvres et intégrité des dossiers."""

import asyncio
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.anime.anime import AnimeEntryBase
from aninote.models.dossier.dossier import DossierCreate
from aninote.storage import dossiers
from aninote.storage.database import open_database
from test_dossier_storage import populate_dossier


class DossierAddAnimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "add-anime.sqlite3"
        self.original = populate_dossier(self.path)
        self.fid = self.original.franchise.id
        self.enterContext(patch.object(dossiers, "add_anime_entry",
                                      partial(dossiers.add_anime_entry, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}/anime"
        self.body = {"anilist_id": 1003, "title": "Saison 3", "format": "TV"}

    async def test_append_persist_and_preserve_existing_content(self):
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?", (self.fid,))
        response = await self.api.post(self.url, json=self.body)
        self.assertEqual(response.status_code, 200, response.text)
        reopened = dossiers.get_dossier(self.fid, path=self.path)
        self.assertEqual(response.json(), reopened.model_dump(mode="json"))
        self.assertEqual(reopened.anime_entries[:-1], self.original.anime_entries)
        added = reopened.anime_entries[-1]
        self.assertEqual(added.position, 2)
        self.assertEqual(added.anime_entry.anilist_id, 1003)
        self.assertIsNone(added.anime_entry.details)
        for field in ("notes", "sources", "staff", "staff_memberships", "credits", "note_staff_links"):
            self.assertEqual(getattr(reopened, field), getattr(self.original, field), field)
        self.assertEqual(reopened.franchise.name, self.original.franchise.name)
        self.assertEqual(reopened.franchise.root_anilist_id, self.original.franchise.root_anilist_id)
        self.assertGreater(reopened.franchise.updated_at.year, 2000)

    async def test_retry_does_not_duplicate_or_overwrite_existing_entry(self):
        first = await self.api.post(self.url, json=self.body)
        second = await self.api.post(self.url, json={**self.body, "title": "Autre titre"})
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json(), second.json())
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM anime_entries").fetchone()[0], 3)

    async def test_import_rejects_duplicate_created_by_another_request(self):
        body = {"name": "Saison 3", "root_anilist_id": 1003, "anime_entries": [self.body]}
        with patch.object(dossiers, "create_dossier", partial(dossiers.create_dossier, path=self.path)):
            url = "/dossiers?reject_existing=true"
            responses = await asyncio.gather(self.api.post(url, json=body), self.api.post(url, json=body))
            self.assertCountEqual([response.status_code for response in responses], [409, 201])
            created = next(response for response in responses if response.status_code == 201)
            self.assertEqual(
                [item.anime_anilist_ids for item in dossiers.list_dossiers(path=self.path) if 1003 in item.anime_anilist_ids],
                [[1003]],
            )
            regular = await self.api.post("/dossiers", json=body)
            self.assertEqual(regular.status_code, 201)
            self.assertNotEqual(regular.json()["franchise"]["id"], created.json()["franchise"]["id"])

    async def test_import_does_not_create_a_dossier_for_already_attached_anime(self):
        included = self.original.anime_entries[0].anime_entry
        entry = {"anilist_id": included.anilist_id, "title": included.title}
        with patch.object(dossiers, "create_dossier", partial(dossiers.create_dossier, path=self.path)):
            url = "/dossiers?reject_existing=true"
            response = await self.api.post(url, json={"name": "Dossier doublon", "anime_entries": [entry]})
            self.assertEqual(response.status_code, 409)
            multiple = await self.api.post(url, json={"name": "Plusieurs", "anime_entries": [entry, self.body]})
            self.assertEqual(multiple.status_code, 422)
            self.assertEqual(len(dossiers.list_dossiers(path=self.path)), 1)

    async def test_existing_entry_reused_without_modifying_other_dossier(self):
        other = dossiers.create_dossier(DossierCreate(name="Autre", anime_entries=[AnimeEntryBase(**self.body)]), path=self.path)
        response = await self.api.post(self.url, json={**self.body, "title": "Titre modifié"})
        self.assertEqual(response.status_code, 200)
        added = response.json()["anime_entries"][-1]["anime_entry"]
        self.assertEqual(added["id"], other.anime_entries[0].anime_entry.id)
        self.assertEqual(added["title"], "Saison 3")
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)

    async def test_invalid_request_or_missing_dossier_leaves_database_unchanged(self):
        for body in ({}, {**self.body, "anilist_id": 0}, {**self.body, "title": " "},
                     {**self.body, "anilist_id": 2**63}, {**self.body, "year": 2026}):
            with self.subTest(body=body):
                response = await self.api.post(self.url, json=body)
                self.assertEqual(response.status_code, 422, response.text)
        missing = await self.api.post("/dossiers/999/anime", json=self.body)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM anime_entries").fetchone()[0], 2)

    async def test_failure_after_insert_rolls_back_every_write(self):
        with patch.object(dossiers, "_read_dossier", side_effect=[self.original, RuntimeError("Échec simulé")]):
            with self.assertRaisesRegex(RuntimeError, "Échec simulé"):
                dossiers.add_anime_entry(self.fid, AnimeEntryBase(**self.body))
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM anime_entries").fetchone()[0], 2)
