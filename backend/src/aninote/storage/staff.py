"""Gestion transactionnelle des personnes, présences et crédits partagés."""

from pathlib import Path
from http import HTTPStatus
import json
import sqlite3

from aninote.models.dossier.dossier import Dossier
from aninote.models.staff.staff import Credit, CreditBase, Staff, StaffAttachRequest, StaffCreate
from aninote.models.staff.staff_detail import StaffDetail, StaffGalleryEntry
from aninote.storage.database import DEFAULT_DATABASE_PATH, open_database, transaction
from aninote.storage.dossiers import _read_dossier, touch_dossier
from aninote.storage.staff_cleanup import prune_orphan_credits
from aninote.storage.staff_notes import list_staff_notes


class StaffOperationError(ValueError):
    def __init__(self, message: str, status_code: int = HTTPStatus.NOT_FOUND):
        super().__init__(message)
        self.status_code = status_code


def _require_work(connection: sqlite3.Connection, franchise_id: int, anime_id: int) -> None:
    if connection.execute("SELECT 1 FROM franchise_anime_entries WHERE franchise_id=? AND anime_entry_id=?",
                          (franchise_id, anime_id)).fetchone() is None:
        raise StaffOperationError("Œuvre introuvable dans ce dossier.")


def _require_member(connection: sqlite3.Connection, franchise_id: int, anime_id: int, staff_id: int) -> None:
    _require_work(connection, franchise_id, anime_id)
    if connection.execute("SELECT 1 FROM franchise_staff WHERE franchise_id=? AND anime_entry_id=? AND staff_id=?",
                          (franchise_id, anime_id, staff_id)).fetchone() is None:
        raise StaffOperationError("Personne non rattachée à cette œuvre du dossier.")


def _touch_and_read_dossier(connection: sqlite3.Connection, franchise_id: int) -> Dossier:
    touch_dossier(connection, franchise_id)
    dossier = _read_dossier(connection, franchise_id)
    if dossier is None:
        raise StaffOperationError("Dossier introuvable.")
    return dossier


