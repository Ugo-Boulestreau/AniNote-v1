"""Import idempotent de captures sans réseau AniNote sur des bases temporaires."""

from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx

from aninote.clients.capture_inbox import CaptureInboxClient, CaptureInboxUnavailableError
from aninote.main import app
from aninote.models.capture_inbox import CaptureInboxItem
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.models.dossier.dossier import DossierCreate
from aninote.storage import capture_inbox, dossiers, sources
from aninote.storage.database import open_database


class CaptureInboxStorageTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "capture-import.sqlite3"
        self.dossier = dossiers.create_dossier(DossierCreate(
            name="Dossier de capture",
            anime_entries=[{"anilist_id": 1001, "title": "Œuvre"}],
        ), path=self.path)
        self.other = dossiers.create_dossier(DossierCreate(
            name="Autre dossier",
            anime_entries=[{"anilist_id": 1002, "title": "Autre œuvre"}],
        ), path=self.path)
        self.capture_id = uuid4()
        self.source = SourceCreateRequest(
            url="https://x.com/example/status/123",
            title="Fil à relire",
        )

    def test_source_et_recu_sont_ecrits_atomiquement_et_deuxieme_import_est_idempotent(self):
        source, franchise_id, duplicate = sources.import_captured_source(
            str(self.capture_id), self.dossier.franchise.id, self.source, path=self.path,
        )
        self.assertFalse(duplicate)
        self.assertEqual(franchise_id, self.dossier.franchise.id)
        self.assertEqual(source.title, "Fil à relire")
        self.assertIsNone(source.anime_entry_id)
        self.assertEqual(capture_inbox.capture_receipt(self.capture_id, path=self.path),
                         (self.dossier.franchise.id, source.id))
        self.assertEqual(capture_inbox.imported_capture_ids([self.capture_id], path=self.path),
                         {self.capture_id})

        repeated, original_franchise_id, duplicate = sources.import_captured_source(
            str(self.capture_id), self.other.franchise.id,
            SourceCreateRequest(url=self.source.url, title="Autre titre"),
            path=self.path,
        )
        self.assertTrue(duplicate)
        self.assertIsNone(repeated)
        self.assertEqual(original_franchise_id, self.dossier.franchise.id)
        self.assertEqual(len(dossiers.get_dossier(self.dossier.franchise.id, path=self.path).sources), 1)
        self.assertEqual(dossiers.get_dossier(self.other.franchise.id, path=self.path).sources, [])

    def test_erreur_avant_le_recu_ne_conserve_pas_une_source_orpheline(self):
        with open_database(self.path) as connection:
            connection.execute("""
                CREATE TRIGGER reject_capture_receipt
                BEFORE INSERT ON capture_import_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'simulation de panne du reçu');
                END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulation de panne"):
            sources.import_captured_source(
                str(self.capture_id), self.dossier.franchise.id, self.source, path=self.path,
            )
        self.assertEqual(dossiers.get_dossier(self.dossier.franchise.id, path=self.path).sources, [])
        self.assertIsNone(capture_inbox.capture_receipt(self.capture_id, path=self.path))


class FakeCaptureInboxClient:
    def __init__(self, items, *, fail_acknowledgements=False):
        self.items = items
        self.fail_acknowledgements = fail_acknowledgements
        self.acknowledged = []
        self.list_calls = 0

    async def list_captures(self):
        self.list_calls += 1
        return self.items

    async def acknowledge(self, capture_id):
        if self.fail_acknowledgements:
            raise CaptureInboxUnavailableError("Acquittement indisponible.")
        self.acknowledged.append(capture_id)


class CaptureInboxApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "capture-api.sqlite3"
        self.dossier = dossiers.create_dossier(DossierCreate(
            name="Dossier HTTP",
            anime_entries=[{"anilist_id": 2001, "title": "Œuvre HTTP"}],
        ), path=self.path)
        self.capture_id = uuid4()
        self.item = CaptureInboxItem(
            id=self.capture_id,
            url="https://x.com/example/status/456",
            label="Titre partagé",
            created_at="2026-11-19T10:00:00Z",
        )
        self.client = FakeCaptureInboxClient([self.item])
        self.previous_client = getattr(app.state, "capture_inbox", None)
        app.state.capture_inbox = self.client
        self.enterContext(patch.object(
            sources, "import_captured_source", partial(sources.import_captured_source, path=self.path),
        ))
        self.enterContext(patch.object(
            capture_inbox, "imported_capture_ids", partial(capture_inbox.imported_capture_ids, path=self.path),
        ))
        self.enterContext(patch.object(
            capture_inbox, "capture_receipt", partial(capture_inbox.capture_receipt, path=self.path),
        ))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ))

    async def asyncTearDown(self):
        if self.previous_client is None:
            delattr(app.state, "capture_inbox")
        else:
            app.state.capture_inbox = self.previous_client

    async def test_import_choisit_un_dossier_et_rejoue_sans_creer_de_doublon(self):
        response = await self.api.post("/capture-inbox/import", json={
            "capture_id": str(self.capture_id),
            "franchise_id": self.dossier.franchise.id,
            "title": "Titre corrigé",
        })
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertFalse(payload["already_imported"])
        self.assertFalse(payload["acknowledgement_pending"])
        self.assertEqual(payload["source"]["title"], "Titre corrigé")
        self.assertEqual(payload["source"]["url"], str(self.item.url))
        self.assertEqual(payload["franchise_id"], self.dossier.franchise.id)
        self.assertEqual(self.client.acknowledged, [str(self.capture_id)])

        repeated = await self.api.post("/capture-inbox/import", json={
            "capture_id": str(self.capture_id),
            "franchise_id": self.dossier.franchise.id + 100,
        })
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.json()["already_imported"])
        self.assertEqual(repeated.json()["franchise_id"], self.dossier.franchise.id)
        self.assertIsNone(repeated.json()["source"])
        self.assertEqual(self.client.list_calls, 1)
        self.assertEqual(len(dossiers.get_dossier(self.dossier.franchise.id, path=self.path).sources), 1)

    async def test_import_dans_une_oeuvre_et_repetition_ne_deplace_pas_la_source(self):
        anime_id = self.dossier.anime_entries[0].anime_entry.id
        response = await self.api.post("/capture-inbox/import", json={
            "capture_id": str(self.capture_id), "franchise_id": self.dossier.franchise.id,
            "anime_entry_id": anime_id,
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["source"]["anime_entry_id"], anime_id)
        repeated = await self.api.post("/capture-inbox/import", json={
            "capture_id": str(self.capture_id), "franchise_id": self.dossier.franchise.id,
            "anime_entry_id": None,
        })
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.json()["already_imported"])
        stored = dossiers.get_dossier(self.dossier.franchise.id, path=self.path).sources
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0].anime_entry_id, anime_id)

    async def test_oeuvre_hors_dossier_refusee_sans_source_recu_ou_acquittement(self):
        other = dossiers.create_dossier(DossierCreate(name="Autre", anime_entries=[
            {"anilist_id": 3001, "title": "Autre œuvre"},
        ]), path=self.path)
        before = self.path.read_bytes()
        for anime_id, expected in ((other.anime_entries[0].anime_entry.id, 422), (99999, 422), (0, 422)):
            response = await self.api.post("/capture-inbox/import", json={
                "capture_id": str(self.capture_id), "franchise_id": self.dossier.franchise.id,
                "anime_entry_id": anime_id,
            })
            self.assertEqual(response.status_code, expected, response.text)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.client.acknowledged, [])
        self.assertIsNone(capture_inbox.capture_receipt(self.capture_id, path=self.path))

    async def test_sync_acquitte_les_deja_importes_et_retourne_le_reste(self):
        other_id = uuid4()
        sources.import_captured_source(
            str(self.capture_id), self.dossier.franchise.id,
            SourceCreateRequest(url=self.item.url, title=self.item.label),
            path=self.path,
        )
        self.client.items = [
            self.item,
            CaptureInboxItem(
                id=other_id, url="https://example.com/pending", label="À importer",
                created_at="2026-11-19T10:01:00Z",
            ),
        ]
        response = await self.api.post("/capture-inbox/sync")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["acknowledged_imports"], 1)
        self.assertEqual([item["id"] for item in response.json()["captures"]], [str(other_id)])
        self.assertEqual(self.client.acknowledged, [str(self.capture_id)])

    async def test_acquittement_indisponible_est_signale_sans_annuler_la_creation(self):
        self.client.fail_acknowledgements = True
        response = await self.api.post("/capture-inbox/import", json={
            "capture_id": str(self.capture_id),
            "franchise_id": self.dossier.franchise.id,
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["acknowledgement_pending"])
        self.assertEqual(len(dossiers.get_dossier(self.dossier.franchise.id, path=self.path).sources), 1)
        self.assertIsNotNone(capture_inbox.capture_receipt(self.capture_id, path=self.path))

    async def test_boite_non_configuree_capture_absente_et_validation(self):
        app.state.capture_inbox = None
        self.assertEqual((await self.api.post("/capture-inbox/sync")).status_code, 503)
        app.state.capture_inbox = self.client
        absent = await self.api.post("/capture-inbox/import", json={
            "capture_id": str(uuid4()), "franchise_id": self.dossier.franchise.id,
        })
        self.assertEqual(absent.status_code, 404)
        self.assertEqual((await self.api.post("/capture-inbox/import", json={
            "capture_id": "not-a-uuid", "franchise_id": self.dossier.franchise.id,
        })).status_code, 422)


class CaptureInboxClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_requests_authentifies_et_valide_le_contrat_distant(self):
        requests = []

        async def send(request):
            requests.append(request)
            if request.method == "GET":
                return httpx.Response(200, json=[{
                    "id": str(uuid4()),
                    "url": "https://example.com/link",
                    "label": "Lien",
                    "created_at": "2026-11-19T10:00:00Z",
                }])
            return httpx.Response(204)

        http = httpx.AsyncClient(transport=httpx.MockTransport(send))
        async with http:
            client = CaptureInboxClient(http, "https://capture.example", "x" * 40)
            self.assertEqual(len(await client.list_captures()), 1)
            await client.acknowledge("12345678-1234-1234-1234-123456789abc")
        self.assertTrue(all(request.headers["authorization"] == "Bearer " + "x" * 40 for request in requests))
        self.assertEqual(requests[0].url.path, "/api/sync/captures")
        self.assertEqual(requests[1].method, "DELETE")

    async def test_refuse_url_http_non_locale_et_jeton_trop_court(self):
        async def send(_request):
            return httpx.Response(200, json=[])

        async with httpx.AsyncClient(transport=httpx.MockTransport(send)) as http:
            for url, token in (
                ("http://capture.example", "x" * 40),
                ("https://user:pass@capture.example", "x" * 40),
                ("https://capture.example/path", "x" * 40),
                ("https://capture.example", "short"),
            ):
                with self.subTest(url=url, token_length=len(token)), self.assertRaises(ValueError):
                    CaptureInboxClient(http, url, token)


if __name__ == "__main__":
    unittest.main()
