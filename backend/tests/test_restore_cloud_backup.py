from importlib.resources import files
from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import pyzipper

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import restore_cloud_backup
from aninote.storage.database import SCHEMA_VERSION
from backup_data import create_backup
from cloud_backup import encrypt_archive
from restore_cloud_backup import RestoreError, restore_backup


PASSWORD = "mot-de-passe-de-test-long"


class RestoreCloudBackupTests(unittest.TestCase):
    def create_data(
        self,
        root: Path,
        *,
        name: str,
        cover_name: str | None = None,
        default_cover_image: str | None = None,
    ) -> Path:
        data = root / "data"
        data.mkdir(parents=True)
        database = sqlite3.connect(data / "aninote.sqlite3")
        schema = files("aninote.storage").joinpath("schema.sql").read_text(
            encoding="utf-8"
        )
        database.executescript(schema)
        if cover_name is not None:
            filename = cover_name * 32 + ".png"
            database.execute(
                """INSERT INTO franchises(id, name, cover_image, default_cover_image)
                   VALUES (1, ?, ?, ?)""",
                (name, f"/dossiers/1/cover/file/{filename}", default_cover_image),
            )
            covers = data / "dossier-covers"
            covers.mkdir()
            (covers / filename).write_bytes(b"test cover")
        else:
            database.execute(
                "INSERT INTO franchises(name, default_cover_image) VALUES (?, ?)",
                (name, default_cover_image),
            )
        database.commit()
        database.close()

        cache = sqlite3.connect(data / "anilist-cache.sqlite3")
        cache.execute(
            "CREATE TABLE cached_responses (cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )
        cache.execute(
            "INSERT INTO cached_responses(cache_key, payload) VALUES (?, ?)",
            (name, '{"cached":true}'),
        )
        cache.commit()
        cache.close()
        (data / "dossier-covers").mkdir(exist_ok=True)
        return data

    def create_encrypted_archive(self, source: Path, root: Path) -> Path:
        plain = create_backup(source, root / "plain", check_backend=False)
        return encrypt_archive(plain, PASSWORD)

    def read_franchise_name(self, data: Path) -> str:
        with closing(sqlite3.connect(data / "aninote.sqlite3")) as connection:
            return connection.execute("SELECT name FROM franchises").fetchone()[0]

    def test_restore_replaces_databases_and_covers_and_saves_current_state(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            default_cover = (
                "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/"
                "b130003-test.jpg"
            )
            source = self.create_data(
                root / "source",
                name="Sauvegarde",
                cover_name="a",
                default_cover_image=default_cover,
            )
            target = self.create_data(root / "target", name="A remplacer", cover_name="b")
            archive = self.create_encrypted_archive(source, root)

            with patch.object(restore_cloud_backup, "_assert_backend_stopped"):
                result = restore_backup(
                    archive,
                    PASSWORD,
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "Sauvegarde")
            with closing(sqlite3.connect(target / "aninote.sqlite3")) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT default_cover_image FROM franchises"
                    ).fetchone()[0],
                    default_cover,
                )
            self.assertEqual(
                {path.name for path in (target / "dossier-covers").iterdir()},
                {"a" * 32 + ".png"},
            )
            with closing(sqlite3.connect(target / "anilist-cache.sqlite3")) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT cache_key FROM cached_responses"
                    ).fetchone()[0],
                    "Sauvegarde",
                )
            self.assertEqual(result.cover_count, 1)
            self.assertIsNotNone(result.safety_archive)
            self.assertTrue(result.safety_archive.is_file())
            with zipfile.ZipFile(result.safety_archive) as backup:
                self.assertIn("data/aninote.sqlite3", backup.namelist())
            self.assertFalse(list(target.parent.glob(".aninote-restore-*")))

    def test_restore_to_clean_checkout_creates_all_data_without_safety_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self.create_data(root / "source", name="Sauvegarde")
            archive = self.create_encrypted_archive(source, root)
            target = root / "checkout" / "data"

            with patch.object(restore_cloud_backup, "_assert_backend_stopped"):
                result = restore_backup(
                    archive,
                    PASSWORD,
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "Sauvegarde")
            self.assertTrue((target / "anilist-cache.sqlite3").is_file())
            self.assertTrue((target / "dossier-covers").is_dir())
            self.assertIsNone(result.safety_archive)

    def test_partial_local_installation_is_backed_up_before_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self.create_data(root / "source", name="Sauvegarde")
            target = root / "target" / "data"
            target.mkdir(parents=True)
            database = sqlite3.connect(target / "aninote.sqlite3")
            schema = files("aninote.storage").joinpath("schema.sql").read_text(
                encoding="utf-8"
            )
            database.executescript(schema)
            database.execute("INSERT INTO franchises(name) VALUES ('Installation locale')")
            database.commit()
            database.close()
            setting = target / "google-drive-sync-directory.txt"
            setting.write_text("configuration locale", encoding="utf-8")
            archive = self.create_encrypted_archive(source, root)

            with patch.object(restore_cloud_backup, "_assert_backend_stopped"):
                result = restore_backup(
                    archive,
                    PASSWORD,
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "Sauvegarde")
            self.assertEqual(setting.read_text(encoding="utf-8"), "configuration locale")
            self.assertIsNotNone(result.safety_archive)
            with pyzipper.AESZipFile(result.safety_archive, "r") as backup:
                backup.setpassword(PASSWORD.encode("utf-8"))
                with tempfile.TemporaryDirectory() as restored_directory:
                    (Path(restored_directory) / "aninote.sqlite3").write_bytes(
                        backup.read("data/aninote.sqlite3")
                    )
                    self.assertEqual(
                        self.read_franchise_name(Path(restored_directory)),
                        "Installation locale",
                    )

    def test_wrong_password_does_not_change_existing_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self.create_data(root / "source", name="Sauvegarde")
            target = self.create_data(
                root / "target", name="A conserver", cover_name="b"
            )
            archive = self.create_encrypted_archive(source, root)

            with (
                patch.object(restore_cloud_backup, "_assert_backend_stopped"),
                self.assertRaises(RestoreError),
            ):
                restore_backup(
                    archive,
                    "mot-de-passe-incorrect",
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "A conserver")
            self.assertFalse((target / "backups").exists())

    def test_manifest_path_traversal_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = self.create_data(root / "target", name="A conserver")
            plain = root / "malicious.zip"
            metadata = {
                "../outside.txt": {
                    "size": len(b"outside"),
                    "sha256": hashlib.sha256(b"outside").hexdigest(),
                }
            }
            with zipfile.ZipFile(plain, "w") as archive:
                archive.writestr(
                    "manifest.json",
                    json.dumps(
                        {
                            "schema_version": SCHEMA_VERSION,
                            "files": metadata,
                            "databases": {},
                        }
                    ),
                )
                archive.writestr("../outside.txt", b"outside")
            encrypted = encrypt_archive(plain, PASSWORD)

            with (
                patch.object(restore_cloud_backup, "_assert_backend_stopped"),
                self.assertRaisesRegex(RestoreError, "chemin"),
            ):
                restore_backup(
                    encrypted,
                    PASSWORD,
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "A conserver")
            self.assertFalse((root / "outside.txt").exists())

    def test_backend_must_be_stopped_before_any_restore_step(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self.create_data(root / "source", name="Sauvegarde")
            target = self.create_data(root / "target", name="A conserver")
            archive = self.create_encrypted_archive(source, root)

            with (
                patch.object(
                    restore_cloud_backup,
                    "_assert_backend_stopped",
                    side_effect=restore_cloud_backup.BackupError("API active"),
                ),
                self.assertRaisesRegex(RestoreError, "API active"),
            ):
                restore_backup(
                    archive,
                    PASSWORD,
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "A conserver")
            self.assertFalse((target / "backups").exists())

    def test_failed_file_swap_rolls_back_previous_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self.create_data(root / "source", name="Sauvegarde")
            target = self.create_data(
                root / "target", name="A conserver", cover_name="b"
            )
            archive = self.create_encrypted_archive(source, root)
            real_replace = os.replace
            failed = False

            def fail_cache_install(source_path, target_path):
                nonlocal failed
                if (
                    not failed
                    and Path(target_path) == target / "anilist-cache.sqlite3"
                    and Path(source_path).name == "anilist-cache.sqlite3"
                ):
                    failed = True
                    raise OSError("simulated replacement failure")
                return real_replace(source_path, target_path)

            with (
                patch.object(restore_cloud_backup, "_assert_backend_stopped"),
                patch.object(
                    restore_cloud_backup.os,
                    "replace",
                    side_effect=fail_cache_install,
                ),
                self.assertRaisesRegex(RestoreError, "copie des données a échoué"),
            ):
                restore_backup(
                    archive,
                    PASSWORD,
                    data_directory=target,
                )

            self.assertEqual(self.read_franchise_name(target), "A conserver")
            self.assertEqual(
                {path.name for path in (target / "dossier-covers").iterdir()},
                {"b" * 32 + ".png"},
                str(list((target / "dossier-covers").iterdir())),
            )
            self.assertFalse(list(target.parent.glob(".aninote-restore-*")))

    def test_install_removes_stale_sqlite_sidecars_and_preserves_local_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "data"
            target.mkdir()
            staging = root / "staging"
            staged_data = staging / "data"
            staged_data.mkdir(parents=True)

            for name in ("aninote.sqlite3", "anilist-cache.sqlite3"):
                (target / name).write_bytes(b"old-" + name.encode("ascii"))
                (staged_data / name).write_bytes(b"new-" + name.encode("ascii"))
                for suffix in ("wal", "shm", "journal"):
                    (target / f"{name}-{suffix}").write_bytes(b"stale")

            old_covers = target / "dossier-covers"
            old_covers.mkdir()
            (old_covers / "old-cover.png").write_bytes(b"old")
            (staged_data / "dossier-covers").mkdir()
            (staged_data / "dossier-covers" / ("c" * 32 + ".png")).write_bytes(b"new")
            setting = target / "google-drive-sync-directory.txt"
            setting.write_text("keep this setting", encoding="utf-8")

            restore_cloud_backup._install_staged_data(staging, target)

            for name in ("aninote.sqlite3", "anilist-cache.sqlite3"):
                self.assertEqual((target / name).read_bytes(), b"new-" + name.encode("ascii"))
                for suffix in ("wal", "shm", "journal"):
                    self.assertFalse((target / f"{name}-{suffix}").exists())
            self.assertEqual(
                {path.name for path in (target / "dossier-covers").iterdir()},
                {"c" * 32 + ".png"},
            )
            self.assertEqual(setting.read_text(encoding="utf-8"), "keep this setting")


if __name__ == "__main__":
    unittest.main()
