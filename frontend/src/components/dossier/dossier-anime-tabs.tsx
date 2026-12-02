"use client";

import { DragDropProvider, PointerSensor } from "@dnd-kit/react";
import { isSortable, useSortable } from "@dnd-kit/react/sortable";
import GripVertical from "lucide-react/icons/grip-vertical";
import { Tabs } from "radix-ui";
import type { components } from "@/lib/api/schema";

type IncludedAnime = components["schemas"]["IncludedAnimeEntry"];

export function DossierAnimeTabs({ entries, activeId, saving, onReorder }: {
  entries: IncludedAnime[];
  activeId: string;
  saving: boolean;
  onReorder: (entries: IncludedAnime[]) => void;
}) {
  return <DragDropProvider sensors={[PointerSensor]} onDragEnd={(event) => {
    if (event.canceled || saving) return;
    const { source } = event.operation;
    if (!isSortable(source) || source.initialIndex === source.index) return;
    const reordered = [...entries];
    const [moved] = reordered.splice(source.initialIndex, 1);
    if (!moved) return;
    reordered.splice(source.index, 0, moved);
    onReorder(reordered.map((entry, position) => ({ ...entry, position })));
  }}>
    <Tabs.List aria-label="Œuvres du dossier" className="flex gap-1 overflow-x-auto">
      {entries.map(({ anime_entry: anime }, index) => <SortableAnimeTab
        key={anime.id} anime={anime} index={index}
        active={activeId === String(anime.id)} disabled={saving || entries.length < 2}
      />)}
    </Tabs.List>
  </DragDropProvider>;
}

function SortableAnimeTab({ anime, index, active, disabled }: {
  anime: IncludedAnime["anime_entry"];
  index: number;
  active: boolean;
  disabled: boolean;
}) {
  const { ref, handleRef, isDragging } = useSortable({ id: anime.id, index, disabled });
  return <div ref={ref} role="presentation" className={`flex shrink-0 items-center rounded-t-md border-b-2 hover:bg-hover ${active ? "border-accent bg-control text-accent" : "border-transparent text-muted"} ${isDragging ? "opacity-60" : ""}`}>
    <span ref={handleRef} aria-hidden="true" title={`Déplacer ${anime.title}`}
      onPointerDown={(event) => event.preventDefault()}
      className={`touch-none select-none pl-2 ${disabled ? "pointer-events-none opacity-30" : "cursor-grab active:cursor-grabbing"}`}>
      <GripVertical size={16} />
    </span>
    <Tabs.Trigger data-anime-tab={anime.id} value={String(anime.id)}
      className="px-3 py-2.5 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-[-3px] focus-visible:outline-accent">
      {anime.title}
    </Tabs.Trigger>
  </div>;
}
