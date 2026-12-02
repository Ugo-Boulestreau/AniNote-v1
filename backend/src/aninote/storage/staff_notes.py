"""Notes générales d'une personne, sans dossier ni appel externe."""

import json
from pathlib import Path
import sqlite3

from aninote.models.note import NoteBase, StaffNote
from aninote.storage.database import DEFAULT_DATABASE_PATH, open_database, transaction
from aninote.storage.notes import NoteNotFoundError


def _read_note(row: sqlite3.Row) -> StaffNote:
    return StaffNote.model_validate({**dict(row), "content": json.loads(row["content"])})


def list_staff_notes(connection: sqlite3.Connection, staff_id: int) -> list[StaffNote]:
    return [_read_note(row) for row in connection.execute(
        "SELECT * FROM staff_notes WHERE staff_id = ? ORDER BY created_at DESC, id DESC", (staff_id,),
    )]


def save_staff_note(
    staff_id: int, note: NoteBase, note_id: int | None = None, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> StaffNote:
    note = NoteBase.model_validate(note.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        if connection.execute("SELECT 1 FROM staff WHERE id = ?", (staff_id,)).fetchone() is None:
            raise NoteNotFoundError("Personne introuvable.")
        values = (note.category.value, note.title, note.content.model_dump_json(exclude_defaults=True))
        if note_id is None:
            row = connection.execute("""
                INSERT INTO staff_notes (category, title, content, staff_id)
                VALUES (?, ?, ?, ?) RETURNING *
            """, (*values, staff_id)).fetchone()
        else:
            row = connection.execute("""
                UPDATE staff_notes SET category = ?, title = ?, content = ?,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE staff_id = ? AND id = ? RETURNING *
            """, (*values, staff_id, note_id)).fetchone()
        if row is None:
            raise NoteNotFoundError("Note introuvable pour cette personne.")
        return _read_note(row)


def delete_staff_note(staff_id: int, note_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH) -> None:
    with open_database(path) as connection, transaction(connection, write=True):
        row = connection.execute(
            "DELETE FROM staff_notes WHERE staff_id = ? AND id = ? RETURNING id", (staff_id, note_id),
        ).fetchone()
        if row is None:
            raise NoteNotFoundError("Note introuvable pour cette personne.")
