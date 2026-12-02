import type { components } from "@/lib/api/schema";

const statusLabels: Record<string, string> = {
  FINISHED: "Terminé",
  RELEASING: "En cours de diffusion",
  NOT_YET_RELEASED: "À venir",
  CANCELLED: "Annulé",
  HIATUS: "En pause",
};

export function animeStatusLabel(status: string | null | undefined) {
  return status ? statusLabels[status] ?? status : "—";
}

export function animeTitle(title: components["schemas"]["AnimeTitle"] | null) {
  return title?.romaji || title?.english || title?.native || "Titre inconnu";
}

export function keyframeUrlSuggestion(name: string | null | undefined) {
  name = name?.trim();
  if (!name) return null;
  // Heuristique locale : le slug réel de Keyframe peut être différent.
  const slug = name.normalize("NFKC").toLowerCase().replace(/[’‘]/g, "'")
    .replace(/[^\p{L}\p{N}\s!'()-]/gu, " ").replace(/[\s-]+/g, "-").replace(/^-|-$/g, "");
  return slug ? `https://keyframe-staff-list.com/staff/${encodeURIComponent(slug)}` : null;
}
