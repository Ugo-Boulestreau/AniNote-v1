"""Renommage indépendant du catalogue et des contenus du dossier."""

from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.dossier import DossierRenameRequest
from aninote.storage import dossiers
from aninote.storage.database import open_database
from test_dossier_storage import example_draft, populate_dossier


class DossierRenameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "rename.sqlite3"
        self.original = populate_dossier(self.path)
        self.fid = self.original.franchise.id
        self.enterContext(patch.object(dossiers, "rename_dossier",
                                      partial(dossiers.rename_dossier, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}/name"

    async def test_name_persisted_contents_and_other_dossier_preserved(self):
        other = dossiers.create_dossier(example_draft(), path=self.path)
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z' WHERE id = ?", (self.fid,))
        response = await self.api.put(self.url, json={"name": "  Mon atelier renommé  "})
        self.assertEqual(response.status_code, 200, response.text)
        saved = dossiers.get_dossier(self.fid, path=self.path)
        self.assertEqual(saved.franchise.name, "Mon atelier renommé")
        self.assertGreater(saved.franchise.updated_at.year, 2000)
        self.assertEqual(response.json(), saved.model_dump(mode="json"))
        self.assertEqual(saved.model_dump(exclude={"franchise"}), self.original.model_dump(exclude={"franchise"}))
        self.assertEqual(saved.franchise.created_at, self.original.franchise.created_at)
        self.assertEqual(saved.franchise.root_anilist_id, self.original.franchise.root_anilist_id)
        self.assertEqual(dossiers.get_dossier(other.franchise.id, path=self.path), other)
        self.assertEqual(next(item.franchise.name for item in dossiers.list_dossiers(path=self.path)
                              if item.franchise.id == self.fid), saved.franchise.name)
        repeated = await self.api.put(self.url, json={"name": saved.franchise.name})
        self.assertEqual(repeated.json(), saved.model_dump(mode="json"))

    async def test_invalid_and_missing_dossier(self):
        for body in ({}, {"name": ""}, {"name": " \t "}, {"name": None}, {"name": 42}, {"name": "OK", "extra": True}):
            with self.subTest(body=body):
                self.assertEqual((await self.api.put(self.url, json=body)).status_code, 422)
                self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
        self.assertEqual((await self.api.put('/dossiers/999/name', json={"name": "Absent"})).status_code, 404)

    async def test_failure_during_reread_rolls_back(self):
        with patch.object(dossiers, "_read_dossier", side_effect=RuntimeError("Échec simulé")):
            with self.assertRaisesRegex(RuntimeError, "Échec simulé"):
                dossiers.rename_dossier(self.fid, DossierRenameRequest(name="Annulé"))
        self.assertEqual(dossiers.get_dossier(self.fid, path=self.path), self.original)
