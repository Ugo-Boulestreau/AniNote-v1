"""Crée une archive AniNote chiffrée dans un dossier Google Drive synchronisé."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import sys
import uuid

import pyzipper

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backup_data import BackupError, create_backup


ARCHIVE_PREFIX = "aninote-backup-"


class CloudBackupError(RuntimeError):
    """La sauvegarde synchronisée ne peut pas être créée ou vérifiée."""


def get_password() -> str:
    password = os.environ.get("ANINOTE_BACKUP_PASSWORD", "")
    if len(password) < 12:
        raise CloudBackupError(
            "ANINOTE_BACKUP_PASSWORD doit contenir au moins 12 caractères."
        )
    return password


def encrypt_archive(archive: Path, password: str) -> Path:
    encrypted = archive.with_suffix(".encrypted.zip")
    try:
        with pyzipper.ZipFile(archive, "r") as source:
            with pyzipper.AESZipFile(
                encrypted,
                "w",
                compression=pyzipper.ZIP_DEFLATED,
                encryption=pyzipper.WZ_AES,
            ) as target:
                target.setpassword(password.encode("utf-8"))
                for member in source.infolist():
                    target.writestr(member.filename, source.read(member))

        with pyzipper.AESZipFile(encrypted, "r") as test:
            test.setpassword(password.encode("utf-8"))
            if test.testzip() is not None:
                raise CloudBackupError("L’archive chiffrée est endommagée.")
    except (OSError, pyzipper.BadZipFile, RuntimeError) as error:
        encrypted.unlink(missing_ok=True)
        raise CloudBackupError("Impossible de chiffrer et vérifier l’archive.") from error
    return encrypted


def copy_to_sync_directory(
    archive: Path,
    sync_directory: Path,
    password: str,
) -> Path:
    sync_directory = sync_directory.expanduser().resolve()
    if not sync_directory.is_dir():
        raise CloudBackupError(
            f"Le dossier Google Drive synchronisé est inaccessible : {sync_directory}"
        )

    destination = sync_directory / archive.name
    temporary = sync_directory / f".{archive.name}.{uuid.uuid4().hex}.partial"
    try:
        shutil.copyfile(archive, temporary)
        if temporary.stat().st_size != archive.stat().st_size:
            raise CloudBackupError("La copie vers le dossier synchronisé est incomplète.")
        if _sha256(temporary) != _sha256(archive):
            raise CloudBackupError("La copie vers le dossier synchronisé est différente.")
        _verify_encrypted_archive(temporary, password)
        os.replace(temporary, destination)
    except OSError as error:
        raise CloudBackupError(
            f"Impossible d’écrire dans le dossier Google Drive synchronisé : {error}"
        ) from error
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_encrypted_archive(path: Path, password: str) -> None:
    try:
        with pyzipper.AESZipFile(path, "r") as archive:
            archive.setpassword(password.encode("utf-8"))
            if archive.testzip() is not None:
                raise CloudBackupError("La copie chiffrée est endommagée.")
    except (OSError, pyzipper.BadZipFile, RuntimeError) as error:
        raise CloudBackupError("Impossible de vérifier la copie chiffrée.") from error


def prune_backups(sync_directory: Path, retention: int) -> list[Path]:
    if retention < 1:
        raise CloudBackupError("La conservation doit être supérieure à zéro.")
    if not sync_directory.is_dir():
        raise CloudBackupError(
            f"Le dossier Google Drive synchronisé est inaccessible : {sync_directory}"
        )

    archives = sorted(
        (
            path
            for path in sync_directory.glob(f"{ARCHIVE_PREFIX}*.encrypted.zip")
            if path.is_file() and not path.is_symlink()
        ),
        key=lambda path: (path.stat().st_mtime_ns, path.name),
        reverse=True,
    )
    removed = archives[retention:]
    for path in removed:
        path.unlink()
    return removed


def run_cloud_backup(sync_directory: Path, retention: int) -> Path:
    if retention < 1:
        raise CloudBackupError("La conservation doit être supérieure à zéro.")
    password = get_password()
    plain = create_backup(check_backend=False)
    encrypted = None
    try:
        encrypted = encrypt_archive(plain, password)
        destination = copy_to_sync_directory(encrypted, sync_directory, password)
        prune_backups(sync_directory, retention)
        return destination
    finally:
        plain.unlink(missing_ok=True)
        if encrypted is not None:
            encrypted.unlink(missing_ok=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync-directory", type=Path, required=True)
    parser.add_argument("--retention", type=int, default=5)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        archive = run_cloud_backup(args.sync_directory, args.retention)
        print(
            f"Archive chiffrée vérifiée dans le dossier de synchronisation : {archive}"
        )
        print("Google Drive la téléversera lorsque son application sera connectée.")
        return 0
    except (BackupError, CloudBackupError, OSError) as error:
        print(f"Erreur de sauvegarde : {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
