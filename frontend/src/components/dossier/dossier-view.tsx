"use client";

import { Collapsible, Tabs } from "radix-ui";
import ChevronRight from "lucide-react/icons/chevron-right";
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { DossierDocumentation } from "@/components/dossier/dossier-documentation";
import { DossierDocumentationStatus } from "@/components/dossier/dossier-documentation-status";
import { AnimeDocumentationStatus } from "@/components/anime/anime-documentation-status";
import { NotesSection } from "@/components/notes/notes-section";
import { DossierStaff } from "@/components/dossier/dossier-staff";
import { DossierAnimeTabs } from "@/components/dossier/dossier-anime-tabs";
import { DossierAnimeAdd } from "@/components/dossier/dossier-anime-add";
import { DossierAnimeRemove } from "@/components/dossier/dossier-anime-remove";
import { DossierRemove } from "@/components/dossier/dossier-remove";
import { DossierName } from "@/components/dossier/dossier-name";
import { DossierCoverEditor } from "@/components/dossier/dossier-cover";
import { useVisitedKeys } from "@/components/dossier/use-visited-keys";
import { AnimeDetails } from "@/components/anime/anime-details";
import { pruneStaff, type UpdateDossier } from "@/lib/notes";
import { getDossier, reorderDossierAnime } from "@/lib/api/client";
import { resolveDossierContext } from "@/lib/dossier-navigation";
import type { components } from "@/lib/api/schema";

type Dossier = components["schemas"]["Dossier"];
type LoadState =
  | { status: "loading" }
  | { status: "success"; dossier: Dossier }
  | { status: "error"; message: string };

