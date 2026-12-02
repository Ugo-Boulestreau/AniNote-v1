"""Vérifie et restaure une archive AniNote chiffrée."""

from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
from datetime import datetime, timezone
from uuid import uuid4

import pyzipper

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from aninote.storage.database import SCHEMA_VERSION, open_database
from backup_data import (
    DATABASE_NAMES,
    BackupError,
    _assert_backend_stopped,
    _cover_files,
    _check_cover_references,
    _check_database,
    create_backup,
)
from cloud_backup import CloudBackupError, encrypt_archive


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data"
BACKUP_PASSWORD_ENV = "ANINOTE_BACKUP_PASSWORD"
MANIFEST_LIMIT = 1024 * 1024
COVER_NAME_PATTERN = re.compile(r"[0-9a-f]{32}\.(?:png|jpg|webp)")
DATABASE_MEMBERS = {f"data/{name}" for name in DATABASE_NAMES}
DATABASE_SIDECARS = tuple(
    f"{database}-{suffix}"
    for database in DATABASE_NAMES
    for suffix in ("wal", "shm", "journal")
)
RESTORE_TARGETS = (*DATABASE_NAMES, *DATABASE_SIDECARS, "dossier-covers")


class RestoreError(RuntimeError):
    """L’archive ne peut pas être restaurée sans risque."""


@dataclass(frozen=True)
class RestoreResult:
    archive: Path
    schema_version: int
    cover_count: int
    safety_archive: Path | None


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise RestoreError("Le manifeste contient une clé dupliquée.")
        result[key] = value
    return result


def _member_path(name: str) -> PurePosixPath:
    if not name or "\\" in name or ":" in name:
        raise RestoreError("L’archive contient un chemin de fichier interdit.")
    path = PurePosixPath(name)
    if path.is_absolute() or path.as_posix() != name or any(
        part in {"", ".", ".."} for part in path.parts
    ):
        raise RestoreError("L’archive contient un chemin de fichier interdit.")
    if name in DATABASE_MEMBERS:
        return path
    if (
        len(path.parts) == 3
        and path.parts[:2] == ("data", "dossier-covers")
        and COVER_NAME_PATTERN.fullmatch(path.name)
    ):
        return path
    raise RestoreError(f"Fichier inattendu dans l’archive : {name}")


def _file_metadata(value: object, name: str) -> tuple[int, str]:
    if not isinstance(value, dict) or set(value) != {"size", "sha256"}:
        raise RestoreError(f"Métadonnées invalides dans le manifeste : {name}")
    size = value["size"]
    digest = value["sha256"]
    if (
        not isinstance(size, int)
        or isinstance(size, bool)
        or size < 0
        or not isinstance(digest, str)
        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
    ):
        raise RestoreError(f"Métadonnées invalides dans le manifeste : {name}")
    return size, digest


def _extract_and_validate(
    archive_path: Path, password: str, staging_directory: Path
) -> int:
    try:
        with pyzipper.AESZipFile(archive_path, "r") as archive:
            archive.setpassword(password.encode("utf-8"))
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise RestoreError("L’archive contient des fichiers dupliqués.")
            if "manifest.json" not in names:
                raise RestoreError("Le manifeste de sauvegarde est absent.")
            for info in infos:
                if (
                    info.is_dir()
                    or not info.flag_bits & 0x1
                    or stat.S_ISLNK((info.external_attr >> 16) & 0xFFFF)
                ):
                    raise RestoreError("L’archive contient une entrée non conforme.")
                if info.filename != "manifest.json":
                    _member_path(info.filename)

            manifest_info = archive.getinfo("manifest.json")
            if manifest_info.file_size > MANIFEST_LIMIT:
                raise RestoreError("Le manifeste est trop volumineux.")
            manifest = json.loads(
                archive.read("manifest.json"),
                object_pairs_hook=_unique_json_object,
            )
            if not isinstance(manifest, dict):
                raise RestoreError("Le manifeste de sauvegarde est invalide.")
            manifest_version = manifest.get("schema_version")
            if (
                not isinstance(manifest_version, int)
                or isinstance(manifest_version, bool)
                or manifest_version != SCHEMA_VERSION
            ):
                raise RestoreError(
                    "Cette sauvegarde utilise un schéma AniNote différent. "
                    f"Version attendue : {SCHEMA_VERSION}."
                )

            files = manifest.get("files")
            if not isinstance(files, dict) or not DATABASE_MEMBERS.issubset(files):
                raise RestoreError("Le manifeste ne contient pas les deux bases AniNote.")
            database_versions = manifest.get("databases")
            if (
                not isinstance(database_versions, dict)
                or set(database_versions) != set(DATABASE_NAMES)
            ):
                raise RestoreError("Les versions des bases sont absentes du manifeste.")

            expected_members = {"manifest.json", *files.keys()}
            if expected_members != set(names):
                raise RestoreError(
                    "Le contenu de l’archive ne correspond pas à son manifeste."
                )

            staged_data = staging_directory / "data"
            staged_data.mkdir(parents=True, exist_ok=True)
            for name, metadata in files.items():
                relative = _member_path(name)
                expected_size, expected_digest = _file_metadata(metadata, name)
                info = archive.getinfo(name)
                if info.file_size != expected_size:
                    raise RestoreError(
                        f"Taille incohérente dans le manifeste : {name}"
                    )
                destination = staged_data.joinpath(*relative.parts[1:])
                destination.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                copied_size = 0
                with archive.open(info, "r") as source, destination.open("xb") as target:
                    while chunk := source.read(1024 * 1024):
                        copied_size += len(chunk)
                        if copied_size > expected_size:
                            raise RestoreError(
                                f"Le fichier dépasse la taille annoncée : {name}"
                            )
                        digest.update(chunk)
                        target.write(chunk)
                if (
                    copied_size != expected_size
                    or digest.hexdigest() != expected_digest
                ):
                    raise RestoreError(
                        f"Vérification d’empreinte échouée : {name}"
                    )

            for name in DATABASE_NAMES:
                path = staged_data / name
                version = _check_database(
                    path, SCHEMA_VERSION if name == DATABASE_NAMES[0] else None
                )
                version_entry = database_versions[name]
                if (
                    not isinstance(version_entry, dict)
                    or set(version_entry) != {"user_version"}
                    or version_entry["user_version"] != version
                ):
                    raise RestoreError(
                        f"Version SQLite incohérente dans le manifeste : {name}"
                    )
            covers = staged_data / "dossier-covers"
            covers.mkdir(exist_ok=True)
            _check_cover_references(staged_data / DATABASE_NAMES[0], covers)
            return len(list(covers.iterdir()))
    except RestoreError:
        raise
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        pyzipper.BadZipFile,
        sqlite3.Error,
        BackupError,
    ) as error:
        raise RestoreError(
            "Impossible de lire la sauvegarde. Vérifiez le mot de passe et l’intégrité de l’archive."
        ) from error


