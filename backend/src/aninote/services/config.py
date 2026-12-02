"""Configuration des services métier d’AniNote."""


class AnimeExplorationConfig:
    """Paramètres du parcours des relations entre anime."""

    MAX_ENTRIES = 40
    MAX_HTTP_ATTEMPTS = 10
    DEFAULT_EXCLUDED_RELATION_TYPES = frozenset({"CHARACTER"})
    FOLLOWED_RELATION_TYPES = frozenset({"PREQUEL", "SEQUEL"})


class SourcePreviewConfig:
    TIMEOUT = 10
    MAX_BYTES = 512 * 1024
    MAX_REDIRECTS = 3
    CACHE_TTL = 2 * 60 * 60
    ERROR_TTL = 60
    CACHE_CAPACITY = 128

    OEMBED_ENDPOINTS = {
        "youtube.com": "https://www.youtube.com/oembed",
        "www.youtube.com": "https://www.youtube.com/oembed",
        "m.youtube.com": "https://www.youtube.com/oembed",
        "youtu.be": "https://www.youtube.com/oembed",
    }
