"use client";

import { useEffect, useState } from "react";

import { AniListImportSelection, type ImportDestination } from "@/components/dossier/anilist-import-selection";
import type { components } from "@/lib/api/schema";

type WatchingEntry = components["schemas"]["WatchingEntry"];

export function AniListWatching({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [entries, setEntries] = useState<WatchingEntry[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [importing, setImporting] = useState(false);
  const [selection, setSelection] = useState(() => new Map<number, ImportDestination>());

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/anilist/account/watching", { signal: controller.signal, cache: "no-store" });
        if (controller.signal.aborted) return;
        if (response.status === 401) {
          onSessionExpired();
          return;
        }
        if (!response.ok) {
          const retryAfter = Number(response.headers.get("Retry-After"));
          const message = retryAfter > 0
            ? `AniList limite temporairement les requêtes. Réessaie dans ${retryAfter} s.`
            : "Impossible de lire ta liste AniList. Réessaie dans un instant.";
          setError(message);
          return;
        }
        const result: WatchingEntry[] = await response.json();
        if (controller.signal.aborted) return;
        const watchingIds = new Set(result.map(({ anime }) => anime.anilist_id));
        setSelection((current) => new Map([...current].filter(([id]) => watchingIds.has(id))));
        setEntries(result);
      } catch {
        if (!controller.signal.aborted) setError("Impossible de joindre AniNote.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt, onSessionExpired]);

  function refresh() {
    setLoading(true);
    setError("");
    setAttempt((current) => current + 1);
  }

  function select(id: number, destination: ImportDestination | undefined) {
    setSelection((current) => {
      const next = new Map(current);
      if (destination === undefined) next.delete(id);
      else next.set(id, destination);
      return next;
    });
  }

  function clearCompleted(ids: number[]) {
    setSelection((current) => {
      const next = new Map(current);
      for (const id of ids) next.delete(id);
      return next;
    });
  }

  return <section aria-labelledby="anilist-watching-title" className="space-y-3 rounded-xl border border-line bg-panel p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id="anilist-watching-title" className="text-lg font-semibold">En cours de visionnage</h2>
      <button type="button" onClick={refresh} disabled={loading || importing}
        className="rounded-lg border border-control-line bg-control px-3 py-2 font-medium hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50">
        Actualiser
      </button>
    </div>
    {loading && <p role="status" className="text-muted">Chargement de ta liste AniList…</p>}
    {error && <p role="alert" className="text-danger">{error}</p>}
    {entries && (entries.length === 0
      ? <p className="text-muted">Aucune œuvre en cours de visionnage sur AniList.</p>
      : <AniListImportSelection entries={entries} selection={selection} onSelectionChange={select}
          onCompleted={clearCompleted} onImportingChange={setImporting} refreshKey={attempt} />)}
  </section>;
}
