"""Vérifie le stockage sur des fichiers SQLite temporaires."""

from note_fixtures import plain_note
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from aninote.models.dossier.dossier import DossierCreate
from aninote.models.anilist import AnimeDetail
from aninote.models.dossier.documentation import SourceCreateRequest
from aninote.models.note import NoteCreateRequest
from aninote.models.staff.staff import CreditBase, StaffAttachRequest
from aninote.storage import notes, sources, staff
from aninote.storage.database import SCHEMA_VERSION, DatabaseSchemaError, open_database
from aninote.storage.dossiers import create_dossier, get_dossier, list_dossiers, save_anime_details


NOTE_TEXT = "  L'entretien évoque l'animation.\n    À relire.\n"


def example_draft() -> DossierCreate:
    return DossierCreate.model_validate({
        "name": "L'atelier fictif", "root_anilist_id": 1001,
        "anime_entries": [
            {"anilist_id": 1002, "title": "Saison 2"},
            {"anilist_id": 1001, "title": "Saison 1"},
        ],
    })


def populate_dossier(path: Path):
    dossier = create_dossier(example_draft(), path=path)
    fid = dossier.franchise.id
    aid = dossier.anime_entries[1].anime_entry.id
    dossier = staff.attach_staff(fid, aid, StaffAttachRequest(name="Personne fictive"), path=path)
    sid = dossier.staff[0].id
    staff.write_credit(fid, aid, sid, CreditBase(role="Animation", provider="catalogue_fictif", external_reference="credit-42"), path=path)
    source = sources.create_source(fid, SourceCreateRequest(
        anime_entry_id=aid, title="Entretien fictif", url="https://example.com/entretien",
        description="Lien saisi à la main.", source_theme="Industrie", platform="other",
        category="interview", published_on="2026-11-10",
    ), path=path)
    notes.create_note(fid, NoteCreateRequest(category="interview", staff_id=sid, source_id=source.id, content=plain_note(NOTE_TEXT)), path=path)
    return get_dossier(fid, path=path)


class DossierStorageTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "data" / "test.sqlite3"

    def test_liste_vide_dans_une_base_neuve(self):
        self.assertEqual(list_dossiers(path=self.path), [])

    def test_gallery_broadcasts_include_every_entry_and_preserve_shared_metadata(self):
        first = create_dossier(example_draft(), path=self.path)
        for included, status, season, year in zip(first.anime_entries,
                ("FINISHED", "RELEASING"), ("WINTER", "FALL"), (2025, 2026)):
            entry = included.anime_entry
            detail = AnimeDetail(anilist_id=entry.anilist_id, title=None, format="TV", year=year,
                                 season=season, status=status, episodes=None,
                                 cover_image=("https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/root.jpg"
                                              if entry.anilist_id == first.franchise.root_anilist_id else None))
            save_anime_details(first.franchise.id, entry.id, detail, path=self.path)
        self.assertEqual(
            str(get_dossier(first.franchise.id, path=self.path).franchise.default_cover_image),
            "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/root.jpg",
        )
        second = create_dossier(DossierCreate.model_validate({
            "name": "Autre dossier", "anime_entries": [{"anilist_id": 1001, "title": "Saison 1"}],
        }), path=self.path)
        summaries = {item.franchise.id: item for item in list_dossiers(path=self.path)}
        self.assertEqual({(a.status, a.season, a.year) for a in summaries[first.franchise.id].broadcasts},
                         {("FINISHED", "WINTER", 2025), ("RELEASING", "FALL", 2026)})
        self.assertEqual(summaries[first.franchise.id].anime_entry_count, 2)
        self.assertEqual([a.model_dump() for a in summaries[second.franchise.id].broadcasts],
                         [{"status": "RELEASING", "season": "FALL", "year": 2026}])

    def test_gallery_keeps_missing_details_as_unknown_without_fetching(self):
        created = create_dossier(example_draft(), path=self.path)
        summary = list_dossiers(path=self.path)[0]
        self.assertEqual(summary.franchise, created.franchise)
        self.assertEqual(len(summary.broadcasts), 2)
        self.assertTrue(all(a.status is None and a.season is None and a.year is None for a in summary.broadcasts))

    def test_default_cover_is_saved_in_dossier_and_gallery_without_catalogue_reads(self):
        url = "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/root.jpg"
        created = create_dossier(DossierCreate(
            name="Avec affiche", root_anilist_id=1001, default_cover_image=url,
            anime_entries=[{"anilist_id": 1002, "title": "Saison 2"}],
        ), path=self.path)
        self.assertEqual(str(created.franchise.default_cover_image), url)
        self.assertEqual(list_dossiers(path=self.path)[0].franchise.default_cover_image, created.franchise.default_cover_image)

    def test_resumes_comptent_les_oeuvres_par_dossier_et_preservent_la_franchise(self):
        first = populate_dossier(self.path)
        second = create_dossier(DossierCreate.model_validate({
            "name": "Été — une œuvre seule",
            "anime_entries": [{"anilist_id": 1001, "title": "Saison 1"}],
        }), path=self.path)

        summaries = {summary.franchise.id: summary for summary in list_dossiers(path=self.path)}

        self.assertEqual(len(summaries), 2)
        self.assertEqual(summaries[first.franchise.id].franchise, first.franchise)
        self.assertEqual(summaries[second.franchise.id].franchise, second.franchise)
        self.assertEqual(summaries[first.franchise.id].anime_entry_count, 2)
        self.assertEqual(summaries[second.franchise.id].anime_entry_count, 1)
        self.assertCountEqual(summaries[first.franchise.id].anime_anilist_ids, [1001, 1002])
        self.assertEqual(summaries[second.franchise.id].anime_anilist_ids, [1001])

    def test_resumes_tries_par_modification_puis_identifiant_decroissants(self):
        created = [
            create_dossier(DossierCreate.model_validate({
                "name": name,
                "anime_entries": [{"anilist_id": 1001, "title": "Œuvre fictive"}],
            }), path=self.path)
            for name in ("Premier", "Deuxième", "Troisième")
        ]
        first, second, third = created
        with open_database(self.path) as connection:
            connection.executemany("UPDATE franchises SET updated_at = ? WHERE id = ?", [
                ("2026-11-10T12:00:00Z", first.franchise.id),
                ("2026-11-09T12:00:00Z", second.franchise.id),
                ("2026-11-09T12:00:00Z", third.franchise.id),
            ])

        self.assertEqual(
            [summary.franchise.id for summary in list_dossiers(path=self.path)],
            [first.franchise.id, third.franchise.id, second.franchise.id],
        )

    def test_dossier_complet_retrouve_apres_fermeture_du_fichier(self):
        created = populate_dossier(self.path)
        reopened = get_dossier(created.franchise.id, path=self.path)

        self.assertEqual(reopened, created)
        self.assertEqual(created.franchise.name, "L'atelier fictif")
        self.assertEqual(
            [(item.position, item.anime_entry.anilist_id) for item in created.anime_entries],
            [(0, 1002), (1, 1001)],
        )
        self.assertEqual(created.credits[0].staff_id, created.staff[0].id)
        self.assertEqual(created.credits[0].role, "Animation")
        self.assertEqual(str(created.sources[0].url), "https://example.com/entretien")
        self.assertEqual(created.sources[0].description, "Lien saisi à la main.")
        self.assertEqual(created.sources[0].source_theme, "Industrie")
        self.assertEqual(created.sources[0].category, "interview")
        self.assertEqual(created.sources[0].published_on.isoformat(), "2026-11-10")
        self.assertEqual(created.notes[0].source_id, created.sources[0].id)
        self.assertEqual(created.notes[0].content.plain_text, NOTE_TEXT)
        self.assertIsNone(get_dossier(created.franchise.id + 1, path=self.path))

    def test_relecture_staff_present_uniquement_par_association_documentaire(self):
        created = populate_dossier(self.path)
        with open_database(self.path) as connection:
            staff_id = connection.execute(
                "INSERT INTO staff(name) VALUES ('Sans crédit ni note personnelle') RETURNING id"
            ).fetchone()[0]
            connection.execute("INSERT INTO note_staff_links VALUES (?, ?)",
                               (created.notes[0].id, staff_id))
        reopened = get_dossier(created.franchise.id, path=self.path)
        self.assertIn(staff_id, [member.id for member in reopened.staff])
        self.assertEqual(reopened.note_staff_links[0].staff_id, staff_id)
        self.assertEqual(len(reopened.notes), 1)

    def test_erreur_a_la_relecture_annule_toutes_les_insertions(self):
        with patch("aninote.storage.dossiers._read_dossier", side_effect=RuntimeError("Échec simulé")):
            with self.assertRaisesRegex(RuntimeError, "Échec simulé"):
                create_dossier(example_draft(), path=self.path)
        with open_database(self.path) as connection:
            for table in ("franchises", "anime_entries", "franchise_anime_entries"):
                self.assertEqual(connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0], 0)

    def test_erreur_de_validation_a_la_relecture_annule_la_creation(self):
        # Une ancienne ligne peut passer trim() de SQLite et échouer au contrôle de Label.
        with open_database(self.path) as connection:
            connection.execute(
                "INSERT INTO anime_entries (anilist_id, title) VALUES (?, ?)", (1001, "\t")
            )

        with self.assertRaisesRegex(ValidationError, "title"):
            populate_dossier(self.path)

        with open_database(self.path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM franchises").fetchone()[0], 0)
            entries = connection.execute("SELECT anilist_id, title FROM anime_entries").fetchall()
            self.assertEqual([tuple(row) for row in entries], [(1001, "\t")])

    def test_creation_reutilise_catalogue_sans_importer_le_contenu_existant(self):
        first = populate_dossier(self.path)
        draft = example_draft()
        draft.name = "Autre dossier"
        draft.anime_entries.reverse()
        second = create_dossier(draft, path=self.path)
        self.assertEqual(second.anime_entries[0].anime_entry.id, first.anime_entries[1].anime_entry.id)
        for field in ("staff", "staff_memberships", "credits", "notes", "sources", "note_staff_links"):
            self.assertEqual(getattr(second, field), [], field)
        self.assertEqual(get_dossier(first.franchise.id, path=self.path), first)
        second = staff.attach_staff(second.franchise.id, second.anime_entries[0].anime_entry.id,
                                    StaffAttachRequest(staff_id=first.staff[0].id), path=self.path)
        self.assertEqual(second.credits, first.credits)
        self.assertEqual(second.notes, [])

    def test_brouillon_modifie_revalide_avant_ecriture(self):
        draft = example_draft()
        draft.anime_entries.append(draft.anime_entries[0])
        with self.assertRaises(ValidationError):
            create_dossier(draft, path=self.path)
        self.assertFalse(self.path.exists())

    def test_reouverture_initialise_une_fois_et_controle_la_version(self):
        for _ in range(2):
            with open_database(self.path) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        with open_database(self.path) as connection:
            connection.execute("PRAGMA user_version = 99")

        with self.assertRaisesRegex(DatabaseSchemaError, "Version du schéma 99"):
            get_dossier(1, path=self.path)

    def test_rejette_une_base_non_vide_sans_version(self):
        self.path.parent.mkdir()
        connection = sqlite3.connect(self.path, autocommit=True)
        try:
            connection.execute("CREATE TABLE existing (text TEXT)")
            connection.execute("INSERT INTO existing VALUES ('à préserver')")
            with self.assertRaisesRegex(DatabaseSchemaError, "sans version"):
                get_dossier(1, path=self.path)
            self.assertEqual(connection.execute("SELECT text FROM existing").fetchone()[0], "à préserver")
            tables = connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'").fetchall()
            self.assertEqual(tables, [("existing",)])
        finally:
            connection.close()
