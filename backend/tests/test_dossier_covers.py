"""Couvertures URL/fichiers, remplacement et nettoyage sur stockage temporaire."""

from functools import partial
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from aninote.main import app
from aninote.models.dossier.dossier import DossierCreate
from aninote.route import covers
from aninote.storage import dossiers
from aninote.storage.cover_images import local_cover_path


class DossierCoverTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "test.sqlite3"
        for name in ("get_dossier", "set_dossier_cover", "delete_dossier"):
            self.enterContext(patch.object(dossiers, name, partial(getattr(dossiers, name), path=self.path)))
        self.enterContext(patch.object(covers, "DEFAULT_DATABASE_PATH", self.path))
        self.dossier = dossiers.create_dossier(DossierCreate.model_validate({
            "name": "Images", "root_anilist_id": 42,
            "anime_entries": [{"anilist_id": 43, "title": "Autre œuvre que la racine"}],
        }), path=self.path)
        self.fid = self.dossier.franchise.id
        self.base = f"/dossiers/{self.fid}/cover"
        self.api = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))
        buffer = BytesIO()
        Image.new("RGB", (20, 30), "indigo").save(buffer, format="PNG")
        self.png = buffer.getvalue()

    async def upload(self, base=None):
        response = await self.api.post(f"{base or self.base}/file", files={"file": ("../../image.png", self.png, "image/png")})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["franchise"]["cover_image"]

    async def test_url_reset_and_persistence_without_changing_root(self):
        url = "https://example.com/image.jpg"
        result = await self.api.put(self.base, json={"cover_image": url})
        self.assertEqual(result.status_code, 200, result.text)
        saved = dossiers.get_dossier(self.fid)
        self.assertEqual(saved.franchise.cover_image, url)
        self.assertEqual(saved.franchise.root_anilist_id, 42)
        self.assertEqual(saved.anime_entries, self.dossier.anime_entries)
        result = await self.api.put(self.base, json={"cover_image": None})
        self.assertEqual(result.status_code, 200)
        self.assertIsNone(dossiers.get_dossier(self.fid).franchise.cover_image)

    async def test_uploaded_file_served_replaced_and_removed(self):
        first = await self.upload()
        target = local_cover_path(first, self.fid, self.path)
        self.assertTrue(target.is_file())
        response = await self.api.get(first)
        self.assertEqual(response.content, self.png)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        second = await self.upload()
        self.assertNotEqual(first, second)
        self.assertFalse(target.exists())
        self.assertEqual((await self.api.get(first)).status_code, 404)
        await self.api.put(self.base, json={"cover_image": "https://example.com/cover.webp"})
        self.assertFalse(local_cover_path(second, self.fid, self.path).exists())

    async def test_jpeg_and_webp_verified_and_served_with_correct_type(self):
        for format_name, content_type in (("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
            with self.subTest(format=format_name):
                content = BytesIO()
                Image.new("RGB", (20, 30), "indigo").save(content, format=format_name)
                response = await self.api.post(f"{self.base}/file", files={"file": ("ignored.bin", content.getvalue(), "application/octet-stream")})
                self.assertEqual(response.status_code, 200, response.text)
                saved = await self.api.get(response.json()["franchise"]["cover_image"])
                self.assertEqual(saved.headers["content-type"], content_type)
                self.assertEqual(saved.content, content.getvalue())

    async def test_dossier_deletion_cleans_only_its_own_file(self):
        first = await self.upload()
        other = dossiers.create_dossier(DossierCreate.model_validate({"name": "Autre", "anime_entries": [{"anilist_id": 44, "title": "Autre"}]}), path=self.path)
        second = await self.upload(f"/dossiers/{other.franchise.id}/cover")
        self.assertEqual((await self.api.delete(f"/dossiers/{self.fid}")).status_code, 204)
        self.assertFalse(local_cover_path(first, self.fid, self.path).exists())
        self.assertTrue(local_cover_path(second, other.franchise.id, self.path).is_file())
        self.assertEqual((await self.api.get(second)).status_code, 200)

    async def test_invalid_file_url_size_and_missing_dossier(self):
        for value in ("javascript:alert(1)", "file:///etc/passwd", "/local/image.png", ""):
            self.assertEqual((await self.api.put(self.base, json={"cover_image": value})).status_code, 422)
        for content in (b"not an image", b"<svg></svg>", b"x" * (5 * 1024 * 1024 + 1)):
            response = await self.api.post(f"{self.base}/file", files={"file": ("image.png", content, "image/png")})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual((await self.api.put("/dossiers/999/cover", json={"cover_image": None})).status_code, 404)
        self.assertEqual((await self.api.post("/dossiers/999/cover/file", files={"file": ("image.png", self.png, "image/png")})).status_code, 404)
        self.assertEqual(list(self.path.parent.glob("dossier-covers/*")), [])
        self.assertIsNone(dossiers.get_dossier(self.fid).franchise.cover_image)

    async def test_database_failure_removes_new_file_and_keeps_old_file(self):
        old = await self.upload()
        with patch.object(dossiers, "set_dossier_cover", side_effect=RuntimeError("Échec simulé")):
            with self.assertRaisesRegex(RuntimeError, "Échec simulé"):
                await self.api.post(f"{self.base}/file", files={"file": ("new.png", self.png, "image/png")})
        self.assertEqual(list(self.path.parent.glob("dossier-covers/*")), [local_cover_path(old, self.fid, self.path)])
        self.assertEqual(dossiers.get_dossier(self.fid).franchise.cover_image, old)
