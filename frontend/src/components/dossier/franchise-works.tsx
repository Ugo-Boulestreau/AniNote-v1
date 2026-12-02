"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type SubmitEvent } from "react";

import { RelationTabs } from "@/components/dossier/relation-tabs";
import { animeTitle } from "@/lib/anime";
import { createDossier, exploreAnimeRelations } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type Exploration = components["schemas"]["AnimeExploration"];
type Selection = { exploration: Exploration; selectedIds: number[] };
type RequestState = { status: "idle" | "loading" } | { status: "error"; message: string };
type SaveState =
  | { status: "idle" | "saving" }
  | { status: "error"; message: string }
  | { status: "saved"; franchiseId: number };

const partialMessages: Record<Exploration["partial_reasons"][number], string> = {
  entry_limit: "La limite d’œuvres proposées a été atteinte.",
  request_limit: "Il reste des relations à explorer.",
  unavailable_relations: "Certaines relations sont momentanément indisponibles.",
};

export function FranchiseWorks({ anilistId, rootCoverImage }: { anilistId: number; rootCoverImage: string | null }) {
  const router = useRouter();
  const [selection, setSelection] = useState<Selection | null>(null);
  const [request, setRequest] = useState<RequestState>({ status: "idle" });
  const [dossierName, setDossierName] = useState<string | null>(null);
  const [save, setSave] = useState<SaveState>({ status: "idle" });
  const saveStarted = useRef(false);
  const isLoading = request.status === "loading";
  const isLocked = save.status === "saving" || save.status === "saved";

  async function loadRelations() {
    if (isLoading || isLocked) return;

    setRequest({ status: "loading" });
    const signal = AbortSignal.timeout(120_000);

    try {
      const exploration = await exploreAnimeRelations(anilistId, signal);
      const root = exploration.entries.find((anime) => anime.anilist_id === exploration.root_id);
      setDossierName((current) => current ?? animeTitle(root?.title ?? null));
      setSelection((previous) => {
        const selectedIds = previous?.selectedIds.filter((id) =>
          exploration.entries.some((anime) => anime.anilist_id === id),
        ) ?? [];

        return { exploration, selectedIds: selectedIds.length > 0 ? selectedIds : [exploration.root_id] };
      });
      setRequest({ status: "idle" });
    } catch (error) {
      let message = "L’exploration a échoué. Réessayez.";
      if (signal.aborted) {
        message = "L’exploration a pris trop de temps. Réessayez.";
      } else if (error instanceof TypeError) {
        message = "L’API locale est injoignable. Vérifiez que le backend est lancé, puis réessayez.";
      } else if (error instanceof Error) {
        message = error.message;
      }
      setRequest({ status: "error", message });
    }
  }

  function toggleAnime(id: number) {
    if (isLocked) return;
    setSelection((previous) => {
      if (!previous) return previous;

      const { selectedIds } = previous;
      const isSelected = selectedIds.includes(id);
      if (isSelected && selectedIds.length === 1) return previous;

      return {
        ...previous,
        selectedIds: isSelected ? selectedIds.filter((selectedId) => selectedId !== id) : [...selectedIds, id],
      };
    });
  }

  function selectAllAnime(checked: boolean) {
    if (isLocked) return;
    setSelection((previous) => {
      if (!previous) return previous;

      const { exploration } = previous;
      const selectedIds = checked
        ? exploration.entries.map((anime) => anime.anilist_id)
        : [exploration.root_id];

      return { ...previous, selectedIds };
    });
  }

  async function handleCreate(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = dossierName?.trim();
    if (!selection || !name || isLoading || saveStarted.current) return;

    saveStarted.current = true;
    setSave({ status: "saving" });
    let dossier: components["schemas"]["Dossier"];
    try {
      dossier = await createDossier({
        name,
        root_anilist_id: selection.exploration.root_id,
        default_cover_image: rootCoverImage,
        anime_entries: selection.exploration.entries
          .filter((anime) => selection.selectedIds.includes(anime.anilist_id))
          .map((anime) => ({
            anilist_id: anime.anilist_id,
            title: animeTitle(anime.title),
            format: anime.format,
          })),
      });
    } catch (error) {
      saveStarted.current = false;
      const message = error instanceof TypeError
        ? "L’API locale est injoignable. Vérifiez que le backend est lancé avant de réessayer."
        : error instanceof Error ? error.message : "L’enregistrement a échoué. Réessayez.";
      setSave({ status: "error", message });
      return;
    }

    setSave({ status: "saved", franchiseId: dossier.franchise.id });
    router.replace(`/dossiers/${dossier.franchise.id}`);
  }

  const exploration = selection?.exploration;
  const canContinue = exploration?.partial_reasons.some((reason) => reason !== "entry_limit");
  let actionLabel = "Explorer les relations";
  if (request.status === "error") actionLabel = "Réessayer";
  else if (canContinue) actionLabel = "Poursuivre l’exploration";

  return (
    <section aria-label="Exploration de la franchise" className="mt-5 rounded-xl border border-line bg-panel p-4 sm:p-5">
      {(!selection || canContinue) && (
        <button
          type="button"
          disabled={isLoading || isLocked}
          onClick={() => void loadRelations()}
          className="rounded-lg bg-action px-4 py-2.5 text-sm font-semibold text-main hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent disabled:opacity-50"
        >
          {actionLabel}
        </button>
      )}
      <p role="status" className="mt-3 text-sm text-muted">
        {isLoading && "Exploration des relations en cours…"}
      </p>
      {request.status === "error" && <p role="alert" className="mt-3 text-sm text-danger">{request.message}</p>}

      {exploration?.partial && (
        <div className="my-4 rounded-lg border border-warning-line bg-warning-panel p-4 text-sm text-warning">
          <p className="font-semibold">Exploration partielle</p>
          <ul className="mt-1 list-disc ps-5">
            {exploration.partial_reasons.map((reason) => <li key={reason}>{partialMessages[reason]}</li>)}
          </ul>
        </div>
      )}

      {selection && (
        <form onSubmit={handleCreate} className="mt-4">
          <fieldset disabled={isLocked}>
            <legend className="text-lg font-semibold tracking-tight">Œuvres proposées</legend>
            <p className="mt-2 text-sm text-muted">Gardez au moins une œuvre. Vous pouvez choisir une autre œuvre que celle de départ.</p>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm font-medium text-muted">
              <p role="status">
                {selection.selectedIds.length === 1 ? "1 œuvre retenue" : `${selection.selectedIds.length} œuvres retenues`}
              </p>
              {selection.exploration.entries.length > 1 && (
                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={selection.selectedIds.length === selection.exploration.entries.length}
                    onChange={(event) => selectAllAnime(event.currentTarget.checked)}
                    className="size-4 accent-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                  />
                  Tout sélectionner
                </label>
              )}
            </div>
            <RelationTabs exploration={selection.exploration} selectedIds={selection.selectedIds} onToggle={toggleAnime} />
          </fieldset>
          <fieldset disabled={isLoading || isLocked} className="mt-4 border-t border-line pt-4">
            <legend className="pt-4 text-lg font-semibold tracking-tight">Enregistrer la franchise</legend>
            <label htmlFor="dossier-name" className="mt-3 block text-sm font-medium">Nom du dossier</label>
            <input
              id="dossier-name"
              name="name"
              required
              value={dossierName ?? ""}
              onChange={(event) => setDossierName(event.target.value)}
              className="mt-2 block w-full rounded-lg border border-control-line bg-control px-4 py-2.5 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            />
            <button
              type="submit"
              disabled={!dossierName?.trim()}
              className="mt-4 rounded-lg bg-action px-4 py-2.5 text-sm font-semibold text-main hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent disabled:opacity-50"
            >
              Créer le dossier
            </button>
          </fieldset>
          <p role="status" className="mt-3 text-sm text-muted">{save.status === "saving" && "Enregistrement du dossier…"}</p>
          {save.status === "error" && <p role="alert" className="mt-3 text-sm text-danger">{save.message}</p>}
          {save.status === "saved" && (
            <p role="status" className="mt-3 text-sm">
              Dossier enregistré. <Link href={`/dossiers/${save.franchiseId}`} className="text-accent underline underline-offset-4">Ouvrir le dossier</Link>
            </p>
          )}
        </form>
      )}
    </section>
  );
}
