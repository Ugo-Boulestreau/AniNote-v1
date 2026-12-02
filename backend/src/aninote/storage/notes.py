"""Écriture des notes dans un dossier existant, sans accès réseau."""

from pathlib import Path
import sqlite3

from aninote.models.note import Note, NoteBase, NoteCategory, NoteCreateRequest, NoteStaffAssignment, NoteStaffLink, NoteStaffLinkRequest
from aninote.models.staff.staff import Staff
from aninote.storage.database import DEFAULT_DATABASE_PATH, open_database, transaction
from aninote.storage.dossiers import touch_dossier


class NoteNotFoundError(ValueError):
    """Le dossier ou la note n'existe pas dans ce contexte."""


class NoteContextError(ValueError):
    """Les références ou la catégorie de la note sont incompatibles."""


class NoteLinkConflictError(ValueError):
    """Cette note est déjà associée à cette personne."""


def _require_dossier(connection: sqlite3.Connection, franchise_id: int) -> None:
    if connection.execute("SELECT 1 FROM franchises WHERE id = ?", (franchise_id,)).fetchone() is None:
        raise NoteNotFoundError("Dossier introuvable.")


def _require_note(connection: sqlite3.Connection, franchise_id: int, note_id: int) -> Note:
    _require_dossier(connection, franchise_id)
    row = connection.execute(
        "SELECT * FROM notes WHERE franchise_id = ? AND id = ?", (franchise_id, note_id),
    ).fetchone()
    if row is None:
        raise NoteNotFoundError("Note introuvable dans ce dossier.")
    return Note.model_validate(dict(row))


def _validate_category(note: NoteBase, anime_id: int | None, staff_id: int | None) -> None:
    try:
        note._validate_staff_context(anime_id, staff_id)
    except ValueError as error:
        raise NoteContextError(str(error)) from error


def _check_duplicate(connection: sqlite3.Connection, franchise_id: int, note: NoteBase,
                     anime_id: int | None, staff_id: int | None, note_id: int = 0) -> None:
    if note.category == NoteCategory.STAFF and connection.execute("""
        SELECT 1 FROM notes WHERE franchise_id = ? AND anime_entry_id = ? AND staff_id = ?
        AND category = 'staff' AND id <> ?
    """, (franchise_id, anime_id, staff_id, note_id)).fetchone():
        raise NoteContextError("Une seule note de staff par personne et par œuvre.")


