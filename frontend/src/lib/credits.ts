import type { components } from "./api/schema";

export type Credit = components["schemas"]["Credit"];
export type CreditScope = components["schemas"]["CreditScope"];

export const roleSuggestions = [
  "Director",
  "Storyboard",
  "Storyboard + Episode Director",
  "Episode Director",
  "KA",
  "Art Director",
  "DOP",
  "AniP",
  "co-Storyboard",
  "AD",
  "Assistant Director",
  "Music"
];
export const scopeLabels: Record<CreditScope, string> = { anime: "Œuvre entière", episodes: "Épisodes", sequence: "Séquence" };

const rolePriorities = new Map(roleSuggestions.map((role, index) => [role.toLowerCase(), index]));

function rolePriority(role: Credit["role"]): number {
  if (!role?.trim()) return roleSuggestions.length + 1;
  return rolePriorities.get(role.trim().toLowerCase()) ?? roleSuggestions.length;
}

export function compareCreditPriority(a: Credit | undefined, b: Credit | undefined): number {
  if (!a || !b) return Number(!a) - Number(!b);
  return Number(b.scope === "anime") - Number(a.scope === "anime")
    || rolePriority(a.role) - rolePriority(b.role);
}

export function parseEpisodes(text: string): number[] {
  const tokens = text.trim().split(/[\s,;]+/).filter(Boolean);
  if (tokens.length === 0 || tokens.some((token) => !/^\d+$/.test(token) || !Number.isSafeInteger(Number(token)))) {
    throw new Error("Saisissez des épisodes entiers positifs ou nuls, séparés par des espaces ou virgules (exemple : 1, 2, 3). Les plages comme 1-3 ne sont pas acceptées.");
  }
  return [...new Set(tokens.map(Number))].sort((a, b) => a - b);
}

export function creditScopeLabel(credit: Credit): string {
  return credit.scope === "episodes" ? `Épisodes ${(credit.episode_numbers ?? []).join(", ")}`
    : credit.scope === "sequence" ? credit.sequence_label ?? "Séquence à renseigner" : scopeLabels.anime;
}

export function creditLabel(credit: Credit): string {
  return `${credit.role ?? "Rôle à renseigner"} · ${creditScopeLabel(credit)}`;
}
