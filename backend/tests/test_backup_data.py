from importlib.resources import files
from pathlib import Path
import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backup_data import BackupError, create_backup
from aninote.storage.database import SCHEMA_VERSION


class BackupDataTests(unittest.TestCase):
    def create_data(self, root: Path, *, cover_reference: bool = False) -> Path:
        data = root / "data"
        data.mkdir()
        database = sqlite3.connect(data / "aninote.sqlite3")
        schema = files("aninote.storage").joinpath("schema.sql").read_text(encoding="utf-8")
        database.executescript(schema)
        if cover_reference:
            filename = "a" * 32 + ".png"
            database.execute(
                "INSERT INTO franchises(id, name, cover_image) VALUES (1, 'Essai', ?)",
                (f"/dossiers/1/cover/file/{filename}",),
            )
            covers = data / "dossier-covers"
            covers.mkdir()
            (covers / filename).write_bytes(b"image fictive")
        database.commit()
        database.close()

        cache = sqlite3.connect(data / "anilist-cache.sqlite3")
        cache.execute("CREATE TABLE cached_responses (cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        cache.commit()
        cache.close()
        (data / "dossier-covers").mkdir(exist_ok=True)
        return data

    def test_archive_includes_both_databases_and_restores_cover(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = self.create_data(root, cover_reference=True)
            archive = create_backup(data, root / "backups", check_backend=False)

            self.assertTrue(archive.is_file())
            with zipfile.ZipFile(archive) as bundle:
                self.assertIsNone(bundle.testzip())
                names = set(bundle.namelist())
                manifest = json.loads(bundle.read("manifest.json"))
                self.assertEqual(manifest["schema_version"], SCHEMA_VERSION)
                self.assertIn("data/aninote.sqlite3", names)
                self.assertIn("data/anilist-cache.sqlite3", names)
                self.assertIn("data/dossier-covers/" + ("a" * 32) + ".png", names)

    def test_invalid_database_schema_prevents_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = self.create_data(root)
            database = sqlite3.connect(data / "aninote.sqlite3")
            try:
                database.execute("PRAGMA user_version = 1")
            finally:
                database.close()
            backups = root / "backups"

            with self.assertRaisesRegex(BackupError, "Schéma inattendu"):
                create_backup(data, backups, check_backend=False)
            self.assertEqual(list(backups.glob("*.zip")) if backups.exists() else [], [])

    def test_missing_referenced_cover_prevents_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = self.create_data(root, cover_reference=True)
            (data / "dossier-covers" / ("a" * 32 + ".png")).unlink()
            backups = root / "backups"

            with self.assertRaisesRegex(BackupError, "couverture locale"):
                create_backup(data, backups, check_backend=False)
            self.assertEqual(list(backups.glob("*.zip")) if backups.exists() else [], [])


if __name__ == "__main__":
    unittest.main()
