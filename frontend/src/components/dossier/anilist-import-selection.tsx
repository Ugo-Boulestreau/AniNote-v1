"use client";

import { Button, Checkbox, Popover } from "@radix-ui/themes";
import ChevronDown from "lucide-react/icons/chevron-down";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { AnimeResult } from "@/components/anime/anime-result";
import { DossierSearchField } from "@/components/dossier/dossier-search-field";
import { animeTitle } from "@/lib/anime";
import { addDossierAnime, createDossier, DossierAnimeConflictError, listDossiers } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { mutationMessage } from "@/lib/notes";

type DossierSummary = components["schemas"]["DossierSummary"];
type WatchingEntry = components["schemas"]["WatchingEntry"];
export type ImportDestination = "new" | number | null;
type ImportResult = { title: string } & (
  | { status: "created" | "present"; franchise: DossierSummary["franchise"] }
  | { status: "failed"; message: string }
);

function progressLabel({ anime, progress }: WatchingEntry) {
  if (progress === null) return "Progression indisponible";
  if (anime.episodes === null) return `${progress} épisode${progress > 1 ? "s" : ""} vu${progress > 1 ? "s" : ""}`;
  return `${progress} / ${anime.episodes} épisodes`;
}

export function AniListImportSelection({ entries, selection, onSelectionChange, onCompleted, onImportingChange, refreshKey }: {
  entries: WatchingEntry[];
  selection: ReadonlyMap<number, ImportDestination>;
  onSelectionChange: (id: number, destination: ImportDestination | undefined) => void;
  onCompleted: (ids: number[]) => void;
  onImportingChange: (importing: boolean) => void;
  refreshKey: number;
}) {
  const [dossiers, setDossiers] = useState<DossierSummary[] | null>(null);
  const [libraryError, setLibraryError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [importing, setImporting] = useState(false);
  const [results, setResults] = useState(() => new Map<number, ImportResult>());
  const importStarted = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    listDossiers(controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setDossiers(result);
      setLibraryError(false);
    }).catch(() => {
      if (!controller.signal.aborted) setLibraryError(true);
    });
    return () => controller.abort();
  }, [refreshKey, retry]);

  const rows = entries.map((entry) => {
    const id = entry.anime.anilist_id;
    const presentIn = (dossiers ?? []).filter((dossier) => dossier.anime_anilist_ids.includes(id));
    const choices = (dossiers ?? []).filter((dossier) => !dossier.anime_anilist_ids.includes(id));
    const canCreate = presentIn.length === 0;
    const choice = selection.get(id);
    // Un ajout dont la réponse a été perdue peut être rejoué dans le même dossier.
    const retrying = results.get(id)?.status === "failed";
    const destination = choice === "new" && canCreate
      ? "new" as const
      : (retrying ? dossiers ?? [] : choices).find((dossier) => dossier.franchise.id === choice);
    return { entry, id, title: animeTitle(entry.anime.title), presentIn, choices, canCreate, destination };
  });
  const selected = rows.filter(({ id }) => selection.has(id));
  const ready = selected.length > 0 && selected.every(({ destination }) => destination !== undefined);

  async function importSelection() {
    if (importStarted.current || libraryError || !ready) return;
    importStarted.current = true;
    setImporting(true);
    onImportingChange(true);
    const completed: number[] = [];
    try {
      for (const { entry: { anime }, id, title, destination } of selected) {
        if (!destination) continue;
        const animeEntry = { anilist_id: id, title, format: anime.format };
        let result: ImportResult;
        try {
          if (destination === "new") {
            const cover = anime.cover_image;
            const saved = await createDossier({
              name: title,
              root_anilist_id: id,
              default_cover_image: cover && /^https:\/\/s[1-4]\.anilist\.co\/file\/anilistcdn\/media\/anime\/cover\//.test(cover)
                ? cover : null,
              anime_entries: [animeEntry],
            }, { rejectExisting: true });
            result = { title, status: "created", franchise: saved.franchise };
          } else {
            const saved = await addDossierAnime(destination.franchise.id, animeEntry);
            result = { title, status: "present", franchise: saved.franchise };
          }
          completed.push(id);
        } catch (error) {
          result = { title, status: "failed", message: mutationMessage(error) };
          if (error instanceof DossierAnimeConflictError) completed.push(id);
        }
        setResults((current) => new Map(current).set(id, result));
      }
    } finally {
      onCompleted(completed);
      setRetry((current) => current + 1);
      importStarted.current = false;
      setImporting(false);
      onImportingChange(false);
    }
  }

  return <>
    {libraryError && <div className="flex flex-wrap items-center gap-3">
      <p role="alert" className="text-sm text-danger">Impossible de lire les dossiers existants.</p>
      <Button type="button" size="1" variant="soft" onClick={() => {
        setLibraryError(false);
        setRetry((current) => current + 1);
      }}>Réessayer</Button>
    </div>}
    {!dossiers && !libraryError && <p role="status" className="text-sm text-muted">Lecture des dossiers…</p>}
    <ul className="divide-y divide-line border-y border-line">
      {rows.map(({ entry, id, title, presentIn, choices, canCreate, destination }) => {
        const checked = selection.has(id);
        const presence = presentIn.length > 0
          ? ` · Déjà dans ${presentIn.map((dossier) => dossier.franchise.name).join(", ")}`
          : "";
        return <AnimeResult key={id} anime={entry.anime} detail={progressLabel(entry) + presence} muted={presentIn.length > 0}
          action={<div className="flex flex-wrap items-center gap-3">
            {checked && (canCreate || choices.length > 0) && <DestinationPicker title={title} choices={choices}
              destination={destination} canCreate={canCreate} disabled={libraryError || importing}
              onChoose={(choice) => onSelectionChange(id, choice)} />}
            <label className="inline-flex items-center gap-2 text-sm">
              <Checkbox checked={checked} disabled={!dossiers || libraryError || importing
                || (!canCreate && choices.length === 0 && !checked)}
                aria-label={`Sélectionner ${title}`}
                onCheckedChange={(value) => onSelectionChange(id, value === true ? canCreate ? "new" : null : undefined)} />
              Sélectionner
            </label>
          </div>} />;
      })}
    </ul>
    {selected.length > 0 && <section aria-labelledby="anilist-selection-title" className="space-y-2 pt-2">
      <h3 id="anilist-selection-title" className="font-semibold">Sélection ({selected.length})</h3>
      <ul className="divide-y divide-line">
        {selected.map(({ id, title, destination }) => <li key={id} className="flex flex-wrap justify-between gap-x-4 py-1.5 text-sm">
          <span className="break-words">{title}</span>
          <span className="text-muted">{destination === "new" ? "Créer un dossier"
            : destination ? `Ajouter à ${destination.franchise.name}` : "Destination à choisir"}</span>
        </li>)}
      </ul>
      <Button type="button" size="1" disabled={!ready || libraryError || importing} onClick={() => void importSelection()}>
        {importing ? "Import en cours…" : "Importer la sélection"}
      </Button>
    </section>}
    {results.size > 0 && <section aria-labelledby="anilist-import-results" aria-live="polite" className="space-y-2 pt-2">
      <h3 id="anilist-import-results" className="font-semibold">Résultats de l’import</h3>
      <ul className="divide-y divide-line">
        {[...results].map(([id, result]) => <li key={id} className="flex flex-wrap justify-between gap-x-4 py-1.5 text-sm">
          <span className="break-words">{result.title}</span>
          {result.status === "failed" ? <span className="text-danger">{result.message}</span>
            : <span className="text-muted">
                {result.status === "created" ? "Dossier créé" : "Dans le dossier"}
                {" · "}<Link href={`/dossiers/${result.franchise.id}`} prefetch={false}
                  className="text-accent underline underline-offset-4">{result.franchise.name}</Link>
              </span>}
        </li>)}
      </ul>
    </section>}
  </>;
}

