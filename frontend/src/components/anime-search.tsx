"use client";

import Link from "next/link";
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

import { AnimeResult } from "@/components/anime/anime-result";
import { animeTitle } from "@/lib/anime";
import { searchAnime } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type SearchState =
  | { status: "idle" }
  | { status: "loading"; query: string; page: number }
  | { status: "success"; query: string; result: components["schemas"]["AnimeSearchPage"] }
  | { status: "error"; query: string; page: number; message: string };

const secondaryButtonClassName = "rounded-lg border border-control-line bg-control px-4 py-2 text-sm font-medium hover:bg-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent disabled:opacity-50";

type AnimeListItem = components["schemas"]["AnimeListItem"];

export function AnimeSearch({ renderAction, disabled = false }: {
  renderAction?: (anime: AnimeListItem) => ReactNode;
  disabled?: boolean;
}) {
  const id = useId();
  const [draft, setDraft] = useState("");
  const [state, setState] = useState<SearchState>({ status: "idle" });
  const isLoading = state.status === "loading";

  async function loadPage(query: string, page: number) {
    if (isLoading || disabled) return;

    setState({ status: "loading", query, page });
    const signal = AbortSignal.timeout(30_000);

    try {
      const result = await searchAnime(query, page, signal);
      setState({ status: "success", query, result });
    } catch (error) {
      let message = "La recherche a échoué. Réessayez.";
      if (signal.aborted) {
        message = "La recherche a pris trop de temps. Réessayez.";
      } else if (error instanceof TypeError) {
        message = "L’API locale est injoignable. Vérifiez que le backend est lancé, puis réessayez.";
      } else if (error instanceof Error) {
        message = error.message;
      }
      setState({ status: "error", query, page, message });
    }
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = draft.trim();
    if (query) void loadPage(query, 1);
  }

  const result = state.status === "success" ? state.result : null;

  return (
    <section aria-labelledby={`${id}-title`} className="rounded-xl border border-line bg-panel p-4 sm:p-5">
      <h2 id={`${id}-title`} className="text-lg font-semibold tracking-tight">Création d&apos;un dossier</h2>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-col items-start gap-3 sm:flex-row sm:items-end">
        <div className="w-full sm:flex-1">
          <label htmlFor={`${id}-query`} className="text-sm font-medium">Titre de l’anime</label>
          <input
            id={`${id}-query`}
            name="q"
            type="search"
            required
            disabled={disabled}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Par exemple, Frieren"
            className="mt-1.5 block w-full rounded-lg border border-control-line bg-control px-3 py-2 text-sm placeholder:text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          />
        </div>
        <button
          type="submit"
          disabled={disabled || isLoading || draft.trim() === ""}
          className="rounded-lg bg-action px-4 py-2.5 text-sm font-semibold text-main hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent disabled:opacity-50"
        >
          Rechercher
        </button>
      </form>

      <p role="status" className="mt-4 text-sm font-medium text-muted">
        {state.status === "loading" && `Recherche de « ${state.query} », page ${state.page}…`}
        {state.status === "success" && (state.result.entries.length > 0
          ? `Résultats pour « ${state.query} », page ${state.result.page_info.current_page}`
          : `Aucun anime trouvé pour « ${state.query} » sur cette page.`)}
      </p>

      {state.status === "error" && (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-sm text-danger">{state.message}</p>
          <button type="button" disabled={disabled} className={secondaryButtonClassName} onClick={() => void loadPage(state.query, state.page)}>
            Réessayer
          </button>
        </div>
      )}

      {result && result.entries.length > 0 && (
        <ul className="mt-3 divide-y divide-line border-y border-line">
          {result.entries.map((anime) => (
            <AnimeResult key={anime.anilist_id} anime={anime}
              detail={`${anime.format ?? "Format inconnu"} · ${anime.year ?? "Année inconnue"}`}
              action={renderAction ? renderAction(anime) : <Link
                href={`/dossiers/nouveau/${anime.anilist_id}${anime.cover_image ? `?cover_image=${encodeURIComponent(anime.cover_image)}` : ""}`}
                prefetch={false} className={secondaryButtonClassName}>
                Choisir<span className="sr-only"> {animeTitle(anime.title)} comme œuvre de départ</span>
              </Link>} />
          ))}
        </ul>
      )}

      {state.status === "success" && (state.result.page_info.current_page > 1 || state.result.page_info.has_next_page) && (
        <nav aria-label="Pagination de la recherche" className="mt-4 flex flex-wrap gap-3">
          <button
            type="button"
            className={secondaryButtonClassName}
            disabled={disabled || state.result.page_info.current_page <= 1}
            onClick={() => void loadPage(state.query, state.result.page_info.current_page - 1)}
          >
            Page précédente
          </button>
          <button
            type="button"
            className={secondaryButtonClassName}
            disabled={disabled || !state.result.page_info.has_next_page}
            onClick={() => void loadPage(state.query, state.result.page_info.current_page + 1)}
          >
            Page suivante
          </button>
        </nav>
      )}
    </section>
  );
}
