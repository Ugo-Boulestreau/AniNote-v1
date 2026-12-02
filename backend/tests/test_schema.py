"""Contraintes réelles de SQLite, sans fichier de données personnelles."""

from importlib.resources import files
from note_fixtures import plain_note
import json
import sqlite3
import unittest

from aninote.models.staff.staff import Credit


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA foreign_keys = ON")
        schema = files("aninote.storage").joinpath("schema.sql").read_text(encoding="utf-8")
        self.db.executescript(schema)
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.db.executescript("""
            INSERT INTO franchises(id, name) VALUES (1, 'Essai A'), (2, 'Essai B');
            INSERT INTO anime_entries(id, anilist_id, title) VALUES
                (1, 1001, 'Œuvre fictive A'), (2, 1002, 'Œuvre fictive B');
            INSERT INTO franchise_anime_entries(franchise_id, anime_entry_id, position)
                VALUES (1, 1, 0), (1, 2, 1), (2, 1, 0);
            INSERT INTO staff(id, name) VALUES (1, 'Personne fictive');
            INSERT INTO sources(id, franchise_id, anime_entry_id, url, title) VALUES
                (1, 1, 1, 'https://example.com/entretien', 'Lien fictif non ouvert'),
                (2, 2, 1, 'https://example.com/autre', 'Autre lien fictif non ouvert');
        """)

    def test_metadonnees_source_et_associations_documentaires(self):
        self.db.execute("""
            UPDATE sources SET platform = 'x', category = 'social_post', published_on = '2026-11-10'
            WHERE id = 1
        """)
        for date in ("2026-02-30", "2026-13-01", "hier"):
            with self.subTest(date=date), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("UPDATE sources SET published_on = ? WHERE id = 1", (date,))
        self.db.execute("""
            INSERT INTO notes(id, franchise_id, anime_entry_id, source_id, category, content)
            VALUES (1, 1, 1, 1, 'animation', '{"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Note documentaire unique"}]}]}')
        """)
        self.db.execute("INSERT INTO note_staff_links VALUES (1, 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO note_staff_links VALUES (1, 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO note_staff_links VALUES (99, 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM notes WHERE id = 1")
        self.db.execute("DELETE FROM note_staff_links WHERE note_id = 1")
        self.assertEqual(json.loads(self.db.execute("SELECT content FROM notes WHERE id = 1").fetchone()[0]),
                         plain_note("Note documentaire unique"))

    def test_rattachements_et_episodes_json_sont_controles(self):
        self.db.execute("INSERT INTO franchise_staff VALUES (1, 1, 1)")
        for values in ((1, 1, 1), (2, 2, 1), (1, 1, 99)):
            with self.subTest(values=values), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("INSERT INTO franchise_staff VALUES (?, ?, ?)", values)
        self.db.execute("INSERT INTO credits(id, anime_entry_id, staff_id, scope) VALUES (1, 1, 1, 'episodes')")
        self.db.execute("UPDATE credits SET episode_numbers = '[0, 1, 2, 3]' WHERE id = 1")
        self.assertEqual(json.loads(self.db.execute("SELECT episode_numbers FROM credits WHERE id = 1").fetchone()[0]), [0, 1, 2, 3])
        for value in (None, "invalide", "[1,", "{}", '"1, 2"', "1", "null"):
            with self.subTest(value=value), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("UPDATE credits SET episode_numbers = ? WHERE id = 1", (value,))
        for scope, label in (("sequence", None), ("sequence", " "), ("anime", "Opening"), ("unknown", None)):
            with self.subTest(scope=scope, label=label), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("INSERT INTO credits(anime_entry_id, staff_id, scope, sequence_label) VALUES (1, 1, ?, ?)",
                                (scope, label))

    def test_appartenance_sans_doublon_et_notes_limitees_au_dossier(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO franchise_anime_entries(franchise_id, anime_entry_id, position) VALUES (1, 1, 2)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("""
                INSERT INTO notes(franchise_id, anime_entry_id, category, content)
                VALUES (2, 2, 'misc', '{"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Cette œuvre existe, mais dans un autre dossier."}]}]}')
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("""
                INSERT INTO sources(franchise_id, anime_entry_id, url, title)
                VALUES (2, 2, 'https://example.com', 'Mauvais rattachement')
            """)

    def test_note_staff_unique_par_dossier_oeuvre_et_personne(self):
        requete = """
            INSERT INTO notes(franchise_id, anime_entry_id, staff_id, category, content)
            VALUES (?, ?, 1, 'staff', '{"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Note personnelle fictive"}]}]}')
        """
        self.db.execute(requete, (1, 1))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(requete, (1, 1))
        self.db.execute(requete, (1, 2))  # Même personne, autre œuvre.
        self.db.execute(requete, (2, 1))  # Même personne et œuvre, autre dossier.
        for texte in ("Première note diverse", "Deuxième note diverse"):
            self.db.execute("""
                INSERT INTO notes(franchise_id, anime_entry_id, category, content)
                VALUES (1, 1, 'misc', ?)
            """, (json.dumps(plain_note(texte)),))
        self.assertEqual(self.db.execute("SELECT count(*) FROM notes").fetchone()[0], 5)

    def test_note_interview_utilise_une_source_du_meme_dossier(self):
        requete = """
            INSERT INTO notes(franchise_id, anime_entry_id, source_id, category, content)
            VALUES (1, 1, ?, 'interview', '{"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Notes saisies après lecture humaine"}]}]}')
        """
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(requete, (2,))
        self.db.execute(requete, (1,))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_la_modification_du_role_conserve_la_reference_du_credit(self):
        self.db.execute("""
            INSERT INTO credits(
                id, anime_entry_id, staff_id, provider, external_reference, role
            ) VALUES (1, 1, 1, 'catalogue_fictif', 'credit-1', 'Director')
        """)
        self.db.execute("UPDATE credits SET role = ? WHERE id = 1", ("Réalisation",))
        row = dict(self.db.execute("SELECT * FROM credits WHERE id = 1").fetchone())
        row["episode_numbers"] = json.loads(row["episode_numbers"])
        credit = Credit.model_validate(row)
        self.assertEqual(credit.role, "Réalisation")
        self.assertEqual(credit.provider, "catalogue_fictif")
        self.assertEqual(credit.external_reference, "credit-1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("""
                INSERT INTO credits(anime_entry_id, staff_id, provider, external_reference, role)
                VALUES (1, 1, 'catalogue_fictif', 'credit-1', 'Director')
            """)

    def test_reference_externe_categories_et_contexte_staff_sont_controles(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("""
                INSERT INTO credits(anime_entry_id, staff_id, external_reference, role)
                VALUES (1, 1, 'credit-1', 'Director')
            """)
        self.db.execute("""
            INSERT INTO credits(anime_entry_id, staff_id, role)
            VALUES (1, 1, 'Réalisation')
        """)
        for categorie, texte in (("staff", "Sans œuvre ni personne"), ("histoire", "Texte"), ("misc", " \n\t ")):
            with self.subTest(categorie=categorie, texte=texte):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.db.execute("""
                        INSERT INTO notes(franchise_id, category, content) VALUES (1, ?, ?)
                    """, (categorie, texte))


if __name__ == "__main__":
    unittest.main()
