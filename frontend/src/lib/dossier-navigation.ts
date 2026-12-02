import type { components } from "./api/schema";

type Dossier = components["schemas"]["Dossier"];

export function readContextId(value: string | string[] | undefined): number | undefined {
  if (typeof value !== "string" || !/^\d+$/.test(value)) return undefined;
  const id = Number(value);
  return Number.isSafeInteger(id) && id > 0 ? id : undefined;
}

export function dossierContextHref(franchiseId: number, animeId?: number | null, sourceId?: number) {
  const query = new URLSearchParams();
  if (animeId != null) query.set("anime", String(animeId));
  if (sourceId != null) query.set("source", String(sourceId));
  return `/dossiers/${franchiseId}${query.size ? `?${query}` : ""}${sourceId != null ? `#source-${sourceId}` : ""}`;
}

export function resolveDossierContext(dossier: Dossier, animeId?: number, sourceId?: number) {
  // La source fait autorité sur son contexte ; ignorer les identifiants étrangers.
  const source = dossier.sources?.find((item) => item.id === sourceId);
  const requestedAnime = source ? source.anime_entry_id : animeId;
  const anime = dossier.anime_entries.find((item) => item.anime_entry.id === requestedAnime);
  return {
    animeId: anime?.anime_entry.id ?? dossier.anime_entries[0]?.anime_entry.id,
    generalOpen: source != null && source.anime_entry_id == null,
    sourceId: source?.id,
  };
}