export function DossierView({ franchiseId, initialAnimeId, initialSourceId }: {
  franchiseId: number; initialAnimeId?: number; initialSourceId?: number;
}) {
  const router = useRouter();
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [selectedAnime, setSelectedAnime] = useState<string | null>(null);
  const [generalOpen, setGeneralOpen] = useState(false);
  const selectedAnimeRef = useRef<string | null>(null);
  const { visited, visit } = useVisitedKeys<string>();
  const selectAnime = useCallback((id: string) => {
    selectedAnimeRef.current = id;
    visit(id);
    setSelectedAnime(id);
  }, [visit]);
  const toggleGeneral = useCallback((open: boolean) => {
    if (open) visit("general");
    setGeneralOpen(open);
  }, [visit]);
  const sourceNavigation = useRef<number | undefined>(undefined);
  const [animeNavigation, setAnimeNavigation] = useState<{ id: number } | null>(null);
  const [savingOrder, setSavingOrder] = useState(false);
  const [savingName, setSavingName] = useState(false);
  const [savingCover, setSavingCover] = useState(false);
  const [savingAnime, setSavingAnime] = useState(false);
  const [removingAnime, setRemovingAnime] = useState(false);
  const [savingDocumentation, setSavingDocumentation] = useState(false);
  const [orderError, setOrderError] = useState("");
  const orderStarted = useRef(false);
  const updateDossier = useCallback<UpdateDossier>((update) => {
    setState((previous) => previous.status === "success"
      ? { status: "success", dossier: update(previous.dossier) } : previous);
  }, []);

  useEffect(() => {
    if (state.status !== "success" || sourceNavigation.current == null) return;
    const source = document.getElementById(`source-${sourceNavigation.current}`);
    source?.scrollIntoView({ block: "center" });
    source?.focus({ preventScroll: true });
    sourceNavigation.current = undefined;
  }, [state.status]);

  useEffect(() => {
    if (!animeNavigation || state.status !== "success") return;
    const trigger = document.querySelector<HTMLButtonElement>(`[data-anime-tab="${animeNavigation.id}"]`);
    trigger?.focus();
    trigger?.scrollIntoView({ block: "center" });
  }, [animeNavigation, state.status]);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10_000);
    let active = true;

    getDossier(franchiseId, controller.signal)
      .then((dossier) => {
        if (active) {
          const context = resolveDossierContext(dossier, initialAnimeId, initialSourceId);
          if (context.animeId != null) selectAnime(String(context.animeId));
          toggleGeneral(context.generalOpen);
          sourceNavigation.current = context.sourceId;
          setState({ status: "success", dossier });
        }
      })
      .catch((error: unknown) => {
        if (!active) return;
        let message = "Impossible de lire ce dossier.";
        if (controller.signal.aborted) {
          message = "La lecture du dossier a pris trop de temps. Réessayez.";
        } else if (error instanceof TypeError) {
          message = "L’API locale est injoignable. Vérifiez que le backend est lancé, puis réessayez.";
        } else if (error instanceof Error) {
          message = error.message;
        }
        setState({ status: "error", message });
      })
      .finally(() => clearTimeout(timeout));

    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [franchiseId, attempt, initialAnimeId, initialSourceId, selectAnime, toggleGeneral]);

  if (state.status === "loading") {
    return <p role="status" className="mt-7 text-muted">Chargement du dossier…</p>;
  }

  if (state.status === "error") {
    return (
      <section aria-label="Lecture du dossier" className="mt-7 rounded-2xl border border-line bg-panel p-6 sm:p-8">
        <p role="alert" className="text-danger">{state.message}</p>
        <button
          type="button"
          onClick={() => {
            setState({ status: "loading" });
            setAttempt((previous) => previous + 1);
          }}
          className="mt-4 rounded-lg bg-action px-4 py-2.5 text-sm font-semibold text-main hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent"
        >
          Réessayer
        </button>
      </section>
    );
  }

  const { dossier } = state;
  const firstAnime = dossier.anime_entries[0]?.anime_entry;
  const savingWorks = savingAnime || removingAnime || savingDocumentation;
  function onAnimeRemoved(saved: Dossier, animeId: number) {
    const removedIndex = dossier.anime_entries.findIndex((item) => item.anime_entry.id === animeId);
    const neighbor = saved.anime_entries[Math.min(removedIndex, saved.anime_entries.length - 1)];
    if ((selectedAnimeRef.current ?? String(firstAnime?.id)) === String(animeId) && neighbor) {
      selectAnime(String(neighbor.anime_entry.id));
    }
    updateDossier(() => saved);
  }
  function updateSources(sources: Dossier["sources"]) {
    setState((previous) => previous.status === "success"
      ? { status: "success", dossier: pruneStaff({ ...previous.dossier, sources }) } : previous);
  }
  async function reorder(entries: Dossier["anime_entries"]) {
    const previousFirst = dossier.anime_entries[0];
    if (orderStarted.current || !previousFirst) return;
    orderStarted.current = true;
    setSavingOrder(true);
    setOrderError("");
    const previousEntries = dossier.anime_entries;
    // Le choix actif est une identité, jamais une position dans la liste.
    setSelectedAnime((current) => current ?? String(previousFirst.anime_entry.id));
    updateDossier((current) => ({ ...current, anime_entries: entries }));
    try {
      const saved = await reorderDossierAnime(franchiseId, entries.map((entry) => entry.anime_entry.id));
      updateDossier((current) => ({ ...current, anime_entries: saved.anime_entries,
        franchise: { ...current.franchise, updated_at: saved.franchise.updated_at } }));
    } catch (error: unknown) {
      updateDossier((current) => ({ ...current, anime_entries: previousEntries }));
      setOrderError(error instanceof TypeError ? "L’API locale est injoignable. L’ordre précédent a été rétabli."
        : "L’enregistrement de l’ordre n’a pas pu être confirmé. L’ordre affiché a été rétabli ; réessayez ou rechargez le dossier.");
    } finally {
      orderStarted.current = false;
      setSavingOrder(false);
    }
  }
  return (
    <article aria-labelledby="dossier-title" className="mt-4 rounded-2xl border border-line bg-panel/30 p-3 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 basis-64 gap-3">
          <DossierCoverEditor dossier={dossier} disabled={savingOrder || savingName || savingWorks} onChange={updateDossier} onSavingChange={setSavingCover} />
          <div className="min-w-0 flex-1">
          <p className="text-xs font-medium tracking-widest text-accent uppercase">Dossier de franchise</p>
          <DossierName franchise={dossier.franchise} disabled={savingOrder || savingCover || savingWorks} onChange={updateDossier} onSavingChange={setSavingName} />
          <div className="mt-2">
            <DossierDocumentationStatus statuses={dossier.anime_entries.map((entry) => entry.documentation_status)} />
          </div>
          </div>
        </div>
        <DossierRemove franchise={dossier.franchise} disabled={savingOrder || savingName || savingCover || savingWorks} onDeleted={() => router.replace("/dossiers")} />
      </div>
      <p className="mt-2 text-muted">
        {dossier.anime_entries.length === 1 ? "1 œuvre enregistrée" : `${dossier.anime_entries.length} œuvres enregistrées`}
      </p>
      <section aria-labelledby="works-title" className="mt-5 border-t border-line pt-4">
        <h2 id="works-title" className="text-lg font-semibold">Œuvres de la franchise</h2>
        {orderError && <p role="alert" className="mt-2 text-sm text-danger">{orderError}</p>}
        {firstAnime && <Tabs.Root value={selectedAnime ?? String(firstAnime.id)} onValueChange={selectAnime}>
          <div className="mt-3 flex min-w-0 items-end gap-2 border-b border-line">
            <div className="min-w-0 flex-1">
              <DossierAnimeTabs entries={dossier.anime_entries} activeId={selectedAnime ?? String(firstAnime.id)}
                saving={savingOrder || savingName || savingCover || savingWorks} onReorder={(entries) => void reorder(entries)} />
            </div>
            <div className="shrink-0 pb-1">
              <DossierAnimeAdd dossier={dossier} disabled={savingOrder || savingName || savingCover || removingAnime || savingDocumentation}
                onChange={updateDossier} onSavingChange={setSavingAnime} />
            </div>
          </div>
          {dossier.anime_entries.map(({ anime_entry: anime, documentation_status }) => (
            <Tabs.Content forceMount={visited.has(String(anime.id)) || undefined} key={anime.id} value={String(anime.id)} className="rounded-b-xl border border-t-0 border-line bg-control/40 p-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent data-[state=inactive]:hidden sm:p-4">
              <div className="flex items-start gap-2">
                <div className="min-w-0 flex-1">{(selectedAnime ?? String(firstAnime.id)) === String(anime.id)
                  && <AnimeDetails anime={anime} franchiseId={franchiseId} onChange={updateDossier} />}</div>
                <DossierAnimeRemove dossier={dossier} anime={anime} disabled={savingOrder || savingName || savingCover || savingWorks}
                  onRemoved={onAnimeRemoved} onSavingChange={setRemovingAnime} />
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <span className="text-xs text-muted">Documentation de l’œuvre</span>
                <AnimeDocumentationStatus franchiseId={franchiseId} anime={anime} status={documentation_status}
                  disabled={savingOrder || savingName || savingCover || savingAnime || removingAnime || savingDocumentation}
                  onSavingChange={setSavingDocumentation} onChange={(saved) => updateDossier((current) => ({ ...current,
                    anime_entries: current.anime_entries.map((entry) => entry.anime_entry.id === saved.anime_entry.id
                      ? { ...entry, documentation_status: saved.documentation_status } : entry),
                  }))} />
              </div>
              <DossierStaff dossier={dossier} animeEntryId={anime.id} onChange={updateDossier} />
              <NotesSection dossier={dossier} animeEntryId={anime.id} onChange={updateDossier} />
              <DossierDocumentation dossier={dossier} currentAnime={anime} focusedSourceId={initialSourceId} onSourcesChange={updateSources} onDossierChange={updateDossier} />
            </Tabs.Content>
          ))}
        </Tabs.Root>}
      </section>
      <Collapsible.Root asChild open={generalOpen} onOpenChange={toggleGeneral}>
        <section aria-labelledby="dossier-general-title" className="mt-5 border-t border-line pt-3">
          <h2 id="dossier-general-title">
            <Collapsible.Trigger className="group flex w-full items-center justify-between gap-3 rounded-md px-2 py-2 text-left hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent">
              <span className="min-w-0">
                <span className="block text-base font-semibold">Contenu général du dossier</span>
                <span className="mt-1 block text-xs font-normal text-muted">Synthèse du staff, documentation et notes</span>
              </span>
              <ChevronRight size={18} aria-hidden="true" className="shrink-0 text-muted transition-transform group-data-[state=open]:rotate-90" />
            </Collapsible.Trigger>
          </h2>
          {/* Garder les formulaires montés pour conserver les brouillons au repli. */}
          <Collapsible.Content forceMount={visited.has("general") || undefined} className="data-[state=closed]:hidden">
            <DossierStaff dossier={dossier} animeEntryId={null} onChange={updateDossier} onSelectAnime={(id) => {
              selectAnime(String(id)); setAnimeNavigation({ id });
            }} />
            <DossierDocumentation dossier={dossier} currentAnime={null} focusedSourceId={initialSourceId} onSourcesChange={updateSources} onDossierChange={updateDossier} />
            <NotesSection dossier={dossier} animeEntryId={null} onChange={updateDossier} />
          </Collapsible.Content>
        </section>
      </Collapsible.Root>
    </article>
  );
}
