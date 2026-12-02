-- Schéma initial, exécuté dans la transaction d'initialisation de database.py.

CREATE TABLE franchises (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    -- Identifiant AniList de l'entrée qui a servi à découvrir la franchise.
    root_anilist_id INTEGER CHECK (root_anilist_id > 0),
    default_cover_image TEXT CHECK (default_cover_image IS NULL OR length(trim(default_cover_image)) > 0),
    cover_image TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

CREATE TABLE anime_entries (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    anilist_id INTEGER NOT NULL UNIQUE CHECK (anilist_id > 0),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    format TEXT CHECK (format IS NULL OR length(trim(format)) > 0),
    details TEXT CHECK (details IS NULL OR CASE WHEN json_valid(details) THEN json_type(details) = 'object' ELSE 0 END)
) STRICT;

CREATE TABLE franchise_anime_entries (
    franchise_id INTEGER NOT NULL REFERENCES franchises(id),
    anime_entry_id INTEGER NOT NULL REFERENCES anime_entries(id),
    position INTEGER NOT NULL CHECK (position >= 0),
    documentation_status TEXT NOT NULL DEFAULT 'todo' CHECK (documentation_status IN ('todo', 'in_progress', 'documented')),
    PRIMARY KEY (franchise_id, anime_entry_id),
    UNIQUE (franchise_id, position)
) STRICT;

CREATE TABLE staff (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    anilist_id INTEGER UNIQUE CHECK (anilist_id > 0)
) STRICT;

-- Le rattachement est propre au dossier, indépendamment des crédits partagés.
CREATE TABLE franchise_staff (
    franchise_id INTEGER NOT NULL,
    anime_entry_id INTEGER NOT NULL,
    staff_id INTEGER NOT NULL REFERENCES staff(id),
    PRIMARY KEY (franchise_id, anime_entry_id, staff_id),
    FOREIGN KEY (franchise_id, anime_entry_id)
        REFERENCES franchise_anime_entries(franchise_id, anime_entry_id)
) STRICT;

CREATE TABLE credits (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    anime_entry_id INTEGER NOT NULL REFERENCES anime_entries(id),
    staff_id INTEGER NOT NULL REFERENCES staff(id),
    provider TEXT CHECK (provider IS NULL OR length(trim(provider)) > 0),
    external_reference TEXT CHECK (
        external_reference IS NULL
        OR (provider IS NOT NULL AND length(trim(external_reference)) > 0)
    ),
    role TEXT CHECK (role IS NULL OR length(trim(role)) > 0),
    scope TEXT NOT NULL DEFAULT 'anime' CHECK (scope IN ('anime', 'episodes', 'sequence')),
    episode_numbers TEXT NOT NULL DEFAULT '[]' CHECK (
        CASE WHEN json_valid(episode_numbers)
            THEN json_type(episode_numbers) = 'array'
            ELSE 0
        END
    ),
    sequence_label TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (
        (scope = 'sequence' AND sequence_label IS NOT NULL AND length(trim(sequence_label)) > 0)
        OR (scope <> 'sequence' AND sequence_label IS NULL)
    )
) STRICT;

-- Une référence fournie par une API identifie ici un crédit dans une œuvre.
-- Les règles de rapprochement entre API seront définies avec l'API choisie.
CREATE UNIQUE INDEX credits_api_reference
ON credits(provider, anime_entry_id, external_reference)
WHERE external_reference IS NOT NULL;

CREATE TABLE sources (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    franchise_id INTEGER REFERENCES franchises(id),
    anime_entry_id INTEGER,
    staff_id INTEGER REFERENCES staff(id),
    url TEXT NOT NULL CHECK (url GLOB 'http://?*' OR url GLOB 'https://?*'),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    preview TEXT CHECK (preview IS NULL OR CASE WHEN json_valid(preview) THEN json_type(preview) = 'object' ELSE 0 END),
    source_theme TEXT CHECK (source_theme IS NULL OR length(trim(source_theme)) > 0),
    platform TEXT NOT NULL DEFAULT 'other' CHECK (
        platform IN ('x', 'sakugablog', 'youtube', 'other')
    ),
    category TEXT NOT NULL DEFAULT 'unclassified' CHECK (
        category IN ('unclassified', 'social_post', 'article', 'interview', 'video')
    ),
    published_on TEXT CHECK (
        published_on IS NULL OR (
            published_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
            AND date(published_on, '+0 days') IS NOT NULL
            AND date(published_on, '+0 days') = published_on
        )
    ),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    CHECK (anime_entry_id IS NULL OR franchise_id IS NOT NULL),
    UNIQUE (franchise_id, id),
    FOREIGN KEY (franchise_id, anime_entry_id)
        REFERENCES franchise_anime_entries(franchise_id, anime_entry_id)
) STRICT;

CREATE TABLE notes (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    franchise_id INTEGER NOT NULL REFERENCES franchises(id),
    anime_entry_id INTEGER,
    staff_id INTEGER REFERENCES staff(id),
    source_id INTEGER,
    category TEXT NOT NULL CHECK (
        category IN ('staff', 'animation', 'interview', 'misc')
    ),
    title TEXT CHECK (title IS NULL OR length(trim(title)) > 0),
    content TEXT NOT NULL CHECK (
        CASE WHEN json_valid(content) THEN
            json_type(content) = 'object'
            AND json_extract(content, '$.type') IS 'doc'
            AND json_type(content, '$.content') IS 'array'
        ELSE 0 END
    ),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (category <> 'staff' OR (anime_entry_id IS NOT NULL AND staff_id IS NOT NULL)),
    FOREIGN KEY (franchise_id, anime_entry_id)
        REFERENCES franchise_anime_entries(franchise_id, anime_entry_id),
    FOREIGN KEY (franchise_id, source_id) REFERENCES sources(franchise_id, id)
) STRICT;

-- Les autres catégories peuvent contenir plusieurs notes sur le même sujet.
CREATE UNIQUE INDEX notes_unique_staff_context
ON notes(franchise_id, anime_entry_id, staff_id)
WHERE category = 'staff';

-- Le dossier et l'œuvre proviennent de la note : aucune copie de leur contexte.
-- L'API vérifie aussi qu'il s'agit d'une note documentaire.
CREATE TABLE note_staff_links (
    note_id INTEGER NOT NULL REFERENCES notes(id),
    staff_id INTEGER NOT NULL REFERENCES staff(id),
    PRIMARY KEY (note_id, staff_id)
) STRICT;

-- Les suppressions référencées sont refusées : aucune cascade sur les notes.
-- Dossier vérifie le minimum d'une œuvre avant la validation de la transaction.
CREATE TABLE staff_notes (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    staff_id INTEGER NOT NULL REFERENCES staff(id),
    category TEXT NOT NULL CHECK (category IN ('staff', 'animation', 'interview', 'misc')),
    title TEXT CHECK (title IS NULL OR length(trim(title)) > 0),
    content TEXT NOT NULL CHECK (
        CASE WHEN json_valid(content) THEN
            json_type(content) = 'object'
            AND json_extract(content, '$.type') IS 'doc'
            AND json_type(content, '$.content') IS 'array'
        ELSE 0 END
    ),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

CREATE INDEX staff_notes_by_staff ON staff_notes(staff_id, created_at DESC, id DESC);

-- Identifiants de captures déjà importées, conservés même si la source est ensuite supprimée.
CREATE TABLE capture_import_receipts (
    capture_id TEXT PRIMARY KEY NOT NULL CHECK (length(capture_id) = 36),
    franchise_id INTEGER NOT NULL CHECK (franchise_id > 0),
    source_id INTEGER NOT NULL CHECK (source_id > 0),
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

PRAGMA user_version = 18;
