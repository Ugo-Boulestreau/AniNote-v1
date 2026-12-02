"use client";

import { Link } from "@radix-ui/themes";
import ExternalLink from "lucide-react/icons/external-link";
import { animeTitle, keyframeUrlSuggestion } from "@/lib/anime";
import type { components } from "@/lib/api/schema";

export function AnimeKeyframeLink({ title }: { title: components["schemas"]["AnimeTitle"] | null }) {
  const candidates = [{ label: "Romaji", name: title?.romaji }, { label: "Anglais", name: title?.english }];
  if (!candidates.some(({ name }) => name?.trim())) candidates.push({ label: "Natif", name: title?.native });
  const suggestions: { url: string; labels: string[] }[] = [];
  for (const { label, name } of candidates) {
    const url = keyframeUrlSuggestion(name);
    if (!url) continue;
    const existing = suggestions.find((suggestion) => suggestion.url === url);
    if (existing) existing.labels.push(label);
    else suggestions.push({ url, labels: [label] });
  }
  if (suggestions.length === 0) return null;
  const searchUrl = `https://keyframe-staff-list.com/staff-lists?q=${encodeURIComponent(animeTitle(title))}`;
  return <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
    <span className="text-xs text-muted">Keyframe Staff List :</span>
    {suggestions.map(({ url, labels }) => <Link key={url} href={url} target="_blank" rel="noopener noreferrer" size="2" title={url}
      className="inline-flex items-center gap-1" aria-label={`Ouvrir l’URL Keyframe suggérée — ${labels.join(" / ")} (nouvel onglet)`}>
      {labels.join(" / ")}<ExternalLink size={13} aria-hidden="true" />
    </Link>)}
    <span className="text-xs text-muted">{suggestions.length > 1 ? "URLs suggérées, non vérifiées" : "URL suggérée, non vérifiée"}</span>
    <Link href={searchUrl} target="_blank" rel="noopener noreferrer" size="1"
      aria-label="Rechercher sur Keyframe Staff List (nouvel onglet)">Rechercher sur le site</Link>
  </div>;
}
