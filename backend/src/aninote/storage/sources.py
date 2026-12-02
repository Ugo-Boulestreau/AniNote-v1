"""Écriture des liens dans un dossier existant, sans accès réseau."""

from pathlib import Path
import sqlite3

from aninote.models.dossier.documentation import Source, SourceBase, SourceCreateRequest
from aninote.storage.database import DEFAULT_DATABASE_PATH, open_database, transaction
from aninote.storage.dossiers import touch_dossier


class SourceNotFoundError(ValueError):
    """Le dossier ou la source demandée n'existe pas dans ce contexte."""


class SourceContextError(ValueError):
    """L'œuvre transmise ne fait pas partie du dossier."""


class SourceInUseError(ValueError):
    """Des notes utilisent encore la source à supprimer."""


def _require_dossier(connection: sqlite3.Connection, franchise_id: int) -> None:
    if connection.execute("SELECT 1 FROM franchises WHERE id = ?", (franchise_id,)).fetchone() is None:
        raise SourceNotFoundError("Dossier introuvable.")


def _require_source(connection: sqlite3.Connection, franchise_id: int, source_id: int) -> Source:
    _require_dossier(connection, franchise_id)
    row = connection.execute(
        "SELECT * FROM sources WHERE franchise_id = ? AND id = ?", (franchise_id, source_id),
    ).fetchone()
    if row is None:
        raise SourceNotFoundError("Source introuvable dans ce dossier.")
    return Source.model_validate(dict(row))


def _metadata_values(source: SourceBase) -> tuple:
    return (
        str(source.url), source.title, source.description, source.platform.value,
        source.category.value,
        source.source_theme,
        source.published_on.isoformat() if source.published_on is not None else None,
        source.preview.model_dump_json() if source.preview is not None else None,
    )


def _insert_source(
    connection: sqlite3.Connection, franchise_id: int | None, source: SourceBase, *,
    anime_entry_id: int | None = None, staff_id: int | None = None,
) -> int:
    if franchise_id is not None:
        _require_dossier(connection, franchise_id)
    if anime_entry_id is not None:
        included = connection.execute("""
            SELECT 1 FROM franchise_anime_entries WHERE franchise_id = ? AND anime_entry_id = ?
        """, (franchise_id, anime_entry_id)).fetchone()
        if included is None:
            raise SourceContextError("L'œuvre doit appartenir au dossier courant.")
    return connection.execute("""
        INSERT INTO sources (
            franchise_id, anime_entry_id, staff_id, url, title, description, platform, category, source_theme, published_on, preview
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id
    """, (franchise_id, anime_entry_id, staff_id, *_metadata_values(source))).fetchone()["id"]


def create_source(
    franchise_id: int, source: SourceCreateRequest, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Source:
    source = SourceCreateRequest.model_validate(source.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        source_id = _insert_source(connection, franchise_id, source, anime_entry_id=source.anime_entry_id)
        touch_dossier(connection, franchise_id)
        return _require_source(connection, franchise_id, source_id)


def create_staff_source(staff_id: int, source: SourceBase, *, path: str | Path = DEFAULT_DATABASE_PATH) -> Source:
    source = SourceBase.model_validate(source.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        if connection.execute("SELECT 1 FROM staff WHERE id = ?", (staff_id,)).fetchone() is None:
            raise SourceNotFoundError("Personne introuvable.")
        source_id = _insert_source(connection, None, source, staff_id=staff_id)
        row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return Source.model_validate(dict(row))


def import_captured_source(
    capture_id: str,
    franchise_id: int,
    source: SourceCreateRequest,
    *,
    path: str | Path = DEFAULT_DATABASE_PATH,
) -> tuple[Source | None, int, bool]:
    """Crée la source et son reçu dans une seule transaction idempotente."""

    source = SourceCreateRequest.model_validate(source.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        receipt = connection.execute(
            "SELECT franchise_id FROM capture_import_receipts WHERE capture_id = ?",
            (capture_id,),
        ).fetchone()
        if receipt is not None:
            return None, receipt["franchise_id"], True

        source_id = _insert_source(connection, franchise_id, source, anime_entry_id=source.anime_entry_id)
        connection.execute(
            "INSERT INTO capture_import_receipts (capture_id, franchise_id, source_id) VALUES (?, ?, ?)",
            (capture_id, franchise_id, source_id),
        )
        touch_dossier(connection, franchise_id)
        return _require_source(connection, franchise_id, source_id), franchise_id, False


def update_source(
    franchise_id: int, source_id: int, source: SourceBase, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Source:
    """Remplace les métadonnées ; conserve le contexte et la date d'ajout."""

    source = SourceBase.model_validate(source.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        _require_source(connection, franchise_id, source_id)
        connection.execute("""
            UPDATE sources SET url = ?, title = ?, description = ?, platform = ?, category = ?,
                source_theme = ?, published_on = ?, preview = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE franchise_id = ? AND id = ?
        """, (*_metadata_values(source), franchise_id, source_id))
        touch_dossier(connection, franchise_id)
        return _require_source(connection, franchise_id, source_id)


def set_source_read_status(
    franchise_id: int, source_id: int, is_read: bool, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Source:
    with open_database(path) as connection, transaction(connection, write=True):
        source = _require_source(connection, franchise_id, source_id)
        if source.is_read == is_read:
            return source
        connection.execute("""
            UPDATE sources SET is_read = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE franchise_id = ? AND id = ?
        """, (is_read, franchise_id, source_id))
        return _require_source(connection, franchise_id, source_id)


def delete_source(
    franchise_id: int, source_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> None:
    with open_database(path) as connection, transaction(connection, write=True):
        _require_source(connection, franchise_id, source_id)
        if connection.execute("SELECT 1 FROM notes WHERE source_id = ? LIMIT 1", (source_id,)).fetchone():
            raise SourceInUseError("Cette source est utilisée par des notes. Supprimez d’abord les notes associées.")
        connection.execute("DELETE FROM sources WHERE franchise_id = ? AND id = ?", (franchise_id, source_id))
        touch_dossier(connection, franchise_id)
