"""Vérifie les économies d'appels AniList sans réseau externe."""

import asyncio
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError

from aninote.clients.anilist.cache import AniListCache
from aninote.clients.anilist.client import AniListClient
from aninote.clients.anilist.errors import AniListError, AniListSessionExpiredError, AniListUnavailableError, AnimeNotFoundError
from aninote.models.anilist import AnimeDetail


SUMMARY = {
    "anilist_id": 154587,
    "title": {"romaji": "Frieren", "english": None, "native": None},
    "format": "TV",
    "year": 2023,
}
SEARCH = {"data": {"search": {"page_info": {"current_page": 1, "has_next_page": True}, "entries": [SUMMARY]}}}
DETAIL = {"data": {"anime": {**SUMMARY, "season": "FALL", "status": "FINISHED", "episodes": 28}}}


class AniListClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "cache.sqlite3"
        self.enterContext(patch("aninote.clients.anilist.config.MIN_REQUEST_INTERVAL", 0))
        self.send = AsyncMock()
        self.http = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(self.send)))
        self.client = AniListClient(self.http, AniListCache(self.path))

    async def test_watching_reads_all_pages_and_never_writes_to_public_cache(self):
        first = {"progress": 3, "anime": {**SUMMARY, "episodes": 28, "status": "FINISHED"}}
        second = {"progress": 0, "anime": {**SUMMARY, "anilist_id": 2, "episodes": None, "status": "RELEASING"}}
        self.send.side_effect = [
            httpx.Response(200, json={"data": {"watching": {
                "page_info": {"current_page": 1, "has_next_page": True},
                "entries": [first, None, {"anime": None, "progress": None}],
            }}}),
            httpx.Response(200, json={"data": {"watching": {
                "page_info": {"current_page": 2, "has_next_page": False}, "entries": [first, second],
            }}}),
        ]
        entries = await self.client.list_watching(123, "jeton-fictif")
        self.assertEqual([(entry.anime.anilist_id, entry.progress, entry.anime.episodes) for entry in entries],
                         [(154587, 3, 28), (2, 0, None)])
        self.assertEqual([entry.anime.status for entry in entries], ["FINISHED", "RELEASING"])
        self.assertFalse(self.path.exists())
        for page, call in enumerate(self.send.await_args_list, start=1):
            outgoing = call.args[0]
            self.assertEqual(outgoing.headers["Authorization"], "Bearer jeton-fictif")
            body = json.loads(outgoing.content)
            self.assertEqual(body["variables"], {"userId": 123, "page": page, "perPage": 50})
            self.assertIn("type: ANIME, status: CURRENT", body["query"])

    async def test_watching_distinguishes_invalid_token_from_quota(self):
        for status_code, payload in ((401, {}), (400, {"errors": [{"status": 400, "message": "Invalid token"}]})):
            with self.subTest(status_code=status_code):
                self.send.return_value = httpx.Response(status_code, json=payload)
                with self.assertRaises(AniListSessionExpiredError):
                    await self.client.list_watching(123, "jeton-fictif")
        self.send.return_value = httpx.Response(429, headers={"Retry-After": "35"})
        with self.assertRaises(AniListUnavailableError) as caught:
            await self.client.list_watching(123, "jeton-fictif")
        self.assertEqual(caught.exception.retry_after, 35)

    async def test_manual_refresh_bypasses_valid_cache_then_replaces_it(self):
        old = deepcopy(DETAIL)
        old["data"]["anime"].update(status="RELEASING", episodes=None)
        self.send.side_effect = [httpx.Response(200, json=old), httpx.Response(200, json=DETAIL)]
        self.assertEqual((await self.client.detail(154587)).status, "RELEASING")
        self.assertEqual((await self.client.detail(154587)).status, "RELEASING")
        self.assertEqual(self.send.await_count, 1)
        fresh = await self.client.detail(154587, refresh=True)
        self.assertEqual(fresh.status, "FINISHED")
        self.assertEqual(fresh.episodes, 28)
        reopened = AniListClient(self.http, AniListCache(self.path))
        self.assertEqual(await reopened.detail(154587), fresh)
        self.assertEqual(self.send.await_count, 2)

    async def test_failed_refresh_preserves_previous_valid_cache(self):
        self.send.return_value = httpx.Response(200, json=DETAIL)
        old = await self.client.detail(154587)
        self.send.return_value = httpx.Response(503)
        with self.assertRaises(AniListUnavailableError):
            await self.client.detail(154587, refresh=True)
        calls = self.send.await_count
        self.assertEqual(await self.client.detail(154587), old)
        self.assertEqual(self.send.await_count, calls)

    async def test_recherche_et_detail_sont_mis_en_cache_separement(self) -> None:
        next_page = deepcopy(SEARCH)
        next_page["data"]["search"]["page_info"] = {"current_page": 2, "has_next_page": False}
        self.send.side_effect = [
            httpx.Response(200, json=SEARCH), httpx.Response(200, json=DETAIL),
            httpx.Response(200, json=next_page),
        ]

        first = await self.client.search("Frieren", 1)
        reopened = AniListClient(self.http, AniListCache(self.path))
        self.assertEqual(await reopened.search("Frieren", 1), first)
        self.assertEqual((await reopened.detail(154587)).episodes, 28)
        self.assertFalse((await reopened.search("Frieren", 2)).page_info.has_next_page)
        self.assertEqual(self.send.await_count, 3)
        variables = [json.loads(call.args[0].content)["variables"] for call in self.send.await_args_list]
        self.assertEqual(variables, [
            {"search": "Frieren", "page": 1, "perPage": 10}, {"id": 154587},
            {"search": "Frieren", "page": 2, "perPage": 10},
        ])

    async def test_recherche_en_cache_jusqua_deux_heures_apres_recuperation(self) -> None:
        self.send.side_effect = [httpx.Response(200, json=SEARCH), httpx.Response(200, json=SEARCH)]

        with patch("aninote.clients.anilist.cache.time", return_value=100.0) as clock:
            first = await self.client.search("Frieren", 1)
            self.assertEqual(self.send.await_count, 1)

            for elapsed in (20 * 60, 90 * 60):
                clock.return_value = 100.0 + elapsed
                self.assertEqual(await self.client.search("Frieren", 1), first)
                self.assertEqual(self.send.await_count, 1)

            clock.return_value = 100.0 + 2 * 60 * 60
            await self.client.search("Frieren", 1)
            self.assertEqual(self.send.await_count, 2)

    async def test_statut_et_affiches_rafraichissent_ancienne_recherche_sans_perdre_autres_caches(self) -> None:
        cache = AniListCache(self.path)
        old_key = json.dumps([1, "search", {"search": "Frieren", "page": 1, "perPage": 10}], sort_keys=True)
        old_cover_key = json.dumps([2, "search", {"search": "Frieren", "page": 1, "perPage": 10}], sort_keys=True)
        detail_key = json.dumps([4, "anime", {"id": 154587}], sort_keys=True)
        cache.put(old_key, json.dumps(SEARCH["data"]["search"]), 3600)
        cache.put(old_cover_key, json.dumps(SEARCH["data"]["search"]), 3600)
        cache.put(detail_key, json.dumps(DETAIL["data"]["anime"]), 3600)
        payload = deepcopy(SEARCH)
        image_url = "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/test.jpg"
        payload["data"]["search"]["entries"] = [
            {**SUMMARY, "coverImage": {"large": image_url}, "status": "RELEASING"},
            {**SUMMARY, "anilist_id": 2, "coverImage": None},
            {**SUMMARY, "anilist_id": 3, "coverImage": {"large": None}},
            {**SUMMARY, "anilist_id": 4},
        ]
        self.send.return_value = httpx.Response(200, json=payload)
        first = await self.client.search("Frieren", 1)
        self.assertEqual([str(entry.cover_image) if entry.cover_image else None for entry in first.entries],
                         [image_url, None, None, None])
        self.assertEqual(first.entries[0].status, "RELEASING")
        self.assertIn("coverImage { large }", json.loads(self.send.await_args.args[0].content)["query"])
        reopened = AniListClient(self.http, AniListCache(self.path))
        self.assertEqual(await reopened.search("Frieren", 1), first)
        self.assertEqual((await reopened.detail(154587)).episodes, 28)
        self.send.assert_awaited_once()
        self.assertIsNotNone(cache.get(old_key))
        self.assertIsNotNone(cache.get(old_cover_key))
        self.assertIsNotNone(cache.get(detail_key))

    async def test_ancienne_fiche_est_rafraichie_pour_couverture_par_defaut(self) -> None:
        old_key = json.dumps([1, "anime", {"id": 154587}], sort_keys=True)
        cache = AniListCache(self.path)
        cache.put(old_key, json.dumps(DETAIL["data"]["anime"]), 3600)
        payload = deepcopy(DETAIL)
        url = "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/default.jpg"
        payload["data"]["anime"]["coverImage"] = {"large": url}
        self.send.return_value = httpx.Response(200, json=payload)
        first = await self.client.detail(154587)
        self.assertEqual(str(first.cover_image), url)
        key = json.dumps([4, "anime", {"id": 154587}], sort_keys=True)
        self.assertNotIn("cover_image", json.loads(cache.get(key)))
        cached = await self.client.detail(154587)
        self.assertIsNone(cached.cover_image)
        self.send.assert_awaited_once()
        self.assertIsNotNone(cache.get(old_key))

    async def test_seules_les_recherches_conservent_les_affiches_dans_le_cache(self):
        image = "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/default.jpg"
        detail_payload = deepcopy(DETAIL)
        detail_payload["data"]["anime"]["coverImage"] = {"large": image}
        search_payload = deepcopy(SEARCH)
        search_payload["data"]["search"]["entries"][0]["coverImage"] = {"large": image}
        self.send.side_effect = [
            httpx.Response(200, json=detail_payload),
            httpx.Response(200, json=search_payload),
        ]

        fresh_detail = await self.client.detail(154587)
        await self.client.search("Frieren", 1)

        detail_key = json.dumps([4, "anime", {"id": 154587}], sort_keys=True)
        search_key = json.dumps([3, "search", {"search": "Frieren", "page": 1, "perPage": 10}], sort_keys=True)
        self.assertEqual(str(fresh_detail.cover_image), image)
        self.assertNotIn("cover_image", json.loads(AniListCache(self.path).get(detail_key)))
        self.assertEqual(json.loads(AniListCache(self.path).get(search_key))["entries"][0]["cover_image"], image)

    async def test_fiche_enrichie_rafraichit_v2_et_reste_en_cache(self) -> None:
        cache = AniListCache(self.path)
        old_key = json.dumps([2, "anime", {"id": 154587}], sort_keys=True)
        cache.put(old_key, json.dumps(DETAIL["data"]["anime"]), 3600)
        payload = deepcopy(DETAIL)
        payload["data"]["anime"].update({
            "average_score": 91, "genres": ["Adventure", "Fantasy"],
            "studios": {"nodes": [{"name": "MADHOUSE"}, {"name": "Autre studio"}, None]},
        })
        self.send.return_value = httpx.Response(200, json=payload)

        first = await self.client.detail(154587)
        self.assertEqual(first.average_score, 91)
        self.assertEqual(first.genres, ["Adventure", "Fantasy"])
        self.assertEqual(first.studios, ["MADHOUSE", "Autre studio"])
        request = json.loads(self.send.await_args.args[0].content)
        self.assertIn("average_score: averageScore", request["query"])
        self.assertIn("studios(isMain: true)", request["query"])
        self.assertIn("genres", request["query"])
        reopened = AniListClient(self.http, AniListCache(self.path))
        self.assertEqual(await reopened.detail(154587), first)
        self.send.assert_awaited_once()
        self.assertIsNotNone(cache.get(old_key))

    async def test_fiche_accepte_metadonnees_inconnues(self) -> None:
        payload = deepcopy(DETAIL)
        payload["data"]["anime"].update({"average_score": None, "genres": None, "studios": {"nodes": None}})
        self.send.return_value = httpx.Response(200, json=payload)
        detail = await self.client.detail(154587)
        self.assertIsNone(detail.average_score)
        self.assertEqual(detail.genres, [])
        self.assertEqual(detail.studios, [])
        self.assertEqual(await self.client.detail(154587), detail)
        self.send.assert_awaited_once()

    def test_score_borne_sur_cent_sans_confondre_zero_et_absence(self) -> None:
        values = DETAIL["data"]["anime"]
        self.assertIsNone(AnimeDetail.model_validate(values).average_score)
        for score in (0, 100):
            self.assertEqual(AnimeDetail.model_validate({**values, "average_score": score}).average_score, score)
        for score in (-1, 101):
            with self.subTest(score=score), self.assertRaises(ValidationError):
                AnimeDetail.model_validate({**values, "average_score": score})

    async def test_relations_anime_filtrees_et_mises_en_cache_separement_du_detail(self) -> None:
        edges = [
            {"relation_type": "SEQUEL", "entry": {**SUMMARY, "anilist_id": 2, "media_type": "ANIME"}},
            {"relation_type": "SOURCE", "entry": {**SUMMARY, "anilist_id": 3, "media_type": "MANGA"}},
            {"relation_type": "SIDE_STORY", "entry": {**SUMMARY, "anilist_id": 4, "media_type": "ANIME"}},
        ]
        payload = {"data": {"relations": {**SUMMARY, "relations": {"edges": edges}}}}
        self.send.side_effect = [httpx.Response(200, json=DETAIL), httpx.Response(200, json=payload)]

        self.assertEqual((await self.client.detail(154587)).episodes, 28)
        first = await self.client.relations(154587)
        self.assertEqual(first.anilist_id, 154587)
        self.assertEqual(
            [(edge.relation_type, edge.entry.anilist_id) for edge in first.relations],
            [("SEQUEL", 2), ("SIDE_STORY", 4)],
        )
        reopened = AniListClient(self.http, AniListCache(self.path))
        self.assertEqual(await reopened.relations(154587), first)
        self.assertEqual(self.send.await_count, 2)
        request = json.loads(self.send.await_args.args[0].content)
        self.assertIn("relationType(version: 3)", request["query"])
        self.assertEqual(request["variables"], {"id": 154587})

    async def test_relations_vides_valides_et_reutilisables(self) -> None:
        payload = {"data": {"relations": {**SUMMARY, "relations": {"edges": []}}}}
        self.send.return_value = httpx.Response(200, json=payload)
        self.assertEqual((await self.client.relations(154587)).relations, [])
        self.assertEqual((await self.client.relations(154587)).relations, [])
        self.send.assert_awaited_once()

    async def test_relations_anime_introuvable(self) -> None:
        for response in (
            httpx.Response(404),
            httpx.Response(200, json={"errors": [{"status": 404}]}),
            httpx.Response(200, json={"data": {"relations": None}}),
        ):
            with self.subTest(response=response):
                self.send.return_value = response
                with self.assertRaises(AnimeNotFoundError):
                    await self.client.relations(154587)
        self.assertEqual(self.send.await_count, 3)

    async def test_une_reponse_lente_ne_bloque_pas_une_autre_demande(self) -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def respond(request: httpx.Request) -> httpx.Response:
            if "search" in json.loads(request.content)["variables"]:
                started.set()
                await release.wait()
                return httpx.Response(200, json=SEARCH)
            return httpx.Response(200, json=DETAIL)

        self.send.side_effect = respond
        search = asyncio.create_task(self.client.search("Frieren", 1))
        try:
            await asyncio.wait_for(started.wait(), timeout=3)
            detail = await asyncio.wait_for(self.client.detail(154587), timeout=3)
            self.assertEqual(detail.episodes, 28)
            self.assertFalse(search.done())
        finally:
            release.set()
            await asyncio.wait_for(search, timeout=3)

    async def test_une_seule_relance_et_journal_des_tentatives(self) -> None:
        self.send.side_effect = [httpx.Response(502), httpx.Response(504)]
        with self.assertLogs("uvicorn.error.aninote.anilist", "INFO") as logs:
            with self.assertRaises(AniListUnavailableError):
                await self.client.search("Frieren", 1)
        self.assertEqual(self.send.await_count, 2)
        self.assertIn("attempt=1 status=502", logs.output[0])
        self.assertIn("attempt=2 status=504", logs.output[1])
        self.assertNotIn("Frieren", "".join(logs.output))

    async def test_retry_after_suspend_le_reseau_mais_le_cache_reste_disponible(self) -> None:
        self.send.side_effect = [
            httpx.Response(200, json=SEARCH), httpx.Response(429, headers={"Retry-After": "17"}),
        ]
        original = await self.client.search("Frieren", 1)
        for anime_id in (154587, 1):
            with self.assertRaises(AniListUnavailableError) as caught:
                await self.client.detail(anime_id)
            self.assertIn(caught.exception.retry_after, range(1, 18))
        self.assertEqual(await self.client.search("Frieren", 1), original)
        self.assertEqual(self.send.await_count, 2)

    async def test_espacement_adapte_au_quota_annonce(self) -> None:
        self.send.side_effect = [
            httpx.Response(200, json=SEARCH, headers={"X-RateLimit-Limit": "12"}),
            httpx.Response(200, json=DETAIL),
        ]
        async def advance_clock(delay: float) -> None:
            clock.return_value += delay

        with (
            patch("aninote.clients.anilist.client.monotonic", return_value=100.0) as clock,
            patch("aninote.clients.anilist.client.asyncio.sleep", side_effect=advance_clock) as sleep,
        ):
            await self.client.search("Frieren", 1)
            await self.client.detail(154587)
        sleep.assert_awaited_once_with(5.0)

    async def test_erreur_graphql_partielle_et_absence_ne_polluent_pas_le_cache(self) -> None:
        partial = {**DETAIL, "errors": [{"message": "Partial failure", "status": 400}]}
        self.send.side_effect = [
            httpx.Response(200, json=partial), httpx.Response(404), httpx.Response(200, json=DETAIL),
        ]
        with self.assertRaises(AniListError) as caught:
            await self.client.detail(154587)
        self.assertEqual(caught.exception.status_code, 502)
        with self.assertRaises(AnimeNotFoundError):
            await self.client.detail(154587)
        self.assertEqual((await self.client.detail(154587)).anilist_id, 154587)
        self.assertEqual(self.send.await_count, 3)


class AniListCacheTests(unittest.TestCase):
    def test_expiration_et_eviction_des_reponses_les_plus_anciennes(self) -> None:
        with (
            TemporaryDirectory() as directory,
            patch("aninote.clients.anilist.cache.CACHE_CAPACITY", 2),
            patch("aninote.clients.anilist.cache.time") as clock,
        ):
            cache = AniListCache(Path(directory) / "cache.sqlite3")
            clock.return_value = 100
            cache.put("old", "old response", 100)
            clock.return_value = 101
            cache.put("short", "short response", 10)
            clock.return_value = 102
            cache.put("new", "new response", 100)
            self.assertIsNone(cache.get("old"))
            self.assertEqual(cache.get("short"), "short response")
            clock.return_value = 111
            self.assertIsNone(cache.get("short"))
            self.assertEqual(cache.get("new"), "new response")
