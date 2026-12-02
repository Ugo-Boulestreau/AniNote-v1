from pathlib import Path
import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cloud_backup
from cloud_backup import (
    CloudBackupError,
    copy_to_sync_directory,
    encrypt_archive,
    get_password,
    prune_backups,
)


class CloudBackupTests(unittest.TestCase):
    def test_encrypt_archive_requires_the_same_password(self):
        with tempfile.TemporaryDirectory() as temp:
            plain = Path(temp) / "aninote-backup-test.zip"
            with zipfile.ZipFile(plain, "w") as archive:
                archive.writestr("manifest.json", "{}")
                archive.writestr("data/aninote.sqlite3", b"sqlite")

            encrypted = encrypt_archive(plain, "mot-de-passe-long")
            try:
                import pyzipper

                with pyzipper.AESZipFile(encrypted, "r") as archive:
                    archive.setpassword(b"mot-de-passe-long")
                    self.assertEqual(archive.read("manifest.json"), b"{}")
                    self.assertEqual(archive.read("data/aninote.sqlite3"), b"sqlite")

                with pyzipper.AESZipFile(encrypted, "r") as archive:
                    archive.setpassword(b"mauvais-mot-de-passe")
                    with self.assertRaises(RuntimeError):
                        archive.testzip()
            finally:
                encrypted.unlink(missing_ok=True)

    def test_password_must_be_long_enough(self):
        previous = os.environ.get("ANINOTE_BACKUP_PASSWORD")
        try:
            os.environ["ANINOTE_BACKUP_PASSWORD"] = "court"
            with self.assertRaisesRegex(CloudBackupError, "12 caractères"):
                get_password()
        finally:
            if previous is None:
                os.environ.pop("ANINOTE_BACKUP_PASSWORD", None)
            else:
                os.environ["ANINOTE_BACKUP_PASSWORD"] = previous

    def test_copy_to_sync_folder_verifies_encrypted_content_and_removes_partial(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plain = root / "aninote-backup-test.zip"
            with zipfile.ZipFile(plain, "w") as archive:
                archive.writestr("manifest.json", "{}")
            encrypted = encrypt_archive(plain, "mot-de-passe-long")
            target = root / "drive" / "AniNote Backups"
            target.mkdir(parents=True)

            copied = copy_to_sync_directory(encrypted, target, "mot-de-passe-long")

            self.assertEqual(copied.read_bytes(), encrypted.read_bytes())
            self.assertEqual(list(target.iterdir()), [copied])

    def test_prune_keeps_newest_encrypted_archives_only(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            archives = []
            for index in range(1, 8):
                archive = directory / f"aninote-backup-{index}.encrypted.zip"
                archive.write_bytes(b"encrypted")
                os.utime(archive, (index, index))
                archives.append(archive)
            unrelated = directory / "aninote-backup-manual.zip"
            unrelated.write_bytes(b"plain")

            removed = prune_backups(directory, 5)

            self.assertEqual(
                [path.name for path in removed],
                [
                    "aninote-backup-2.encrypted.zip",
                    "aninote-backup-1.encrypted.zip",
                ],
            )
            self.assertTrue(unrelated.exists())
            self.assertEqual(
                len(list(directory.glob("aninote-backup-*.encrypted.zip"))),
                5,
            )

    def test_retention_must_be_positive(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(CloudBackupError, "supérieure"):
                prune_backups(Path(temp), 0)

    def test_encryption_failure_still_removes_plain_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            plain = Path(temp) / "plain.zip"
            plain.write_bytes(b"plaintext")
            with (
                patch.object(cloud_backup, "get_password", return_value="long-enough-password"),
                patch.object(cloud_backup, "create_backup", return_value=plain),
                patch.object(
                    cloud_backup,
                    "encrypt_archive",
                    side_effect=CloudBackupError("failed"),
                ),
            ):
                with self.assertRaisesRegex(CloudBackupError, "failed"):
                    cloud_backup.run_cloud_backup(Path(temp), 5)
            self.assertFalse(plain.exists())

    def test_backup_copies_only_verified_encrypted_archive_and_cleans_local_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plain = root / "aninote-backup-test.zip"
            with zipfile.ZipFile(plain, "w") as archive:
                archive.writestr("manifest.json", "{}")
            sync_directory = root / "drive"
            sync_directory.mkdir()

            with (
                patch.object(cloud_backup, "get_password", return_value="long-enough-password"),
                patch.object(cloud_backup, "create_backup", return_value=plain),
            ):
                destination = cloud_backup.run_cloud_backup(sync_directory, 5)

            self.assertTrue(destination.name.endswith(".encrypted.zip"))
            self.assertTrue(destination.is_file())
            self.assertFalse(plain.exists())
            self.assertEqual(list(sync_directory.iterdir()), [destination])


if __name__ == "__main__":
    unittest.main()
