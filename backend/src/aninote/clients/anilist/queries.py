"""Requêtes GraphQL du catalogue AniList."""

_ANIME_FIELDS = """
fragment AnimeSummaryFields on Media {
    anilist_id: id
    title { romaji english native }
    format
    year: seasonYear
}
"""

SEARCH_QUERY = """
query SearchAnime($search: String!, $page: Int!, $perPage: Int!) {
    search: Page(page: $page, perPage: $perPage) {
        page_info: pageInfo { current_page: currentPage, has_next_page: hasNextPage }
        entries: media(search: $search, type: ANIME, sort: [SEARCH_MATCH]) {
            ...AnimeSummaryFields
            status
            coverImage { large }
        }
    }
}
""" + _ANIME_FIELDS

DETAIL_QUERY = """
query GetAnime($id: Int!) {
    anime: Media(id: $id, type: ANIME) {
        ...AnimeSummaryFields
        season
        status
        episodes
        coverImage { large }
        average_score: averageScore
        genres
        studios(isMain: true) { nodes { name } }
    }
}
""" + _ANIME_FIELDS

_RELATIONS_FIELDS = """
fragment AnimeRelationsFields on Media {
    ...AnimeSummaryFields
    relations {
        edges {
            relation_type: relationType(version: 3)
            entry: node { ...AnimeSummaryFields media_type: type }
        }
    }
}
""" + _ANIME_FIELDS

RELATIONS_QUERY = """
query GetAnimeRelations($id: Int!) {
    relations: Media(id: $id, type: ANIME) { ...AnimeRelationsFields }
}
""" + _RELATIONS_FIELDS

RELATIONS_BATCH_QUERY = """
query GetAnimeRelationsBatch($ids: [Int!]!, $perPage: Int!) {
    relations_batch: Page(page: 1, perPage: $perPage) {
        entries: media(id_in: $ids, type: ANIME) { ...AnimeRelationsFields }
    }
}
""" + _RELATIONS_FIELDS
VIEWER_QUERY = """
query AniNoteViewer {
  Viewer {
    id
    name
  }
}
"""

WATCHING_QUERY = """
query AniNoteWatching($userId: Int!, $page: Int!, $perPage: Int!) {
    watching: Page(page: $page, perPage: $perPage) {
        page_info: pageInfo { current_page: currentPage, has_next_page: hasNextPage }
        entries: mediaList(userId: $userId, type: ANIME, status: CURRENT, sort: [UPDATED_TIME_DESC, MEDIA_ID]) {
            progress
            anime: media {
                ...AnimeSummaryFields
                status
                episodes
                coverImage { large }
            }
        }
    }
}
""" + _ANIME_FIELDS
