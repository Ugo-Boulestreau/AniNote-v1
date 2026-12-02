"""Reçus locaux et création idempotente des sources importées."""

from pathlib import Path
import sqlite3
from uuid import UUID

from aninote.models.dossier.documentation import Source
from aninote.storage.database import DEFAULT_DATABASE_PATH, open_database, transaction


def imported_capture_ids(
    capture_ids: list[UUID], *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> set[UUID]:
    if not capture_ids:
        return set()
    placeholders = ",".join("?" for _ in capture_ids)
    with open_database(path) as connection:
        rows = connection.execute(
            f"SELECT capture_id FROM capture_import_receipts WHERE capture_id IN ({placeholders})",
            tuple(str(capture_id) for capture_id in capture_ids),
        )
        return {UUID(row["capture_id"]) for row in rows}


def capture_receipt(
    capture_id: UUID, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> tuple[int, int] | None:
    with open_database(path) as connection:
        row = connection.execute(
            "SELECT franchise_id, source_id FROM capture_import_receipts WHERE capture_id = ?",
            (str(capture_id),),
        ).fetchone()
        return (row["franchise_id"], row["source_id"]) if row is not None else None
