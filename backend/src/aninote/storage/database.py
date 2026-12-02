"""Connexions SQLite et initialisation du schéma local."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from importlib.resources import files
from pathlib import Path
import sqlite3


DEFAULT_DATABASE_PATH = Path("data/aninote.sqlite3")
SCHEMA_VERSION = 18


class DatabaseSchemaError(RuntimeError):
    """Le fichier ne peut pas être ouvert avec le schéma actuel d'AniNote."""


@contextmanager
def transaction(
    connection: sqlite3.Connection, *, write: bool = False
) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def _needs_initialization(connection: sqlite3.Connection) -> bool:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == SCHEMA_VERSION:
        return False
    if version == 0:
        return True
    raise DatabaseSchemaError(f"Version du schéma {version} inconnue. Version attendue : {SCHEMA_VERSION}.")


def _initialize(connection: sqlite3.Connection) -> None:
    if not _needs_initialization(connection):
        return

    with transaction(connection, write=True):
        # Une autre connexion a pu initialiser le fichier avant l'obtention du verrou.
        if not _needs_initialization(connection):
            return
        existing_object = connection.execute("""
            SELECT 1 FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' LIMIT 1
        """).fetchone()
        if existing_object is not None:
            raise DatabaseSchemaError("La base contient déjà un schéma sans version AniNote.")

        schema = files("aninote.storage").joinpath("schema.sql").read_text(encoding="utf-8")
        connection.executescript(schema)


@contextmanager
def open_database(
    path: str | Path = DEFAULT_DATABASE_PATH,
) -> Iterator[sqlite3.Connection]:
    """Ouvre et initialise le fichier à la première opération de stockage."""

    database_path = Path(path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    # La couche de stockage délimite elle-même les transactions en SQL.
    with closing(sqlite3.connect(database_path, autocommit=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        _initialize(connection)
        yield connection
