"""Parcours des préquelles et suites, avec collecte de leurs relations directes."""

from collections.abc import Set
from itertools import batched

from aninote.clients.anilist import config as anilist_config
from aninote.clients.anilist.client import AniListClient, RequestBudget
from aninote.clients.anilist.errors import AniListError, RequestBudgetExhausted
from aninote.models.anime.anime_exploration import AnimeExploration, ExplorationLink, ExplorationReason, ExploredAnime
from aninote.models.anilist import AnimeRelation
from aninote.services.config import AnimeExplorationConfig


async def explore_relations(
    client: AniListClient, anilist_id: int, *,
    excluded_relation_types: Set[str] = AnimeExplorationConfig.DEFAULT_EXCLUDED_RELATION_TYPES,
) -> AnimeExploration:
    budget = RequestBudget(limit=AnimeExplorationConfig.MAX_HTTP_ATTEMPTS)
    try:
        root = await client.relations(anilist_id, budget=budget)
    except AniListError as error:
        error.http_attempts = budget.attempts
        raise
    entries = {root.anilist_id: ExploredAnime(**root.model_dump(exclude={"relations"}), depth=0)}
    links: list[ExplorationLink] = []
    unexplored_ids: list[int] = []
    reasons: set[ExplorationReason] = set()
    adjacent_relations: list[tuple[int, AnimeRelation]] = []
    pages = [root]

    def record_relation(source_id: int, relation: AnimeRelation) -> bool:
        entry = relation.entry
        is_new = entry.anilist_id not in entries
        if is_new:
            if len(entries) == AnimeExplorationConfig.MAX_ENTRIES:
                reasons.add("entry_limit")
                return False
            entries[entry.anilist_id] = ExploredAnime(**entry.model_dump(), depth=entries[source_id].depth + 1)
        links.append(ExplorationLink(source_id=source_id, target_id=entry.anilist_id, relation_type=relation.relation_type))
        return is_new

    while pages:
        next_ids: list[int] = []
        for page in pages:
            for relation in page.relations:
                if relation.relation_type in excluded_relation_types:
                    continue
                if relation.relation_type not in AnimeExplorationConfig.FOLLOWED_RELATION_TYPES:
                    adjacent_relations.append((page.anilist_id, relation))
                elif record_relation(page.anilist_id, relation):
                    next_ids.append(relation.entry.anilist_id)

        pages = []
        for ids in batched(next_ids, anilist_config.RELATIONS_BATCH_SIZE):
            batch = await client.relations_batch(ids, budget=budget)
            pages.extend(batch.entries[anime_id] for anime_id in ids if anime_id in batch.entries)
            missing = [anime_id for anime_id in ids if anime_id not in batch.entries]
            if missing:
                unexplored_ids.extend(missing)
                reasons.add("request_limit" if isinstance(batch.error, RequestBudgetExhausted) else "unavailable_relations")

    # Réserver en priorité les places aux préquelles et suites.
    for source_id, relation in adjacent_relations:
        record_relation(source_id, relation)

    return AnimeExploration(
        root_id=root.anilist_id,
        entries=list(entries.values()),
        links=links,
        http_attempts=budget.attempts,
        excluded_relation_types=sorted(excluded_relation_types),
        unexplored_ids=unexplored_ids,
        partial_reasons=sorted(reasons),
    )
