"""Réorganisation persistante des œuvres sans modifier leur contenu."""

from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.dossier import DossierAnimeOrder
from aninote.storage import dossiers
from aninote.storage.database import open_database
from test_dossier_storage import example_draft, populate_dossier


class DossierOrderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "order.sqlite3"
        self.original = populate_dossier(self.path)
        self.fid = self.original.franchise.id
        self.ids = [item.anime_entry.id for item in self.original.anime_entries]
        self.enterContext(patch.object(dossiers, "reorder_anime_entries",
                                      partial(dossiers.reorder_anime_entries, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}/anime-order"

    async def test_persist_order_preserve_contents_and_other_dossier(self):
        other = dossiers.create_dossier(example_draft(), path=self.path)
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?",
                               (self.fid,))
        response = await self.api.put(self.url, json={"anime_entry_ids": self.ids[::-1]})
        self.assertEqual(response.status_code, 200, response.text)
        reopened = dossiers.get_dossier(self.fid, path=self.path)
        self.assertEqual(response.json(), reopened.model_dump(mode="json"))
        self.assertEqual([item.anime_entry.id for item in reopened.anime_entries], self.ids[::-1])
        self.assertEqual([item.position for item in reopened.anime_entries], [0, 1])
        for field in ("staff", "staff_memberships", "credits", "notes", "sources", "note_staff_links"):
            self.assertEqual(getattr(reopened, field), getattr(self.original, field), field)
        self.assertGreater(reopened.franchise.updated_at.year, 2000)
        self.assertEqual(reopened.franchise.created_at, self.original.franchise.created_at)
        self.assertEqual(reopened.franchise.root_anilist_id, self.original.franchise.root_anilist_id)
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)

    async def test_repeated_order_is_idempotent(self):
        for _ in range(2):
            response = await self.api.put(self.url, json={"anime_entry_ids": self.ids})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), self.original.model_dump(mode="json"))

    async def test_invalid_order_leaves_dossier_unchanged(self):
        for body in ({}, {"anime_entry_ids": []}, {"anime_entry_ids": [self.ids[0]]},
                     {"anime_entry_ids": [self.ids[0], self.ids[0]]},
                     {"anime_entry_ids": [self.ids[0], 999]},
                     {"anime_entry_ids": self.ids + [999]},
                     {"anime_entry_ids": [0, self.ids[0]]},
                     {"anime_entry_ids": [2**63, self.ids[0]]},
                     {"anime_entry_ids": self.ids, "extra": True}):
            with self.subTest(body=body):
                response = await self.api.put(self.url, json=body)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)

    async def test_unknown_dossier_returns_404(self):
        response = await self.api.put("/dossiers/999/anime-order", json={"anime_entry_ids": self.ids})
        self.assertEqual(response.status_code, 404)

    async def test_failure_after_updates_rolls_back(self):
        with patch.object(dossiers, "_read_dossier", side_effect=[self.original, RuntimeError("Échec simulé")]):
            with self.assertRaisesRegex(RuntimeError, "Échec simulé"):
                dossiers.reorder_anime_entries(self.fid, DossierAnimeOrder(anime_entry_ids=self.ids[::-1]))
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
