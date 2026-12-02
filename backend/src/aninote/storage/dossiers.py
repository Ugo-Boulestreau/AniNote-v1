"""Création, liste et relecture des dossiers dans la base locale."""

from pathlib import Path
import json
import sqlite3

from aninote.models.dossier.dossier import Dossier, DossierAnimeOrder, DossierCreate, DossierRenameRequest, DossierSummary
from aninote.models.dossier.documentation import AnimeDocumentationStatusRequest
from aninote.models.anime.anime import AnimeEntry, AnimeEntryBase, IncludedAnimeEntry
from aninote.models.anilist import AnimeDetail
from aninote.storage.database import DEFAULT_DATABASE_PATH, open_database, transaction
from aninote.storage.staff_cleanup import prune_orphan_credits
from aninote.storage.cover_images import remove_cover_file


class DossierOrderError(ValueError):
    """L'ordre proposé ne contient pas exactement les œuvres du dossier."""


class DossierLastAnimeError(ValueError):
    """Un dossier doit conserver au moins une œuvre."""


class DossierAnimeAlreadyIncluded(ValueError):
    """L'œuvre figure déjà dans au moins un dossier."""


def create_dossier(
    draft: DossierCreate, *, path: str | Path = DEFAULT_DATABASE_PATH, reject_existing: bool = False,
) -> Dossier:
    """Enregistre la franchise et ses œuvres dans une transaction."""

    draft = DossierCreate.model_validate(draft.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        if reject_existing:
            if len(draft.anime_entries) != 1:
                raise ValueError("La vérification exige un dossier à une seule œuvre.")
            existing = connection.execute("""
                SELECT 1 FROM franchise_anime_entries AS fa
                JOIN anime_entries AS a ON a.id = fa.anime_entry_id
                WHERE a.anilist_id = ? LIMIT 1
            """, (draft.anime_entries[0].anilist_id,)).fetchone()
            if existing is not None:
                raise DossierAnimeAlreadyIncluded("L’œuvre figure déjà dans un dossier.")
        franchise_id = connection.execute("""
            INSERT INTO franchises (name, root_anilist_id, default_cover_image)
            VALUES (?, ?, ?) RETURNING id
        """, (
            draft.name, draft.root_anilist_id,
            str(draft.default_cover_image) if draft.default_cover_image else None,
        )).fetchone()["id"]
        _save_anime_entries(connection, franchise_id, draft)

        dossier = _read_dossier(connection, franchise_id)
        if dossier is None:
            raise RuntimeError("La franchise créée est introuvable dans la transaction.")
        return dossier


def list_dossiers(*, path: str | Path = DEFAULT_DATABASE_PATH) -> list[DossierSummary]:
    """Liste les résumés, du dossier le plus récemment modifié au plus ancien."""

    with open_database(path) as connection, transaction(connection):
        rows = connection.execute("""
            SELECT f.*, COUNT(fa.anime_entry_id) AS anime_entry_count,
                json_group_array(a.anilist_id) AS anime_anilist_ids,
                json_group_array(json_object(
                    'status', json_extract(a.details, '$.status'),
                    'season', json_extract(a.details, '$.season'),
                    'year', json_extract(a.details, '$.year')
                )) AS broadcasts,
                json_group_array(fa.documentation_status) AS documentation_statuses
            FROM franchises AS f
            JOIN franchise_anime_entries AS fa ON fa.franchise_id = f.id
            JOIN anime_entries AS a ON a.id = fa.anime_entry_id
            GROUP BY f.id
            ORDER BY f.updated_at DESC, f.id DESC
        """)
        summaries = []
        for row in rows:
            franchise = dict(row)
            count = franchise.pop("anime_entry_count")
            anime_anilist_ids = json.loads(franchise.pop("anime_anilist_ids"))
            broadcasts = json.loads(franchise.pop("broadcasts"))
            documentation_statuses = json.loads(franchise.pop("documentation_statuses"))
            summaries.append(DossierSummary.model_validate({
                "franchise": franchise, "anime_entry_count": count, "anime_anilist_ids": anime_anilist_ids,
                "broadcasts": broadcasts,
                "documentation_statuses": documentation_statuses,
            }))
        return summaries


def get_dossier(
    franchise_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH
) -> Dossier | None:
    """Relit un dossier par son identifiant local de franchise."""

    with open_database(path) as connection, transaction(connection):
        return _read_dossier(connection, franchise_id)


def touch_dossier(connection: sqlite3.Connection, franchise_id: int) -> None:
    """Actualise la date du dossier dans la transaction de l'appelant."""
    connection.execute("""
        UPDATE franchises SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?
    """, (franchise_id,))


def _read_anime_entry(connection: sqlite3.Connection, franchise_id: int, anime_id: int) -> AnimeEntry | None:
    row = connection.execute("""
        SELECT a.* FROM anime_entries AS a
        JOIN franchise_anime_entries AS f ON f.anime_entry_id = a.id
        WHERE f.franchise_id = ? AND a.id = ?
    """, (franchise_id, anime_id)).fetchone()
    return AnimeEntry.model_validate(dict(row)) if row is not None else None


def get_anime_entry(
    franchise_id: int, anime_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> AnimeEntry | None:
    with open_database(path) as connection, transaction(connection):
        return _read_anime_entry(connection, franchise_id, anime_id)


def save_anime_details(
    franchise_id: int, anime_id: int, details: AnimeDetail, *, refresh: bool = False, path: str | Path = DEFAULT_DATABASE_PATH,
) -> AnimeEntry | None:
    """Conserve la première fiche, ou remplace ses seules métadonnées sur demande."""
    details = AnimeDetail.model_validate(details.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        entry = _read_anime_entry(connection, franchise_id, anime_id)
        if entry is None:
            return None
        if details.anilist_id != entry.anilist_id:
            raise ValueError("Les détails doivent correspondre à l’œuvre enregistrée.")
        if entry.details is None or refresh:
            connection.execute("UPDATE anime_entries SET details = ? WHERE id = ? AND (details IS NULL OR ?)",
                               (details.model_dump_json(), anime_id, refresh))
            if details.cover_image is not None:
                connection.execute("""
                    UPDATE franchises SET default_cover_image = ?
                    WHERE id = ? AND root_anilist_id = ?
                """, (str(details.cover_image), franchise_id, entry.anilist_id))
            return _read_anime_entry(connection, franchise_id, anime_id)
        return entry


def set_anime_documentation_status(
    franchise_id: int, anime_id: int, request: AnimeDocumentationStatusRequest, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> IncludedAnimeEntry | None:
    request = AnimeDocumentationStatusRequest.model_validate(request.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        changed = connection.execute("""
            UPDATE franchise_anime_entries SET documentation_status = ?
            WHERE franchise_id = ? AND anime_entry_id = ? AND documentation_status <> ?
        """, (request.documentation_status, franchise_id, anime_id, request.documentation_status)).rowcount
        row = connection.execute("""
            SELECT a.*, f.position, f.documentation_status FROM anime_entries AS a
            JOIN franchise_anime_entries AS f ON f.anime_entry_id = a.id
            WHERE f.franchise_id = ? AND a.id = ?
        """, (franchise_id, anime_id)).fetchone()
        if row is None:
            return None
        if changed:
            touch_dossier(connection, franchise_id)
        entry = dict(row)
        position = entry.pop("position")
        documentation_status = entry.pop("documentation_status")
        return IncludedAnimeEntry.model_validate({"anime_entry": entry, "position": position,
                                                  "documentation_status": documentation_status})


def rename_dossier(
    franchise_id: int, request: DossierRenameRequest, *, path: str | Path = DEFAULT_DATABASE_PATH
) -> Dossier | None:
    request = DossierRenameRequest.model_validate(request.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        connection.execute("""
            UPDATE franchises SET name = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = ? AND name <> ?
        """, (request.name, franchise_id, request.name))
        return _read_dossier(connection, franchise_id)


def set_dossier_cover(
    franchise_id: int, cover: str | None, *, path: str | Path = DEFAULT_DATABASE_PATH
) -> Dossier | None:
    with open_database(path) as connection, transaction(connection, write=True):
        previous = connection.execute("SELECT cover_image FROM franchises WHERE id = ?", (franchise_id,)).fetchone()
        if previous is None:
            return None
        connection.execute("""
            UPDATE franchises SET cover_image = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?
        """, (cover, franchise_id))
        dossier = _read_dossier(connection, franchise_id)
        if dossier is None:
            raise RuntimeError("Le dossier modifié est introuvable.")
    if previous["cover_image"] != cover:
        remove_cover_file(previous["cover_image"], franchise_id, path)
    return dossier


def delete_dossier(franchise_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH) -> bool:
    """Supprime le dossier, ses œuvres inutilisées et les crédits sans rattachement."""
    with open_database(path) as connection, transaction(connection, write=True):
        previous = connection.execute("SELECT cover_image FROM franchises WHERE id = ?", (franchise_id,)).fetchone()
        if previous is None:
            return False
        unused_entries = connection.execute("""
            SELECT current.anime_entry_id FROM franchise_anime_entries AS current
            WHERE current.franchise_id = ? AND NOT EXISTS (
                SELECT 1 FROM franchise_anime_entries AS other
                WHERE other.anime_entry_id = current.anime_entry_id AND other.franchise_id <> ?
            )
        """, (franchise_id, franchise_id)).fetchall()

        # Respecter les clés étrangères : associations, notes, sources, rattachements.
        connection.execute("""
            DELETE FROM note_staff_links WHERE note_id IN (
                SELECT id FROM notes WHERE franchise_id = ?
            )
        """, (franchise_id,))
        connection.execute("DELETE FROM notes WHERE franchise_id = ?", (franchise_id,))
        connection.execute("DELETE FROM sources WHERE franchise_id = ?", (franchise_id,))
        connection.execute("DELETE FROM franchise_staff WHERE franchise_id = ?", (franchise_id,))
        connection.execute("DELETE FROM franchise_anime_entries WHERE franchise_id = ?", (franchise_id,))
        # Nettoyer seulement les œuvres de ce dossier devenues inutilisées.
        entry_ids = [(row["anime_entry_id"],) for row in unused_entries]
        connection.executemany("DELETE FROM credits WHERE anime_entry_id = ?", entry_ids)
        prune_orphan_credits(connection)
        connection.executemany("DELETE FROM anime_entries WHERE id = ?", entry_ids)
        connection.execute("DELETE FROM franchises WHERE id = ?", (franchise_id,))
    remove_cover_file(previous["cover_image"], franchise_id, path)
    return True


def reorder_anime_entries(
    franchise_id: int, order: DossierAnimeOrder, *, path: str | Path = DEFAULT_DATABASE_PATH
) -> Dossier | None:
    order = DossierAnimeOrder.model_validate(order.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        dossier = _read_dossier(connection, franchise_id)
        if dossier is None:
            return None
        current_ids = [item.anime_entry.id for item in dossier.anime_entries]
        if set(order.anime_entry_ids) != set(current_ids):
            raise DossierOrderError("L'ordre doit contenir toutes les œuvres du dossier, sans ajout ni retrait.")
        if order.anime_entry_ids == current_ids:
            return dossier

        # Libérer les positions finales sans supprimer les liens référencés par le staff.
        offset = max(item.position for item in dossier.anime_entries) + 1
        for position, anime_id in enumerate(order.anime_entry_ids):
            connection.execute("""
                UPDATE franchise_anime_entries SET position = ?
                WHERE franchise_id = ? AND anime_entry_id = ?
            """, (offset + position, franchise_id, anime_id))
        for position, anime_id in enumerate(order.anime_entry_ids):
            connection.execute("""
                UPDATE franchise_anime_entries SET position = ?
                WHERE franchise_id = ? AND anime_entry_id = ?
            """, (position, franchise_id, anime_id))
        touch_dossier(connection, franchise_id)
        reordered = _read_dossier(connection, franchise_id)
        if reordered is None:
            raise RuntimeError("Le dossier réordonné est introuvable dans la transaction.")
        return reordered


def remove_anime_entry(
    franchise_id: int, anime_id: int, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Dossier | None:
    """Retire une œuvre et son contenu local, en préservant les données partagées."""
    with open_database(path) as connection, transaction(connection, write=True):
        dossier = _read_dossier(connection, franchise_id)
        if dossier is None or not any(item.anime_entry.id == anime_id for item in dossier.anime_entries):
            return None
        if len(dossier.anime_entries) == 1:
            raise DossierLastAnimeError("Le dossier doit garder au moins une œuvre. Supprimez le dossier pour tout retirer.")
        # Supprimer les références avant leurs cibles, sans toucher aux autres contextes.
        note_ids = """
            SELECT id FROM notes WHERE franchise_id = ? AND (anime_entry_id = ? OR source_id IN (
                SELECT id FROM sources WHERE franchise_id = ? AND anime_entry_id = ?
            ))
        """
        context = (franchise_id, anime_id, franchise_id, anime_id)
        connection.execute(f"DELETE FROM note_staff_links WHERE note_id IN ({note_ids})", context)
        connection.execute(f"DELETE FROM notes WHERE id IN ({note_ids})", context)
        connection.execute("DELETE FROM sources WHERE franchise_id = ? AND anime_entry_id = ?", (franchise_id, anime_id))
        connection.execute("DELETE FROM franchise_staff WHERE franchise_id = ? AND anime_entry_id = ?", (franchise_id, anime_id))
        prune_orphan_credits(connection)
        connection.execute("DELETE FROM franchise_anime_entries WHERE franchise_id = ? AND anime_entry_id = ?", (franchise_id, anime_id))
        used_elsewhere = connection.execute(
            "SELECT 1 FROM franchise_anime_entries WHERE anime_entry_id = ?", (anime_id,),
        ).fetchone()
        if used_elsewhere is None:
            connection.execute("DELETE FROM credits WHERE anime_entry_id = ?", (anime_id,))
            connection.execute("DELETE FROM anime_entries WHERE id = ?", (anime_id,))
        remaining = [item for item in dossier.anime_entries if item.anime_entry.id != anime_id]
        # Réduire les positions dans l’ordre croissant ne crée aucune collision.
        for position, item in enumerate(remaining):
            connection.execute("""
                UPDATE franchise_anime_entries SET position = ? WHERE franchise_id = ? AND anime_entry_id = ?
            """, (position, franchise_id, item.anime_entry.id))
        touch_dossier(connection, franchise_id)
        saved = _read_dossier(connection, franchise_id)
        if saved is None:
            raise RuntimeError("Le dossier modifié est introuvable dans la transaction.")
        return saved


def add_anime_entry(
    franchise_id: int, entry: AnimeEntryBase, *, path: str | Path = DEFAULT_DATABASE_PATH,
) -> Dossier | None:
    """Rattache une œuvre en dernier, sans dupliquer un rattachement existant."""
    entry = AnimeEntryBase.model_validate(entry.model_dump())
    with open_database(path) as connection, transaction(connection, write=True):
        dossier = _read_dossier(connection, franchise_id)
        if dossier is None:
            return None
        if any(item.anime_entry.anilist_id == entry.anilist_id for item in dossier.anime_entries):
            return dossier
        anime_id = _save_anime_entry(connection, entry)
        position = max(item.position for item in dossier.anime_entries) + 1
        connection.execute("""
            INSERT INTO franchise_anime_entries (franchise_id, anime_entry_id, position)
            VALUES (?, ?, ?)
        """, (franchise_id, anime_id, position))
        touch_dossier(connection, franchise_id)
        saved = _read_dossier(connection, franchise_id)
        if saved is None:
            raise RuntimeError("Le dossier modifié est introuvable dans la transaction.")
        return saved


def _save_anime_entry(connection: sqlite3.Connection, entry: AnimeEntryBase) -> int:
    row = connection.execute(
        "SELECT id FROM anime_entries WHERE anilist_id = ?", (entry.anilist_id,)
    ).fetchone()
    if row is None:
        row = connection.execute("""
            INSERT INTO anime_entries (anilist_id, title, format)
            VALUES (?, ?, ?) RETURNING id
        """, (entry.anilist_id, entry.title, entry.format)).fetchone()
    return row["id"]


def _save_anime_entries(
    connection: sqlite3.Connection, franchise_id: int, draft: DossierCreate
) -> None:
    for position, entry in enumerate(draft.anime_entries):
        anime_id = _save_anime_entry(connection, entry)
        connection.execute("""
            INSERT INTO franchise_anime_entries (franchise_id, anime_entry_id, position)
            VALUES (?, ?, ?)
        """, (franchise_id, anime_id, position))


def _read_dossier(connection: sqlite3.Connection, franchise_id: int) -> Dossier | None:
    franchise = connection.execute(
        "SELECT * FROM franchises WHERE id = ?", (franchise_id,)
    ).fetchone()
    if franchise is None:
        return None

    anime_entries = []
    for row in connection.execute("""
        SELECT a.*, f.position, f.documentation_status
        FROM franchise_anime_entries AS f
        JOIN anime_entries AS a ON a.id = f.anime_entry_id
        WHERE f.franchise_id = ? ORDER BY f.position
    """, (franchise_id,)):
        entry = dict(row)
        position = entry.pop("position")
        documentation_status = entry.pop("documentation_status")
        anime_entries.append({"anime_entry": entry, "position": position, "documentation_status": documentation_status})

    staff_memberships = connection.execute("""
        SELECT s.anime_entry_id, s.staff_id FROM franchise_staff AS s
        JOIN franchise_anime_entries AS f
            ON f.franchise_id = s.franchise_id AND f.anime_entry_id = s.anime_entry_id
        WHERE s.franchise_id = ? ORDER BY f.position, s.staff_id
    """, (franchise_id,))
    credits = []
    for row in connection.execute("""
        SELECT c.* FROM credits AS c
        JOIN franchise_staff AS s ON s.anime_entry_id = c.anime_entry_id AND s.staff_id = c.staff_id
        JOIN franchise_anime_entries AS f
            ON f.franchise_id = s.franchise_id AND f.anime_entry_id = s.anime_entry_id
        WHERE s.franchise_id = ? ORDER BY f.position, c.id
    """, (franchise_id,)):
        credit = dict(row)
        credit["episode_numbers"] = json.loads(credit["episode_numbers"])
        credits.append(credit)
    sources = connection.execute(
        "SELECT * FROM sources WHERE franchise_id = ? ORDER BY created_at DESC, id DESC", (franchise_id,)
    )
    notes = connection.execute(
        "SELECT * FROM notes WHERE franchise_id = ? ORDER BY id", (franchise_id,)
    )
    note_staff_links = connection.execute("""
        SELECT l.* FROM note_staff_links AS l
        JOIN notes AS n ON n.id = l.note_id
        WHERE n.franchise_id = ? ORDER BY l.note_id, l.staff_id
    """, (franchise_id,))
    staff = connection.execute("""
        SELECT * FROM staff WHERE id IN (
            SELECT staff_id FROM franchise_staff WHERE franchise_id = ?
            UNION SELECT staff_id FROM notes WHERE franchise_id = ?
            UNION SELECT staff_id FROM sources WHERE franchise_id = ?
            UNION SELECT l.staff_id FROM note_staff_links AS l
            JOIN notes AS n ON n.id = l.note_id WHERE n.franchise_id = ?
        ) ORDER BY id
    """, (franchise_id, franchise_id, franchise_id, franchise_id))

    return Dossier.model_validate({
        "franchise": dict(franchise),
        "anime_entries": anime_entries,
        "staff": [dict(row) for row in staff],
        "staff_memberships": [dict(row) for row in staff_memberships],
        "credits": credits,
        "sources": [dict(row) for row in sources],
        "notes": [dict(row) for row in notes],
        "note_staff_links": [dict(row) for row in note_staff_links],
    })
