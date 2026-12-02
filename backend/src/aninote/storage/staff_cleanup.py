"""Nettoyage des crédits sans rattachement, dans la transaction appelante."""

import sqlite3


def prune_orphan_credits(connection: sqlite3.Connection) -> None:
    connection.execute("""
        DELETE FROM credits WHERE NOT EXISTS (
            SELECT 1 FROM franchise_staff AS membership
            WHERE membership.staff_id = credits.staff_id
              AND membership.anime_entry_id = credits.anime_entry_id
        )
    """)
