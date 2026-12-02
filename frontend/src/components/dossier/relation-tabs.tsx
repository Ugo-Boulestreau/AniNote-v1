"use client";

import { Tabs } from "radix-ui";
import { useState } from "react";

import { animeTitle } from "@/lib/anime";
import type { components } from "@/lib/api/schema";

type Exploration = components["schemas"]["AnimeExploration"];
type RelationLink = Exploration["links"][number];
type TabEntry = { anime: Exploration["entries"][number]; link?: RelationLink };
type RelationTab = { key: string; label: string; entries: TabEntry[] };

const relationLabels = new Map([
  ["ADAPTATION", "Adaptations"],
  ["PREQUEL", "Préquelles"],
  ["SEQUEL", "Suites"],
  ["PARENT", "Œuvres d’origine"],
  ["SIDE_STORY", "Histoires annexes"],
  ["CHARACTER", "Personnages communs"],
  ["SUMMARY", "Résumés"],
  ["ALTERNATIVE", "Versions alternatives"],
  ["SPIN_OFF", "Spin-offs"],
  ["SAME_UNIVERSE", "Même univers"],
  ["SOURCE", "Sources"],
  ["COMPILATION", "Compilations"],
  ["CONTAINS", "Œuvres incluses"],
  ["OTHER", "Autres relations"],
]);

function buildTabs(exploration: Exploration): RelationTab[] {
  const firstLinkByTarget = new Map<number, RelationLink>();
  for (const link of exploration.links) {
    if (!firstLinkByTarget.has(link.target_id)) {
      firstLinkByTarget.set(link.target_id, link);
    }
  }

  const tabs = new Map<string, RelationTab>();
  for (const anime of exploration.entries) {
    const isRoot = anime.anilist_id === exploration.root_id;
    const link = isRoot ? undefined : firstLinkByTarget.get(anime.anilist_id);
    const type = link?.relation_type || "OTHER";
    const key = isRoot ? "root" : `relation:${type}`;
    const label = isRoot ? "Œuvre de départ" : relationLabels.get(type) ?? type.replaceAll("_", " ");
    const tab = tabs.get(key) ?? { key, label, entries: [] };
    tab.entries.push({ anime, link });
    tabs.set(key, tab);
  }
  return [...tabs.values()];
}

export function RelationTabs({ exploration, selectedIds, onToggle }: {
  exploration: Exploration;
  selectedIds: number[];
  onToggle: (id: number) => void;
}) {
  const tabs = buildTabs(exploration);
  const [activeKey, setActiveKey] = useState(tabs[0]?.key ?? "");
  const activeTab = tabs.find((tab) => tab.key === activeKey) ?? tabs[0];

  function renderEntries(entries: TabEntry[]) {
    return (
      <ul className="mt-3 divide-y divide-line border-y border-line">
        {entries.map(({ anime, link }) => {
          const checked = selectedIds.includes(anime.anilist_id);
          const source = exploration.entries.find((item) => item.anilist_id === link?.source_id);
          const isRoot = anime.anilist_id === exploration.root_id;

          return (
            <li key={anime.anilist_id}>
              <label className="flex items-start gap-3 py-2">
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={checked && selectedIds.length === 1}
                  onChange={() => onToggle(anime.anilist_id)}
                  className="mt-1 size-4 accent-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                />
                <span>
                  <span className="block font-medium">{animeTitle(anime.title)}</span>
                  <span className="block text-sm text-muted">
                    {anime.format ?? "Format inconnu"} · {anime.year ?? "Année inconnue"}
                  </span>
                  {isRoot && <span className="block text-sm text-accent">Œuvre de départ</span>}
                  {!isRoot && source && (
                    <span className="block text-sm text-muted">
                      {relationLabels.get(link?.relation_type || "OTHER") ?? "Œuvre liée"} · {animeTitle(source.title)}
                    </span>
                  )}
                </span>
              </label>
            </li>
          );
        })}
      </ul>
    );
  }

  if (!activeTab) return null;
  if (tabs.length === 1) return renderEntries(activeTab.entries);

  return (
    <Tabs.Root value={activeTab.key} onValueChange={setActiveKey}>
      <Tabs.List aria-label="Types de relation" className="mt-4 flex gap-1 overflow-x-auto border-b border-line">
        {tabs.map((tab) => (
          <Tabs.Trigger
            key={tab.key}
            value={tab.key}
            className="shrink-0 rounded-t-md border-b-2 border-transparent px-3 py-2.5 text-sm font-medium text-muted hover:bg-hover focus-visible:outline-2 focus-visible:outline-offset-[-3px] focus-visible:outline-accent data-[state=active]:border-accent data-[state=active]:bg-control data-[state=active]:text-accent"
          >
            {tab.label} ({tab.entries.length})
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {tabs.map((tab) => (
        <Tabs.Content key={tab.key} value={tab.key} className="focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
          {renderEntries(tab.entries)}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );
}