def create_staff(request: StaffCreate, *, path: str | Path = DEFAULT_DATABASE_PATH) -> Staff:
    request = StaffCreate.model_validate(request.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        member = connection.execute("INSERT INTO staff(name) VALUES (?) RETURNING *", (request.name,)).fetchone()
        return Staff.model_validate(dict(member))


def list_staff(q: str = "", *, path: str | Path = DEFAULT_DATABASE_PATH) -> list[Staff]:
    with open_database(path) as connection, transaction(connection):
        rows = connection.execute("SELECT * FROM staff WHERE instr(lower(name), lower(?)) > 0 ORDER BY name, id", (q.strip(),))
        return [Staff.model_validate(dict(row)) for row in rows]


def list_staff_gallery(*, path: str | Path = DEFAULT_DATABASE_PATH) -> list[StaffGalleryEntry]:
    with open_database(path) as connection, transaction(connection):
        members = [dict(row) for row in connection.execute("SELECT * FROM staff ORDER BY name COLLATE NOCASE, id")]
        covers: dict[int, list[str]] = {}
        for row in connection.execute("""
            SELECT DISTINCT membership.staff_id, a.id, json_extract(a.details, '$.cover_image') AS cover_image
            FROM franchise_staff AS membership JOIN anime_entries AS a ON a.id = membership.anime_entry_id
            WHERE json_extract(a.details, '$.cover_image') IS NOT NULL
            ORDER BY membership.staff_id, a.id
        """):
            images = covers.setdefault(row["staff_id"], [])
            if len(images) < 3 and row["cover_image"] not in images:
                images.append(row["cover_image"])
        return [StaffGalleryEntry(**member, cover_images=covers.get(member["id"], [])) for member in members]


def get_staff_detail(staff_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH) -> StaffDetail:
    """Réunit les références de cette personne sans relire les dossiers entiers."""
    with open_database(path) as connection, transaction(connection):
        member = connection.execute("SELECT * FROM staff WHERE id = ?", (staff_id,)).fetchone()
        if member is None:
            raise StaffOperationError("Personne introuvable.")

        credits = []
        for row in connection.execute("SELECT * FROM credits WHERE staff_id = ? ORDER BY anime_entry_id, id", (staff_id,)):
            credit = dict(row)
            credit["episode_numbers"] = json.loads(credit["episode_numbers"])
            credits.append(credit)
        memberships = [dict(row) for row in connection.execute("""
            SELECT franchise_id, anime_entry_id, staff_id FROM franchise_staff
            WHERE staff_id = ? ORDER BY franchise_id, anime_entry_id
        """, (staff_id,))]
        # EXISTS évite de dupliquer une note à la fois directe et associée.
        notes = [dict(row) for row in connection.execute("""
            SELECT n.* FROM notes AS n WHERE n.staff_id = ? OR EXISTS (
                SELECT 1 FROM note_staff_links AS l WHERE l.note_id = n.id AND l.staff_id = ?
            ) ORDER BY n.franchise_id, n.anime_entry_id, n.id
        """, (staff_id, staff_id))]
        sources = [dict(row) for row in connection.execute("""
            SELECT s.* FROM sources AS s WHERE s.staff_id = ? OR s.id IN (
                SELECT n.source_id FROM notes AS n WHERE n.staff_id = ? OR EXISTS (
                    SELECT 1 FROM note_staff_links AS l WHERE l.note_id = n.id AND l.staff_id = ?
                )
            ) ORDER BY s.created_at DESC, s.id DESC
        """, (staff_id, staff_id, staff_id))]
        links = [dict(row) for row in connection.execute("""
            SELECT note_id, staff_id FROM note_staff_links WHERE staff_id = ? ORDER BY note_id
        """, (staff_id,))]

        anime_ids = sorted({item["anime_entry_id"] for item in (*credits, *memberships, *notes, *sources)
                            if item["anime_entry_id"] is not None})
        dossier_ids = sorted({item["franchise_id"] for item in (*memberships, *notes, *sources)
                             if item["franchise_id"] is not None})
        anime_entries = []
        dossiers = []
        if anime_ids:
            placeholders = ",".join("?" for _ in anime_ids)
            anime_entries = [dict(row) for row in connection.execute(
                f"SELECT * FROM anime_entries WHERE id IN ({placeholders}) ORDER BY title COLLATE NOCASE, id", anime_ids)]
        if dossier_ids:
            placeholders = ",".join("?" for _ in dossier_ids)
            dossiers = [dict(row) for row in connection.execute(f"""
                SELECT f.* FROM franchises AS f
                WHERE f.id IN ({placeholders}) ORDER BY f.updated_at DESC, f.id DESC
            """, dossier_ids)]

        return StaffDetail.model_validate({
            "general_notes": list_staff_notes(connection, staff_id),
            "staff": dict(member), "credits": credits, "anime_entries": anime_entries,
            "dossiers": dossiers, "staff_memberships": memberships,
            "notes": notes, "sources": sources, "note_staff_links": links,
        })


def rename_staff(staff_id: int, name: str, *, path: str | Path = DEFAULT_DATABASE_PATH) -> Staff:
    with open_database(path) as connection, transaction(connection, write=True):
        row = connection.execute("UPDATE staff SET name=? WHERE id=? RETURNING *", (name, staff_id)).fetchone()
        if row is None:
            raise StaffOperationError("Personne introuvable.")
        # Inclut aussi les dossiers où la personne est seulement référencée.
        connection.execute("""UPDATE franchises SET updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id IN (
            SELECT franchise_id FROM franchise_staff WHERE staff_id=?
            UNION SELECT franchise_id FROM notes WHERE staff_id=?
            UNION SELECT franchise_id FROM sources WHERE staff_id=?
            UNION SELECT n.franchise_id FROM notes n JOIN note_staff_links l ON l.note_id=n.id WHERE l.staff_id=?
        )""", (staff_id, staff_id, staff_id, staff_id))
        return Staff.model_validate(dict(row))


def attach_staff(franchise_id: int, anime_id: int, request: StaffAttachRequest,
                 *, path: str | Path = DEFAULT_DATABASE_PATH) -> Dossier:
    request = StaffAttachRequest.model_validate(request.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        _require_work(connection, franchise_id, anime_id)
        staff_id = request.staff_id
        if staff_id is None:
            staff_id = connection.execute("INSERT INTO staff(name) VALUES (?) RETURNING id", (request.name,)).fetchone()[0]
        elif connection.execute("SELECT 1 FROM staff WHERE id=?", (staff_id,)).fetchone() is None:
            raise StaffOperationError("Personne introuvable.")
        if connection.execute("SELECT 1 FROM franchise_staff WHERE franchise_id=? AND anime_entry_id=? AND staff_id=?",
                              (franchise_id, anime_id, staff_id)).fetchone():
            raise StaffOperationError("Cette personne est déjà rattachée à cette œuvre.", HTTPStatus.CONFLICT)
        connection.execute("INSERT INTO franchise_staff VALUES (?, ?, ?)", (franchise_id, anime_id, staff_id))
        return _touch_and_read_dossier(connection, franchise_id)


def detach_staff(franchise_id: int, staff_id: int, anime_id: int | None = None,
                 *, path: str | Path = DEFAULT_DATABASE_PATH) -> Dossier:
    with open_database(path) as connection, transaction(connection, write=True):
        dossier = _read_dossier(connection, franchise_id)
        if dossier is None or staff_id not in {member.id for member in dossier.staff}:
            raise StaffOperationError("Personne introuvable dans ce dossier.")
        if anime_id is not None:
            _require_work(connection, franchise_id, anime_id)
            present = any(item.anime_entry_id == anime_id and item.staff_id == staff_id for item in dossier.staff_memberships)
            present = present or any(note.anime_entry_id == anime_id and (
                note.staff_id == staff_id or any(link.note_id == note.id and link.staff_id == staff_id
                                                for link in dossier.note_staff_links)) for note in dossier.notes)
            present = present or any(source.anime_entry_id == anime_id and source.staff_id == staff_id for source in dossier.sources)
            if not present:
                raise StaffOperationError("Personne absente de ce contexte.")
        scope = "" if anime_id is None else " AND anime_entry_id=?"
        context = (franchise_id,) if anime_id is None else (franchise_id, anime_id)
        connection.execute(f"DELETE FROM note_staff_links WHERE staff_id=? AND note_id IN (SELECT id FROM notes WHERE franchise_id=?{scope})",
                           (staff_id, *context))
        connection.execute(f"DELETE FROM notes WHERE staff_id=? AND category='staff' AND franchise_id=?{scope}", (staff_id, *context))
        # Préserver les autres textes et métadonnées, retirer seulement leur référence directe.
        connection.execute(f"UPDATE notes SET staff_id=NULL,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE staff_id=? AND franchise_id=?{scope}", (staff_id, *context))
        connection.execute(f"UPDATE sources SET staff_id=NULL,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE staff_id=? AND franchise_id=?{scope}", (staff_id, *context))
        connection.execute(f"DELETE FROM franchise_staff WHERE staff_id=? AND franchise_id=?{scope}", (staff_id, *context))
        prune_orphan_credits(connection)
        return _touch_and_read_dossier(connection, franchise_id)


def _touch_credit_dossiers(connection: sqlite3.Connection, anime_id: int, staff_id: int) -> None:
    connection.execute("""
        UPDATE franchises SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id IN (
            SELECT franchise_id FROM franchise_staff WHERE anime_entry_id = ? AND staff_id = ?
        )
    """, (anime_id, staff_id))


def update_credit(franchise_id: int, anime_id: int, staff_id: int, credit_id: int, credit: CreditBase,
                  *, path: str | Path = DEFAULT_DATABASE_PATH) -> Credit:
    credit = CreditBase.model_validate(credit.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        _require_member(connection, franchise_id, anime_id, staff_id)
        existing = connection.execute("""
            SELECT provider, external_reference FROM credits WHERE id = ? AND anime_entry_id = ? AND staff_id = ?
        """, (credit_id, anime_id, staff_id)).fetchone()
        if existing is None:
            raise StaffOperationError("Crédit introuvable pour cette personne et cette œuvre.")
        if (credit.provider, credit.external_reference) != (existing["provider"], existing["external_reference"]):
            raise StaffOperationError("Conserver les références du crédit existant.", HTTPStatus.CONFLICT)

        row = connection.execute("""
            UPDATE credits SET role = ?, scope = ?, episode_numbers = ?, sequence_label = ?,
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = ? RETURNING *
        """, (credit.role, credit.scope.value, json.dumps(credit.episode_numbers), credit.sequence_label, credit_id)).fetchone()
        _touch_credit_dossiers(connection, anime_id, staff_id)
        saved = dict(row)
        saved["episode_numbers"] = json.loads(saved["episode_numbers"])
        return Credit.model_validate(saved)


def write_credit(franchise_id: int, anime_id: int, staff_id: int, credit: CreditBase | None,
                 credit_id: int | None = None, *, path: str | Path = DEFAULT_DATABASE_PATH) -> Dossier:
    if credit is not None:
        credit = CreditBase.model_validate(credit.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        _require_member(connection, franchise_id, anime_id, staff_id)
        if credit is not None:
            if credit.external_reference is not None and connection.execute(
                "SELECT 1 FROM credits WHERE provider=? AND anime_entry_id=? AND external_reference=?",
                (credit.provider, anime_id, credit.external_reference),
            ).fetchone():
                raise StaffOperationError("Cette référence de crédit existe déjà.", HTTPStatus.CONFLICT)
            connection.execute("""INSERT INTO credits
                (anime_entry_id,staff_id,provider,external_reference,role,scope,episode_numbers,sequence_label)
                VALUES (?,?,?,?,?,?,?,?)""", (anime_id, staff_id, credit.provider,
                credit.external_reference, credit.role, credit.scope.value,
                json.dumps(credit.episode_numbers), credit.sequence_label))
        else:
            deleted = connection.execute(
                "DELETE FROM credits WHERE id = ? AND anime_entry_id = ? AND staff_id = ?",
                (credit_id, anime_id, staff_id),
            ).rowcount
            if not deleted:
                raise StaffOperationError("Crédit introuvable pour cette personne et cette œuvre.")
        _touch_credit_dossiers(connection, anime_id, staff_id)
        return _touch_and_read_dossier(connection, franchise_id)
