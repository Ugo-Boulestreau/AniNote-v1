"""Documentation : stockage et contrat HTTP sur base temporaire."""

from contextlib import closing
from functools import partial
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from aninote.main import app
from aninote.models.dossier.documentation import SourceBase, SourceCreateRequest
from aninote.models.dossier.dossier import DossierCreate
from aninote.storage import sources
from aninote.storage.database import DatabaseSchemaError, open_database
from aninote.storage.dossiers import create_dossier, get_dossier


class SourceStorageTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "sources.sqlite3"
        self.dossier = create_dossier(DossierCreate.model_validate({
            "name": "Documentation fictive",
            "anime_entries": [{"anilist_id": 1001, "title": "Œuvre fictive"}],
        }), path=self.path)
        self.franchise_id = self.dossier.franchise.id
        self.anime_entry_id = self.dossier.anime_entries[0].anime_entry.id
        self.input = SourceCreateRequest(
            url="https://x.com/example/status/123", title="Notes sur un fil fictif",
            platform="x", category="social_post", anime_entry_id=self.anime_entry_id,
        )

    def set_old_dates(self):
        with open_database(self.path) as connection:
            connection.execute("UPDATE franchises SET updated_at = '2000-01-01T00:00:00Z'")

    def test_theme_facultatif_modifiable_et_suppression_du_badge(self):
        source = sources.create_source(self.franchise_id, SourceCreateRequest(
            **{**self.input.model_dump(), "source_theme": "  Industrie  "},
        ), path=self.path)
        self.assertEqual(source.source_theme, "Industrie")
        for theme in ("Narration", "Mise en scène", "Autre thème personnel", None):
            with self.subTest(theme=theme):
                source = sources.update_source(self.franchise_id, source.id, SourceBase(
                    url=source.url, title=source.title, source_theme=theme,
                ), path=self.path)
                self.assertEqual(get_dossier(self.franchise_id, path=self.path).sources[0].source_theme, theme)

    def test_version_2_refusee_sans_modifier_la_base(self):
        sources.create_source(self.franchise_id, self.input, path=self.path)
        with open_database(self.path) as connection:
            connection.execute("ALTER TABLE sources DROP COLUMN source_theme")
            connection.execute("PRAGMA user_version = 2")
            before = tuple(connection.iterdump())
        with self.assertRaisesRegex(DatabaseSchemaError, "Version du schéma 2"):
            get_dossier(self.franchise_id, path=self.path)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(tuple(connection.iterdump()), before)

    def test_ajout_et_modification_preservent_le_contexte_et_la_date_ajout(self):
        self.set_old_dates()
        created = sources.create_source(self.franchise_id, self.input, path=self.path)
        self.assertEqual(created.anime_entry_id, self.anime_entry_id)
        reread = get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(reread.sources, [created])
        self.assertGreater(reread.franchise.updated_at.year, 2000)
        original_created_at = created.created_at
        with open_database(self.path) as connection:
            connection.execute("UPDATE sources SET updated_at = '2000-01-01T00:00:00Z'")
        self.set_old_dates()
        edited = sources.update_source(self.franchise_id, created.id, SourceBase(
            url=created.url, title="Titre corrigé", platform="x", category="interview",
            published_on="2026-10-01", description="  Texte saisi\n",
        ), path=self.path)
        self.assertEqual(edited.anime_entry_id, self.anime_entry_id)
        self.assertEqual(edited.created_at, original_created_at)
        self.assertEqual(edited.description, "  Texte saisi\n")
        self.assertEqual(edited.category, "interview")  # La proposition reste modifiable.
        self.assertEqual(edited.published_on.isoformat(), "2026-10-01")
        self.assertGreater(edited.updated_at.year, 2000)
        self.assertGreater(get_dossier(self.franchise_id, path=self.path).franchise.updated_at.year, 2000)
        self.assertEqual(get_dossier(self.franchise_id, path=self.path).sources, [edited])

    def test_contexte_general_et_tri_par_ajout_pas_par_publication(self):
        first = sources.create_source(self.franchise_id, self.input, path=self.path)
        second = sources.create_source(self.franchise_id, SourceCreateRequest(
            url="https://example.com/old", title="Publication ancienne ajoutée ensuite",
            published_on="2000-01-01",
        ), path=self.path)
        with open_database(self.path) as connection:
            connection.execute("UPDATE sources SET created_at = '2026-11-01T00:00:00Z'")
        reread = get_dossier(self.franchise_id, path=self.path)
        self.assertEqual([source.id for source in reread.sources], [second.id, first.id])
        self.assertIsNone(reread.sources[0].anime_entry_id)

    def test_mauvaise_oeuvre_et_autre_dossier_n_ecrivent_rien(self):
        self.set_old_dates()
        with self.assertRaises(sources.SourceContextError):
            sources.create_source(self.franchise_id, SourceCreateRequest(
                **{**self.input.model_dump(), "anime_entry_id": self.anime_entry_id + 1},
            ), path=self.path)
        with self.assertRaises(sources.SourceNotFoundError):
            sources.create_source(99, self.input, path=self.path)
        reread = get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(reread.sources, [])
        self.assertEqual(reread.franchise.updated_at.isoformat(), "2000-01-01T00:00:00+00:00")
        source = sources.create_source(self.franchise_id, self.input, path=self.path)
        other = create_dossier(DossierCreate.model_validate({
            "name": "Autre dossier", "anime_entries": [{"anilist_id": 1002, "title": "Autre œuvre"}],
        }), path=self.path)
        with self.assertRaises(sources.SourceNotFoundError):
            sources.delete_source(other.franchise.id, source.id, path=self.path)
        with self.assertRaises(sources.SourceNotFoundError):
            sources.update_source(other.franchise.id, source.id, SourceBase(
                url=source.url, title="Modification interdite",
            ), path=self.path)
        self.assertEqual(get_dossier(self.franchise_id, path=self.path).sources, [source])

    def test_suppression_refusee_si_des_notes_utilisent_le_lien(self):
        source = sources.create_source(self.franchise_id, self.input, path=self.path)
        with open_database(self.path) as connection:
            connection.execute("""
                INSERT INTO notes(franchise_id, source_id, category, content)
                VALUES (?, ?, 'misc', '{"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Texte personnel à conserver"}]}]}')
            """, (self.franchise_id, source.id))
        self.set_old_dates()
        with self.assertRaises(sources.SourceInUseError):
            sources.delete_source(self.franchise_id, source.id, path=self.path)
        reread = get_dossier(self.franchise_id, path=self.path)
        self.assertEqual(reread.sources, [source])
        self.assertEqual(reread.notes[0].content.plain_text, "Texte personnel à conserver")
        self.assertEqual(reread.franchise.updated_at.year, 2000)
        unused = sources.create_source(self.franchise_id, self.input, path=self.path)
        self.set_old_dates()
        sources.delete_source(self.franchise_id, unused.id, path=self.path)
        self.assertEqual(get_dossier(self.franchise_id, path=self.path).sources, [source])
        self.assertGreater(get_dossier(self.franchise_id, path=self.path).franchise.updated_at.year, 2000)


class SourceApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "api.sqlite3"
        self.dossier = create_dossier(DossierCreate.model_validate({
            "name": "Dossier HTTP fictif",
            "anime_entries": [{"anilist_id": 1001, "title": "Œuvre HTTP fictive"}],
        }), path=self.path)
        for operation in ("create_source", "update_source", "delete_source", "set_source_read_status"):
            original = getattr(sources, operation)
            self.enterContext(patch.object(sources, operation, partial(original, path=self.path)))
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ))
        self.base = f"/dossiers/{self.dossier.franchise.id}/sources"
        self.input = {"url": "https://x.com/example/status/123", "title": "Fil HTTP fictif"}

    async def test_etat_de_lecture_persistant_et_independant_des_metadonnees(self):
        created = (await self.api.post(self.base, json=self.input)).json()
        self.assertFalse(created["is_read"])
        url = f"{self.base}/{created['id']}"
        response = await self.api.put(f"{url}/read-status", json={"is_read": True})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(get_dossier(self.dossier.franchise.id, path=self.path).sources[0].is_read)
        edited = await self.api.put(url, json={**self.input, "title": "Titre modifié"})
        self.assertTrue(edited.json()["is_read"])
        self.assertEqual((await self.api.put(f"{url}/read-status", json={"is_read": "false"})).status_code, 422)
        unread = await self.api.put(f"{url}/read-status", json={"is_read": False})
        self.assertFalse(unread.json()["is_read"])
        self.assertEqual(unread.json()["title"], "Titre modifié")

    async def test_parcours_ajout_modification_suppression(self):
        created = await self.api.post(self.base, json={
            **self.input,
            "source_theme": "Industrie",
            "anime_entry_id": self.dossier.anime_entries[0].anime_entry.id,
        })
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["source_theme"], "Industrie")
        source_id = created.json()["id"]
        edited = await self.api.put(f"{self.base}/{source_id}", json={
            **self.input, "title": "Titre corrigé", "platform": "x", "category": "interview", "source_theme": "Narration",
        })
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["source_theme"], "Narration")
        self.assertEqual(edited.json()["anime_entry_id"], created.json()["anime_entry_id"])
        self.assertEqual(edited.json()["created_at"], created.json()["created_at"])
        deleted = await self.api.delete(f"{self.base}/{source_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual((await self.api.delete(f"{self.base}/{source_id}")).status_code, 404)

    async def test_date_transmise_enregistree_et_relue(self):
        for path, expected in (("2026/11/12/article/", "2026-11-12"), ("2026/11/article/", None)):
            with self.subTest(path=path):
                url = f"https://blog.sakugabooru.com/{path}"
                created = await self.api.post(self.base, json={
                    "url": url, "title": "Article proposé par le frontend", "platform": "sakugablog",
                    "category": "article", "published_on": expected,
                })
                self.assertEqual(created.status_code, 201)
                self.assertEqual(created.json()["published_on"], expected)
                dossier = get_dossier(self.dossier.franchise.id, path=self.path)
                saved = next(source for source in dossier.sources if source.id == created.json()["id"])
                self.assertEqual(saved.published_on.isoformat() if saved.published_on else None, expected)

    async def test_validation_404_et_conflit_protegent_les_notes(self):
        for payload in ({**self.input, "anime_entry_id": 999}, {**self.input, "published_on": "2026-02-30"},
                        {**self.input, "url": "file:///secret"}, {**self.input, "title": "  "}):
            response = await self.api.post(self.base, json=payload)
            self.assertEqual(response.status_code, 422)
            self.assertIsInstance(response.json()["detail"], list)
        self.assertEqual((await self.api.post("/dossiers/999/sources", json=self.input)).status_code, 404)
        self.assertEqual((await self.api.post("/dossiers/0/sources", json=self.input)).status_code, 422)
        self.assertEqual((await self.api.put(f"{self.base}/999", json=self.input)).status_code, 404)
        self.assertEqual((await self.api.post("/sources/classify", json={"url": "pas un lien"})).status_code, 404)
        created = await self.api.post(self.base, json=self.input)
        source_id = created.json()["id"]
        with open_database(self.path) as connection:
            connection.execute("""
                INSERT INTO notes(franchise_id, source_id, category, content)
                VALUES (?, ?, 'misc', '{"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "À préserver"}]}]}')
            """, (self.dossier.franchise.id, source_id))
        self.assertEqual((await self.api.delete(f"{self.base}/{source_id}")).status_code, 409)
        self.assertEqual(len(get_dossier(self.dossier.franchise.id, path=self.path).notes), 1)
        # Le PUT n'accepte pas un déplacement de contexte.
        response = await self.api.put(f"{self.base}/{source_id}", json={**self.input, "anime_entry_id": 999})
        self.assertEqual(response.status_code, 422)

    async def test_cors_autorise_les_nouvelles_methodes_aux_origines_locales(self):
        for method in ("POST", "PUT", "DELETE"):
            response = await self.api.options(self.base, headers={
                "Origin": "http://localhost:3000", "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "content-type",
            })
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], "http://localhost:3000")
        rejected = await self.api.options(self.base, headers={
            "Origin": "https://example.org", "Access-Control-Request-Method": "DELETE",
        })
        self.assertEqual(rejected.status_code, 400)
        self.assertNotIn("Access-Control-Allow-Origin", rejected.headers)
