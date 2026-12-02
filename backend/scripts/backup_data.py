"""Crée et vérifie une archive locale des bases AniNote et des couvertures."""

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import sqlite3
import tempfile
from uuid import uuid4
import zipfile

from aninote.storage.database import SCHEMA_VERSION


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data"
DEFAULT_BACKUP_DIR = DEFAULT_DATA_DIR / "backups"
DATABASE_NAMES = ("aninote.sqlite3", "anilist-cache.sqlite3")
COVER_NAME_PATTERN = re.compile(r"[0-9a-f]{32}\.(?:png|jpg|webp)")
LOCAL_COVER_PATTERN = re.compile(r"/dossiers/(\d+)/cover/file/([0-9a-f]{32}\.(?:png|jpg|webp))")


class BackupError(RuntimeError):
    """La sauvegarde ne peut pas être créée ou vérifiée."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_database(path: Path, expected_version: int | None = None) -> int:
    if not path.is_file():
        raise BackupError(f"Base SQLite absente : {path}")
    try:
        with closing(sqlite3.connect(path)) as connection:
            result = connection.execute("PRAGMA quick_check").fetchall()
            if result != [("ok",)]:
                raise BackupError(f"Échec du contrôle SQLite : {path}")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise BackupError(f"Clé étrangère incohérente dans : {path}")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.Error as error:
        raise BackupError(f"Impossible de vérifier la base SQLite : {path}") from error
    if expected_version is not None and version != expected_version:
        raise BackupError(
            f"Schéma inattendu dans {path.name} : {version}, attendu {expected_version}."
        )
    return version


def _cover_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    if not directory.is_dir():
        raise BackupError(f"Le chemin des couvertures n’est pas un dossier : {directory}")
    files = []
    for path in sorted(directory.iterdir()):
        if path.is_symlink() or not path.is_file() or not COVER_NAME_PATTERN.fullmatch(path.name):
            raise BackupError(f"Fichier de couverture inattendu : {path.name}")
        files.append(path)
    return files


def _check_cover_references(database: Path, cover_directory: Path) -> None:
    available = {path.name for path in _cover_files(cover_directory)}
    with closing(sqlite3.connect(database)) as connection:
        rows = connection.execute("SELECT id, cover_image FROM franchises WHERE cover_image IS NOT NULL")
        for franchise_id, cover in rows:
            if not isinstance(cover, str) or not cover.startswith("/dossiers/") or "/cover/file/" not in cover:
                continue
            match = LOCAL_COVER_PATTERN.fullmatch(cover)
            if match is None or int(match.group(1)) != franchise_id or match.group(2) not in available:
                raise BackupError(
                    f"La couverture locale du dossier {franchise_id} est absente ou incohérente."
                )


def _assert_backend_stopped(port: int) -> None:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            raise BackupError(
                f"Un service écoute sur 127.0.0.1:{port}. Arrêtez le backend AniNote avant la sauvegarde "
                "pour garder les bases et les couvertures cohérentes."
            )
    except OSError:
        return


def _restore_and_verify(archive: Path) -> None:
    try:
        with zipfile.ZipFile(archive) as bundle, tempfile.TemporaryDirectory(prefix="aninote-restore-check-") as temp:
            if bundle.testzip() is not None:
                raise BackupError("L’archive contient un fichier ZIP endommagé.")
            root = Path(temp)
            manifest = json.loads(bundle.read("manifest.json"))
            expected_files = manifest["files"]
            for name, metadata in expected_files.items():
                relative = PurePosixPath(name)
                if relative.is_absolute() or ".." in relative.parts or "\\" in name:
                    raise BackupError("Chemin invalide dans le manifeste de sauvegarde.")
                destination = root.joinpath(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(bundle.read(name))
                if destination.stat().st_size != metadata["size"] or _sha256(destination) != metadata["sha256"]:
                    raise BackupError(f"Vérification d’empreinte échouée : {name}")

            data_directory = root / "data"
            for name in DATABASE_NAMES:
                expected_version = manifest["databases"][name]["user_version"]
                version = _check_database(data_directory / name)
                if version != expected_version:
                    raise BackupError(f"Version SQLite différente après restauration : {name}")
            _check_database(data_directory / DATABASE_NAMES[0], SCHEMA_VERSION)
            _check_cover_references(data_directory / DATABASE_NAMES[0], data_directory / "dossier-covers")
    except BackupError:
        raise
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, sqlite3.Error) as error:
        raise BackupError("Impossible de restaurer et vérifier l’archive temporaire.") from error


def create_backup(
    data_directory: Path = DEFAULT_DATA_DIR,
    backup_directory: Path = DEFAULT_BACKUP_DIR,
    *,
    api_port: int = 8000,
    check_backend: bool = True,
) -> Path:
    """Sauvegarde les bases et couvertures ; refuse un backend actif par défaut."""

    data_directory = data_directory.resolve()
    if check_backend:
        _assert_backend_stopped(api_port)

    database_paths = {name: data_directory / name for name in DATABASE_NAMES}
    for name, path in database_paths.items():
        _check_database(path, SCHEMA_VERSION if name == DATABASE_NAMES[0] else None)

    cover_directory = data_directory / "dossier-covers"
    cover_files = _cover_files(cover_directory)
    _check_cover_references(database_paths[DATABASE_NAMES[0]], cover_directory)

    backup_directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = backup_directory / f"aninote-backup-{timestamp}-{uuid4().hex[:8]}.zip"

    with tempfile.TemporaryDirectory(prefix=".aninote-backup-", dir=backup_directory) as temp:
        staging = Path(temp)
        staged_data = staging / "data"
        staged_covers = staged_data / "dossier-covers"
        staged_covers.mkdir(parents=True)

        for name, source_path in database_paths.items():
            destination = staged_data / name
            try:
                with closing(sqlite3.connect(source_path)) as source, closing(sqlite3.connect(destination)) as target:
                    source.backup(target)
            except sqlite3.Error as error:
                raise BackupError(f"Impossible de sauvegarder {name}.") from error

        for source in cover_files:
            shutil.copy2(source, staged_covers / source.name)

        versions = {name: _check_database(staged_data / name) for name in DATABASE_NAMES}
        _check_database(staged_data / DATABASE_NAMES[0], SCHEMA_VERSION)
        _check_cover_references(staged_data / DATABASE_NAMES[0], staged_covers)
        files = {
            path.relative_to(staging).as_posix(): {
                "size": path.stat().st_size,
                "sha256": _sha256(path),
            }
            for path in sorted(staging.rglob("*")) if path.is_file()
        }
        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "schema_version": SCHEMA_VERSION,
            "databases": {name: {"user_version": version} for name, version in versions.items()},
            "files": files,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        verified = False
        try:
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
                bundle.write(staging / "manifest.json", "manifest.json")
                for name in files:
                    bundle.write(staging.joinpath(*PurePosixPath(name).parts), name)
            _restore_and_verify(archive)
            verified = True
        finally:
            if not verified:
                archive.unlink(missing_ok=True)

    return archive


if __name__ == "__main__":
    try:
        result = create_backup()
    except BackupError as error:
        raise SystemExit(str(error)) from error
    print(f"Sauvegarde créée et restauration temporaire vérifiée : {result}")
