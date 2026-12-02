"""Vérifie le parcours, le cache et le budget via un transport HTTP simulé."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from aninote.clients.anilist.cache import AniListCache
from aninote.clients.anilist.client import AniListClient
from aninote.main import app
from aninote.services.anime_exploration import explore_relations


def summary(anime_id: int) -> dict:
    return {"anilist_id": anime_id, "title": None, "format": "TV", "year": None}


def anime(anime_id: int, *links: tuple[int, str]) -> dict:
    return {**summary(anime_id), "relations": {"edges": [
        {"entry": {**summary(target), "media_type": "ANIME"}, "relation_type": kind}
        for target, kind in links
    ]}}


def direct_response(entry: dict) -> httpx.Response:
    return httpx.Response(200, json={"data": {"relations": entry}})


def batch_response(*entries: dict) -> httpx.Response:
    return httpx.Response(200, json={"data": {"relations_batch": {"entries": entries}}})


class AnimeExplorationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("aninote.clients.anilist.config.MIN_REQUEST_INTERVAL", 0))
        self.send = AsyncMock()
        http = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(self.send)))
        self.client = AniListClient(http, AniListCache(Path(directory) / "cache.sqlite3"))

    async def test_suit_la_chaine_et_collecte_les_annexes_sans_les_explorer(self) -> None:
        root = anime(1, (4, "SIDE_STORY"), (2, "SEQUEL"), (3, "CHARACTER"), (5, "SIDE_STORY"), (9, "PREQUEL"))
        self.send.side_effect = [
            direct_response(root),
            batch_response(anime(9, (1, "SEQUEL")), anime(2, (1, "PREQUEL"), (5, "SEQUEL"), (6, "CHARACTER"), (7, "SIDE_STORY"))),
            batch_response(anime(5, (2, "PREQUEL"), (8, "SIDE_STORY"))),
        ]

        result = await explore_relations(self.client, 1)
        self.assertEqual(
            [(entry.anilist_id, entry.depth) for entry in result.entries],
            [(1, 0), (2, 1), (9, 1), (5, 2), (4, 1), (7, 2), (8, 3)],
        )
        self.assertEqual(
            [(link.source_id, link.target_id) for link in result.links],
            [(1, 2), (1, 9), (2, 1), (2, 5), (9, 1), (5, 2), (1, 4), (1, 5), (2, 7), (5, 8)],
        )
        self.assertFalse(result.partial)
        self.assertEqual(result.unexplored_ids, [])
        self.assertEqual(result.http_attempts, 3)

        unfiltered = await explore_relations(self.client, 1, excluded_relation_types=set())
        self.assertEqual({entry.anilist_id for entry in unfiltered.entries}, set(range(1, 10)))
        self.assertEqual(unfiltered.http_attempts, 0)
        variables = [json.loads(call.args[0].content)["variables"] for call in self.send.await_args_list]
        self.assertEqual(variables, [{"id": 1}, {"ids": [2, 9], "perPage": 2}, {"ids": [5], "perPage": 1}])

    async def test_chaine_de_huit_saisons_complete_au_premier_passage(self) -> None:
        self.send.side_effect = [
            direct_response(anime(1, (2, "SEQUEL"))),
            *(batch_response(anime(anime_id, (anime_id + 1, "SEQUEL"))) for anime_id in range(2, 8)),
            batch_response(anime(8)),
        ]

        first = await explore_relations(self.client, 1)
        self.assertEqual([entry.anilist_id for entry in first.entries], list(range(1, 9)))
        self.assertEqual(first.http_attempts, 8)
        self.assertFalse(first.partial)

        cached = await explore_relations(self.client, 1)
        self.assertEqual(cached.entries, first.entries)
        self.assertEqual(cached.http_attempts, 0)
        self.assertEqual(self.send.await_count, 8)

    async def test_budget_compte_les_relances_et_conserve_le_cache_meme_epuise(self) -> None:
        self.send.side_effect = [
            direct_response(anime(32, (50, "SEQUEL"))),
            direct_response(anime(50, (53, "SEQUEL"))),
            direct_response(anime(53)),
        ]
        for anime_id in (32, 50, 53):
            await self.client.relations(anime_id)
        self.send.reset_mock()
        self.send.side_effect = [
            direct_response(anime(1, *((anime_id, "SEQUEL") for anime_id in range(2, 37)))),
            httpx.Response(502),
            batch_response(anime(2, (51, "SEQUEL")), *(anime(anime_id) for anime_id in range(3, 12))),
            httpx.ConnectTimeout("Délai simulé"),
            batch_response(anime(12, (52, "SEQUEL")), *(anime(anime_id) for anime_id in range(13, 22))),
            httpx.Response(502),
            batch_response(*(anime(anime_id) for anime_id in range(22, 32))),
            httpx.Response(502),
            batch_response(*(anime(anime_id) for anime_id in range(33, 37))),
            httpx.Response(503),
        ]

        result = await explore_relations(self.client, 1)
        self.assertEqual(result.http_attempts, 10)
        self.assertEqual(self.send.await_count, 10)
        self.assertEqual(result.partial_reasons, ["request_limit"])
        self.assertEqual(result.unexplored_ids, [51, 52])
        self.assertEqual((result.links[-1].source_id, result.links[-1].target_id), (50, 53))

    async def test_limite_de_quarante_oeuvres_priorise_les_saisons(self) -> None:
        root = anime(1, *((anime_id, "SIDE_STORY") for anime_id in range(4, 47)), (2, "SEQUEL"))
        self.send.side_effect = [direct_response(root), batch_response(anime(2, (3, "SEQUEL"))), batch_response(anime(3))]
        result = await explore_relations(self.client, 1)
        self.assertEqual([entry.anilist_id for entry in result.entries], list(range(1, 41)))
        self.assertEqual([link.target_id for link in result.links], list(range(2, 41)))
        self.assertEqual(result.partial_reasons, ["entry_limit"])
        self.assertEqual(result.http_attempts, 3)

    async def test_resume_conserve_si_une_entree_est_absente_du_lot(self) -> None:
        self.send.side_effect = [
            direct_response(anime(1, (2, "SEQUEL"), (3, "PREQUEL"))), batch_response(anime(2)),
        ]
        result = await explore_relations(self.client, 1)
        self.assertTrue(result.partial)
        self.assertEqual(result.partial_reasons, ["unavailable_relations"])
        self.assertEqual(result.unexplored_ids, [3])
        self.assertEqual([entry.anilist_id for entry in result.entries], [1, 2, 3])

    async def test_route_expose_le_filtre_et_le_compteur(self) -> None:
        self.send.return_value = direct_response(anime(1, (2, "CHARACTER"), (3, "OTHER")))
        with patch.object(app.state, "anilist", self.client, create=True):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
                first = await api.get("/anime/1/relations")
                filtered = await api.get("/anime/1/relations?exclude=character&exclude=OTHER")
                unfiltered = await api.get("/anime/1/relations?exclude=")
                invalid = await api.get("/anime/0/relations")

        for response, ids, count in ((first, [1, 3], 1), (filtered, [1], 0), (unfiltered, [1, 2, 3], 0)):
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual([entry["anilist_id"] for entry in payload["entries"]], ids)
            self.assertEqual(payload["http_attempts"], count)
        self.assertEqual(invalid.status_code, 422)
        self.send.assert_awaited_once()

    async def test_route_expose_le_compteur_meme_en_cas_erreur(self) -> None:
        self.send.side_effect = [httpx.Response(404), httpx.Response(429, headers={"Retry-After": "17"})]
        with patch.object(app.state, "anilist", self.client, create=True):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
                missing = await api.get("/anime/1/relations")
                limited = await api.get("/anime/2/relations")
                paused = await api.get("/anime/3/relations")

        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["http_attempts"], 1)
        self.assertEqual(limited.status_code, 503)
        self.assertIn(int(limited.headers["Retry-After"]), range(1, 18))
        self.assertEqual(limited.json()["http_attempts"], 1)
        self.assertEqual(paused.status_code, 503)
        self.assertEqual(paused.json()["http_attempts"], 0)
        self.assertEqual(self.send.await_count, 2)
