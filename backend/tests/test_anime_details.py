"""Initialisation unique et relecture locale des fiches d’œuvres."""

from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from aninote.clients.anilist.errors import AniListUnavailableError
from aninote.main import app
from aninote.models.anilist import AnimeDetail
from aninote.models.dossier.dossier import DossierCreate
from aninote.storage import dossiers
from test_dossier_storage import example_draft, populate_dossier


class AnimeDetailsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "details.sqlite3"
        self.original = populate_dossier(self.path)
        self.fid = self.original.franchise.id
        self.entry = self.original.anime_entries[0].anime_entry
        self.detail = AnimeDetail.model_validate({
            "anilist_id": self.entry.anilist_id, "title": None, "format": "TV", "year": 2026,
            "episodes": 12, "season": "FALL", "status": "FINISHED", "average_score": 80,
            "studios": ["Studio"], "genres": ["Comedy"], "cover_image": "https://example.com/poster.jpg",
        })
        self.client = AsyncMock()
        self.client.detail.return_value = self.detail
        self.enterContext(patch.object(app.state, "anilist", self.client, create=True))
        for name in ("get_anime_entry", "save_anime_details", "get_dossier"):
            self.enterContext(patch.object(dossiers, name, partial(getattr(dossiers, name), path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        self.url = f"/dossiers/{self.fid}/anime/{self.entry.id}/details"

    async def test_initialized_once_and_returned_in_dossier_after_reopening(self):
        response = await self.api.post(self.url)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["details"], self.detail.model_dump(mode="json"))
        # Même sans fournisseur disponible, la base conserve la fiche après relecture.
        self.client.detail.side_effect = AssertionError("Aucun nouvel appel AniList attendu")
        self.assertEqual((await self.api.post(self.url)).json(), response.json())
        reread = await self.api.get(f"/dossiers/{self.fid}")
        self.assertEqual(reread.json()["anime_entries"][0]["anime_entry"]["details"], response.json()["details"])
        self.assertEqual(dossiers.get_dossier(self.fid).anime_entries[0].anime_entry.details, self.detail)
        self.client.detail.assert_awaited_once_with(self.entry.anilist_id, refresh=True)

    async def test_missing_image_is_also_a_completed_initialization(self):
        self.client.detail.return_value = self.detail.model_copy(update={"cover_image": None})
        first = await self.api.post(self.url)
        self.assertEqual(first.status_code, 200)
        self.assertIsNone(first.json()["details"]["cover_image"])
        self.assertEqual((await self.api.post(self.url)).json(), first.json())
        self.client.detail.assert_awaited_once()

    async def test_shared_entry_reuses_saved_details_without_overwriting(self):
        other = dossiers.create_dossier(example_draft(), path=self.path)
        await self.api.post(self.url)
        self.client.detail.side_effect = AssertionError("Fiche déjà enregistrée")
        other_url = f"/dossiers/{other.franchise.id}/anime/{self.entry.id}/details"
        response = await self.api.post(other_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["details"], self.detail.model_dump(mode="json"))
        changed = AnimeDetail.model_validate({**self.detail.model_dump(), "cover_image": "https://example.com/new.jpg"})
        self.assertEqual(dossiers.save_anime_details(self.fid, self.entry.id, changed).details, self.detail)
        self.client.detail.assert_awaited_once()

    async def test_invalid_context_is_rejected_before_any_external_call(self):
        other = dossiers.create_dossier(DossierCreate(name="Autre", anime_entries=[{"anilist_id": 42, "title": "Autre"}]), path=self.path)
        for url in (f"/dossiers/999/anime/{self.entry.id}/details",
                    f"/dossiers/{other.franchise.id}/anime/{self.entry.id}/details",
                    f"/dossiers/{self.fid}/anime/999/details"):
            self.assertEqual((await self.api.post(url)).status_code, 404)
        self.client.detail.assert_not_awaited()
        wrong = self.detail.model_copy(update={"anilist_id": 99})
        with self.assertRaises(ValueError):
            dossiers.save_anime_details(self.fid, self.entry.id, wrong)
        self.assertIsNone(dossiers.get_anime_entry(self.fid, self.entry.id).details)

    async def test_failure_keeps_entry_uninitialized_and_allows_retry(self):
        self.client.detail.side_effect = AniListUnavailableError("Indisponible")
        self.assertEqual((await self.api.post(self.url)).status_code, 503)
        self.assertIsNone(dossiers.get_anime_entry(self.fid, self.entry.id).details)
        self.client.detail.side_effect = None
        self.assertEqual((await self.api.post(self.url)).status_code, 200)
        self.assertEqual(self.client.detail.await_count, 2)
        self.client.detail.assert_awaited_with(self.entry.anilist_id, refresh=True)

    async def test_manual_refresh_updates_persisted_details_and_preserves_personal_contents(self):
        self.client.detail.return_value = self.detail.model_copy(update={"status": "RELEASING", "episodes": None})
        await self.api.post(self.url)
        before = dossiers.get_dossier(self.fid)
        self.client.detail.return_value = self.detail
        response = await self.api.post(self.url + "/refresh")
        self.assertEqual(response.status_code, 200, response.text)
        self.client.detail.assert_awaited_with(self.entry.anilist_id, refresh=True)
        saved = dossiers.get_dossier(self.fid)
        self.assertEqual(saved.anime_entries[0].anime_entry.details, self.detail)
        self.assertEqual(saved.model_dump(exclude={"anime_entries"}), before.model_dump(exclude={"anime_entries"}))
        self.assertEqual(saved.anime_entries[1:], before.anime_entries[1:])
        self.assertEqual(saved.anime_entries[0].documentation_status, before.anime_entries[0].documentation_status)
        self.client.detail.side_effect = AssertionError("Lecture locale attendue")
        self.assertEqual((await self.api.post(self.url)).json(), response.json())

    async def test_failed_refresh_preserves_previous_snapshot(self):
        await self.api.post(self.url)
        before = dossiers.get_dossier(self.fid)
        self.client.detail.side_effect = AniListUnavailableError("Indisponible")
        self.assertEqual((await self.api.post(self.url + "/refresh")).status_code, 503)
        self.assertEqual(dossiers.get_dossier(self.fid), before)

    async def test_refresh_checks_context_before_network_and_shared_details_are_updated(self):
        self.assertEqual((await self.api.post(f"/dossiers/999/anime/{self.entry.id}/details/refresh")).status_code, 404)
        self.client.detail.assert_not_awaited()
        await self.api.post(self.url)
        other = dossiers.create_dossier(example_draft(), path=self.path)
        fresh = self.detail.model_copy(update={"average_score": 85})
        self.client.detail.return_value = fresh
        self.assertEqual((await self.api.post(self.url + "/refresh")).status_code, 200)
        self.assertEqual(dossiers.get_dossier(other.franchise.id).anime_entries[0].anime_entry.details, fresh)
