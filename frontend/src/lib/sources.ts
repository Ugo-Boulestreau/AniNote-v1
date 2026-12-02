import type { components } from "@/lib/api/schema";

export type Source = components["schemas"]["Source"];
export type SourcePlatform = components["schemas"]["SourcePlatform"];
export type SourceCategory = components["schemas"]["SourceCategory"];

export const platformLabels: Record<SourcePlatform, string> = {
  x: "X / Twitter", sakugablog: "Sakugablog", youtube: "YouTube", other: "Autre site",
};

export const platformHeadingStyles: Record<SourcePlatform, string> = {
  x: "border-source-x/40 bg-source-x/10 text-source-x",
  sakugablog: "border-source-sakugablog/40 bg-source-sakugablog/10 text-source-sakugablog",
  youtube: "border-source-youtube/40 bg-source-youtube/10 text-source-youtube",
  other: "border-source-other/40 bg-source-other/10 text-source-other",
};

export const categoryLabels: Record<SourceCategory, string> = {
  unclassified: "À classer", social_post: "Publications et fils", article: "Articles",
  interview: "Interviews", video: "Vidéos",
};

export const sourceThemeSuggestions = ["Industrie", "Narration", "Mise en scène"];

export function sortSources(sources: Source[]) {
  return [...sources].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id);
}

export function groupSourcesByPlatform(sources: Source[]) {
  const groups = new Map<SourcePlatform, Source[]>();
  for (const source of sources) {
    const group = groups.get(source.platform) ?? [];
    group.push(source);
    groups.set(source.platform, group);
  }
  return groups;
}