def create_note(
    franchise_id: int, note: NoteCreateRequest, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Note:
    note = NoteCreateRequest.model_validate(note.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        _require_dossier(connection, franchise_id)
        anime_id = note.anime_entry_id
        if note.source_id is not None:
            source = connection.execute(
                "SELECT anime_entry_id FROM sources WHERE franchise_id = ? AND id = ?",
                (franchise_id, note.source_id),
            ).fetchone()
            if source is None:
                raise NoteContextError("La source doit appartenir au dossier courant.")
            if anime_id is not None and anime_id != source["anime_entry_id"]:
                raise NoteContextError("La note doit conserver le contexte de sa source.")
            anime_id = source["anime_entry_id"]
        if anime_id is not None and connection.execute("""
            SELECT 1 FROM franchise_anime_entries WHERE franchise_id = ? AND anime_entry_id = ?
        """, (franchise_id, anime_id)).fetchone() is None:
            raise NoteContextError("L'œuvre doit appartenir au dossier courant.")
        if note.staff_id is not None:
            _require_staff(connection, franchise_id, note.staff_id)
        _validate_category(note, anime_id, note.staff_id)
        _check_duplicate(connection, franchise_id, note, anime_id, note.staff_id)
        note_id = connection.execute("""
            INSERT INTO notes (franchise_id, anime_entry_id, staff_id, source_id, category, title, content)
            VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id
        """, (franchise_id, anime_id, note.staff_id, note.source_id,
              note.category.value, note.title, note.content.model_dump_json(exclude_defaults=True))).fetchone()["id"]
        touch_dossier(connection, franchise_id)
        return _require_note(connection, franchise_id, note_id)


def update_note(
    franchise_id: int, note_id: int, note: NoteBase, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Note:
    note = NoteBase.model_validate(note.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        existing = _require_note(connection, franchise_id, note_id)
        _validate_category(note, existing.anime_entry_id, existing.staff_id)
        _check_duplicate(connection, franchise_id, note, existing.anime_entry_id, existing.staff_id, note_id)
        if note.category == NoteCategory.STAFF and connection.execute(
            "SELECT 1 FROM note_staff_links WHERE note_id = ?", (note_id,),
        ).fetchone():
            raise NoteContextError("Une note documentaire associée au staff doit garder sa catégorie documentaire.")
        connection.execute("""
            UPDATE notes SET category = ?, title = ?, content = ?,
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE franchise_id = ? AND id = ?
        """, (note.category.value, note.title, note.content.model_dump_json(exclude_defaults=True), franchise_id, note_id))
        touch_dossier(connection, franchise_id)
        return _require_note(connection, franchise_id, note_id)


def delete_note(
    franchise_id: int, note_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> None:
    with open_database(path) as connection, transaction(connection, write=True):
        _require_note(connection, franchise_id, note_id)
        connection.execute("DELETE FROM note_staff_links WHERE note_id = ?", (note_id,))
        connection.execute("DELETE FROM notes WHERE franchise_id = ? AND id = ?", (franchise_id, note_id))
        touch_dossier(connection, franchise_id)


def add_staff_link(
    franchise_id: int, note_id: int, request: NoteStaffLinkRequest,
    *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> NoteStaffAssignment:
    request = NoteStaffLinkRequest.model_validate(request.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        note = _require_note(connection, franchise_id, note_id)
        if note.source_id is None or note.category == NoteCategory.STAFF:
            raise NoteContextError("Seule une note documentaire peut être associée au staff.")
        if request.staff_id is not None:
            member = _require_staff(connection, franchise_id, request.staff_id)
        else:
            row = connection.execute(
                "INSERT INTO staff (name) VALUES (?) RETURNING *", (request.staff_name,),
            ).fetchone()
            member = Staff.model_validate(dict(row))
        if connection.execute("SELECT 1 FROM note_staff_links WHERE note_id = ? AND staff_id = ?",
                              (note_id, member.id)).fetchone():
            raise NoteLinkConflictError("Cette personne est déjà associée à cette note.")
        connection.execute("INSERT INTO note_staff_links VALUES (?, ?)", (note_id, member.id))
        touch_dossier(connection, franchise_id)
        return NoteStaffAssignment(staff=member, link=NoteStaffLink(note_id=note_id, staff_id=member.id))


def remove_staff_link(
    franchise_id: int, note_id: int, staff_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> None:
    with open_database(path) as connection, transaction(connection, write=True):
        _require_note(connection, franchise_id, note_id)
        removed = connection.execute(
            "DELETE FROM note_staff_links WHERE note_id = ? AND staff_id = ? RETURNING note_id",
            (note_id, staff_id),
        ).fetchone()
        if removed is None:
            raise NoteNotFoundError("Association introuvable dans ce dossier.")
        touch_dossier(connection, franchise_id)


def _require_staff(connection: sqlite3.Connection, franchise_id: int, staff_id: int) -> Staff:
    if connection.execute("""
        SELECT 1 FROM staff WHERE id = ? AND id IN (
            SELECT staff_id FROM franchise_staff WHERE franchise_id = ?
            UNION SELECT staff_id FROM notes WHERE franchise_id = ?
            UNION SELECT staff_id FROM sources WHERE franchise_id = ?
            UNION SELECT l.staff_id FROM note_staff_links l JOIN notes n ON n.id = l.note_id
                WHERE n.franchise_id = ?
        )
    """, (staff_id, franchise_id, franchise_id, franchise_id, franchise_id)).fetchone() is None:
        raise NoteContextError("La personne doit être présente dans le dossier.")
    return Staff.model_validate(dict(connection.execute("SELECT * FROM staff WHERE id = ?", (staff_id,)).fetchone()))