function DestinationPicker({ title, choices, destination, canCreate, disabled, onChoose }: {
  title: string;
  choices: DossierSummary[];
  destination: "new" | DossierSummary | undefined;
  canCreate: boolean;
  disabled: boolean;
  onChoose: (choice: "new" | number) => void;
}) {
  const [open, setOpen] = useState(false);
  const label = destination === "new" ? "Créer un dossier" : destination?.franchise.name ?? "Choisir un dossier";

  function choose(choice: "new" | number) {
    onChoose(choice);
    setOpen(false);
  }

  return <Popover.Root open={open} onOpenChange={setOpen}>
    <Popover.Trigger>
      <Button type="button" size="1" variant="soft" color="gray" disabled={disabled}
        aria-label={`Destination pour ${title} : ${label}`}>
        <span className="max-w-44 truncate">{label}</span><ChevronDown size={14} aria-hidden="true" />
      </Button>
    </Popover.Trigger>
    <Popover.Content size="1" align="end" className="w-64 max-w-[calc(100vw-2rem)] space-y-2"
      aria-label={`Choisir la destination pour ${title}`}>
      <DossierSearchField dossiers={choices}>{({ field, results }) => <>
        {choices.length > 0 && field}
        {canCreate && <Button type="button" size="1" variant="soft" className="w-full justify-start"
          aria-pressed={destination === "new"} onClick={() => choose("new")}>Créer un dossier</Button>}
        {choices.length > 0 && (results.length > 0
        ? <ul className="max-h-48 space-y-1 overflow-y-auto">
          {results.map(({ franchise }) => <li key={franchise.id}>
            <Button type="button" size="1" variant="soft" color="gray" className="w-full justify-start"
              aria-pressed={destination !== "new" && destination?.franchise.id === franchise.id}
              onClick={() => choose(franchise.id)}><span className="truncate">{franchise.name}</span></Button>
          </li>)}
        </ul>
        : <p role="status" className="text-xs text-muted">Aucun dossier trouvé.</p>)}
      </>}</DossierSearchField>
    </Popover.Content>
  </Popover.Root>;
}
