"""Cache SQLite temporaire et plafonné des métadonnées AniList."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from time import time


DEFAULT_CACHE_PATH = Path("data/anilist-cache.sqlite3")
CACHE_CAPACITY = 256


class AniListCache:
    def __init__(self, path: Path = DEFAULT_CACHE_PATH) -> None:
        self._path = path

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._path, timeout=1)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS cached_responses (
                    cache_key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    saved_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                ) STRICT
            """)
            yield connection

    def get(self, key: str) -> str | None:
        with self._open() as connection:
            row = connection.execute("""
                SELECT payload FROM cached_responses WHERE cache_key = ? AND expires_at > ?
            """, (key, time())).fetchone()
            return row[0] if row is not None else None

    def put(self, key: str, payload: str, ttl: int) -> None:
        with self._open() as connection:
            now = time()
            connection.execute("DELETE FROM cached_responses WHERE expires_at <= ?", (now,))
            connection.execute("""
                INSERT INTO cached_responses (cache_key, payload, saved_at, expires_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (cache_key) DO UPDATE SET
                    payload = excluded.payload, saved_at = excluded.saved_at, expires_at = excluded.expires_at
            """, (key, payload, now, now + ttl))
            connection.execute("""
                DELETE FROM cached_responses WHERE cache_key IN (
                    SELECT cache_key FROM cached_responses
                    ORDER BY saved_at DESC, cache_key DESC LIMIT -1 OFFSET ?
                )
            """, (CACHE_CAPACITY,))
