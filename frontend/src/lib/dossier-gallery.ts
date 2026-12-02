import type { components } from "@/lib/api/schema";

type DossierSummary = components["schemas"]["DossierSummary"];
type Broadcast = components["schemas"]["AnimeBroadcastSummary"];

export const galleryGroups = [
  { id: "documentation", label: "En cours de documentation" },
  { id: "ongoing", label: "En cours de diffusion" },
  { id: "other", label: null },
] as const;

const seasons = [
  { id: "WINTER", label: "Hiver" },
  { id: "SPRING", label: "Printemps" },
  { id: "SUMMER", label: "Été" },
  { id: "FALL", label: "Automne" },
];

export function dossierBroadcastGroup(broadcasts: Broadcast[]) {
  return broadcasts.some((anime) => anime.status === "RELEASING") ? "ongoing" : "other";
}

export function dossierGalleryGroup(dossier: DossierSummary) {
  return dossierDocumentationStatus(dossier.documentation_statuses) === "in_progress"
    ? "documentation" : dossierBroadcastGroup(dossier.broadcasts);
}

export function dossierDocumentationStatus(statuses: components["schemas"]["DocumentationStatus"][]) {
  if (statuses.includes("in_progress")) return "in_progress";
  return statuses.length > 0 && statuses.every((status) => status === "documented") ? "documented" : "todo";
}

function seasonKey(anime: Broadcast) {
  return anime.year != null && seasons.some((season) => season.id === anime.season)
    ? `${anime.year}-${anime.season}` : null;
}

export function gallerySeasonOptions(dossiers: DossierSummary[]) {
  const options = new Map<string, { value: string; label: string; order: number }>();
  for (const dossier of dossiers) for (const anime of dossier.broadcasts) {
    const value = seasonKey(anime);
    if (!value || anime.year == null) continue;
    const index = seasons.findIndex((season) => season.id === anime.season);
    const selected = seasons[index];
    if (!selected) continue;
    options.set(value, { value, label: `${selected.label} ${anime.year}`, order: anime.year * 4 + index });
  }
  return [...options.values()].sort((a, b) => b.order - a.order);
}

export function filterDossiersBySeason(dossiers: DossierSummary[], season: string) {
  return dossiers.filter((dossier) => season === "all"
    || dossier.broadcasts.some((anime) => season === "unknown"
      ? seasonKey(anime) == null : seasonKey(anime) === season));
}