def _create_safety_archive(
    data_directory: Path, password: str
) -> Path | None:
    database_paths = [data_directory / name for name in DATABASE_NAMES]
    present = [path.exists() or path.is_symlink() for path in database_paths]
    covers = data_directory / "dossier-covers"
    sidecars = [data_directory / name for name in DATABASE_SIDECARS]
    if (
        any(path.is_symlink() for path in (*database_paths, *sidecars))
        or covers.is_symlink()
    ):
        raise RestoreError("Les données locales contiennent un lien symbolique inattendu.")
    for database, exists in zip(DATABASE_NAMES, present, strict=True):
        if not exists and any(
            (data_directory / f"{database}-{suffix}").exists()
            for suffix in ("wal", "shm", "journal")
        ):
            raise RestoreError(
                f"Un journal SQLite existe sans sa base locale : {database}"
            )
    try:
        cover_files = _cover_files(covers) if covers.exists() else []
    except BackupError as error:
        raise RestoreError(
            "Les couvertures locales existantes ne peuvent pas être sauvegardées."
        ) from error
    if not any(present) and not cover_files:
        return None
    if any(
        exists and not path.is_file()
        for path, exists in zip(database_paths, present, strict=True)
    ):
        raise RestoreError("Une base locale n’est pas un fichier ordinaire.")

    backup_directory = data_directory / "backups"
    if backup_directory.is_symlink():
        raise RestoreError("Le dossier des sauvegardes locales est un lien symbolique.")
    backup_directory.mkdir(parents=True, exist_ok=True)
    plain_archive: Path | None = None
    encrypted_archive: Path | None = None
    with tempfile.TemporaryDirectory(
        prefix=".aninote-pre-restore-", dir=data_directory
    ) as temporary:
        snapshot_data = Path(temporary) / "data"
        snapshot_data.mkdir()
        try:
            for name, exists in zip(DATABASE_NAMES, present, strict=True):
                destination = snapshot_data / name
                if exists:
                    if not (data_directory / name).is_file():
                        raise RestoreError(
                            f"La base locale n’est pas un fichier ordinaire : {name}"
                        )
                    with (
                        closing(sqlite3.connect(data_directory / name)) as source,
                        closing(sqlite3.connect(destination)) as target,
                    ):
                        source.backup(target)
                elif name == DATABASE_NAMES[0]:
                    with open_database(destination):
                        pass
                else:
                    with closing(sqlite3.connect(destination)):
                        pass

            snapshot_covers = snapshot_data / "dossier-covers"
            snapshot_covers.mkdir()
            for source_cover in cover_files:
                shutil.copy2(source_cover, snapshot_covers / source_cover.name)
            plain_archive = create_backup(
                snapshot_data, Path(temporary) / "plain", check_backend=False
            )
            encrypted_archive = encrypt_archive(plain_archive, password)
            safety_archive = backup_directory / (
                "aninote-pre-restore-"
                + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                + "-"
                + uuid4().hex[:8]
                + ".encrypted.zip"
            )
            os.replace(encrypted_archive, safety_archive)
            encrypted_archive = None
            return safety_archive
        except (BackupError, CloudBackupError, OSError, sqlite3.Error) as error:
            raise RestoreError(
                "La sauvegarde de sécurité des données locales a échoué ; "
                "les données n’ont pas été remplacées."
            ) from error
        finally:
            if plain_archive is not None:
                plain_archive.unlink(missing_ok=True)
            if encrypted_archive is not None:
                encrypted_archive.unlink(missing_ok=True)


