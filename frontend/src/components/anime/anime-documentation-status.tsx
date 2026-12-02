"use client";

import { Select } from "@radix-ui/themes";
import { useRef, useState } from "react";
import { setAnimeDocumentationStatus } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { mutationMessage } from "@/lib/notes";

type AnimeEntry = components["schemas"]["AnimeEntry"];
type IncludedAnimeEntry = components["schemas"]["IncludedAnimeEntry"];
type DocumentationStatus = components["schemas"]["DocumentationStatus"];

const statuses = [
  { value: "todo", label: "À documenter", color: "gray" },
  { value: "in_progress", label: "En cours de doc", color: "amber" },
  { value: "documented", label: "Documenté", color: "green" },
] as const;

export function AnimeDocumentationStatus({ franchiseId, anime, status, disabled = false, onChange, onSavingChange }: {
  franchiseId: number;
  anime: AnimeEntry;
  status: DocumentationStatus;
  disabled?: boolean;
  onChange: (saved: IncludedAnimeEntry) => void;
  onSavingChange?: (saving: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const selected = statuses.find((option) => option.value === status) ?? statuses[0];

  async function save(value: DocumentationStatus) {
    if (started.current || disabled || value === status) return;
    started.current = true; setBusy(true); onSavingChange?.(true); setError("");
    try { onChange(await setAnimeDocumentationStatus(franchiseId, anime.id, value)); }
    catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); onSavingChange?.(false); }
  }

  return <div className="min-w-0">
    <Select.Root size="1" value={selected.value} disabled={disabled || busy}
      onValueChange={(value) => void save(value as DocumentationStatus)}>
      <Select.Trigger variant="soft" color={selected.color} className="max-w-full"
        aria-label={`État de documentation de ${anime.title}`} aria-busy={busy} />
      <Select.Content>
        {statuses.map((status) => <Select.Item key={status.value} value={status.value}>{status.label}</Select.Item>)}
      </Select.Content>
    </Select.Root>
    {error && <p role="alert" className="mt-1 text-xs text-danger">{error}</p>}
  </div>;
}