def _remove_target(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _install_staged_data(
    staging_directory: Path, data_directory: Path
) -> None:
    staged_data = staging_directory / "data"
    staged_covers = staged_data / "dossier-covers"
    staged_covers.mkdir(exist_ok=True)
    data_directory.mkdir(parents=True, exist_ok=True)
    rollback_directory = staging_directory / "previous"
    rollback_directory.mkdir()
    moved_old: list[str] = []
    installed: list[str] = []

    try:
        for name in RESTORE_TARGETS:
            target = data_directory / name
            staged = staged_data / name
            previous = rollback_directory / name
            if target.is_symlink():
                raise RestoreError(
                    f"Un chemin local inattendu empêche la restauration : {target.name}"
                )
            if target.exists() and name == "dossier-covers" and not target.is_dir():
                raise RestoreError(
                    "Le dossier local des couvertures n’est pas un dossier."
                )
            if target.exists() and name != "dossier-covers" and not target.is_file():
                raise RestoreError(
                    f"Un fichier local inattendu empêche la restauration : {target.name}"
                )
            if target.exists():
                os.replace(target, previous)
                moved_old.append(name)
            if staged.exists():
                os.replace(staged, target)
                installed.append(name)
    except (OSError, RestoreError) as error:
        rollback_errors: list[str] = []
        for name in reversed(installed):
            try:
                _remove_target(data_directory / name)
            except OSError:
                rollback_errors.append(name)
        for name in reversed(moved_old):
            try:
                os.replace(rollback_directory / name, data_directory / name)
            except OSError:
                rollback_errors.append(name)
        if rollback_errors:
            raise RestoreError(
                "La restauration a échoué et le retour arrière est incomplet pour : "
                + ", ".join(rollback_errors)
            ) from error
        if isinstance(error, RestoreError):
            raise
        raise RestoreError(
            "La copie des données a échoué ; les fichiers précédents ont été restaurés."
        ) from error


def restore_backup(
    archive_path: str | Path,
    password: str,
    *,
    data_directory: str | Path = DEFAULT_DATA_DIR,
    api_port: int = 8000,
) -> RestoreResult:
    if len(password) < 12:
        raise RestoreError("Le mot de passe doit contenir au moins 12 caractères.")
    archive = Path(archive_path)
    if archive.is_symlink():
        raise RestoreError("Le fichier de sauvegarde ne peut pas être un lien symbolique.")
    try:
        archive = archive.resolve(strict=True)
    except OSError as error:
        raise RestoreError("Le fichier de sauvegarde est introuvable.") from error
    if not archive.is_file() or not archive.name.endswith(".encrypted.zip"):
        raise RestoreError("Sélectionnez une archive AniNote .encrypted.zip.")

    raw_data_directory = Path(data_directory)
    if raw_data_directory.is_symlink():
        raise RestoreError("Le dossier data ne peut pas être un lien symbolique.")
    data = raw_data_directory.resolve()
    if data == data.parent:
        raise RestoreError("Le chemin de restauration est invalide.")
    if data.exists() and not data.is_dir():
        raise RestoreError("Le chemin data existe mais n’est pas un dossier.")

    try:
        _assert_backend_stopped(api_port)
    except BackupError as error:
        raise RestoreError(str(error)) from error

    data.parent.mkdir(parents=True, exist_ok=True)
    data_existed = data.exists()
    data.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(
            prefix=".aninote-restore-", dir=data
        ) as temporary:
            staging = Path(temporary)
            cover_count = _extract_and_validate(archive, password, staging)
            safety_archive = _create_safety_archive(data, password)
            _install_staged_data(staging, data)
    finally:
        if not data_existed and not any(data.iterdir()):
            data.rmdir()

    return RestoreResult(
        archive=archive,
        schema_version=SCHEMA_VERSION,
        cover_count=cover_count,
        safety_archive=safety_archive,
    )


def _get_password() -> str:
    password = os.environ.get(BACKUP_PASSWORD_ENV, "")
    if len(password) < 12:
        raise RestoreError(
            f"{BACKUP_PASSWORD_ENV} doit contenir au moins 12 caractères."
        )
    return password


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--api-port", type=int, default=8000)
    args = parser.parse_args()
    try:
        result = restore_backup(
            args.archive, _get_password(), api_port=args.api_port
        )
        print(f"Restauration vérifiée depuis : {result.archive}")
        print(f"Schéma AniNote : {result.schema_version}")
        print(f"Couvertures locales restaurées : {result.cover_count}")
        if result.safety_archive is not None:
            print(f"Sauvegarde de sécurité conservée : {result.safety_archive}")
        print(
            "Restauration terminée. Les réglages locaux et les autres fichiers de data "
            "ont été conservés. Vous pouvez relancer l’API AniNote."
        )
        return 0
    except (RestoreError, OSError) as error:
        print(f"Erreur de restauration : {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
