"use client";

import { Badge, Button } from "@radix-ui/themes";
import Image from "next/image";
import RefreshCw from "lucide-react/icons/refresh-cw";
import { useCallback, useEffect, useRef, useState } from "react";

import { AnimeKeyframeLink } from "@/components/anime/anime-keyframe-link";
import { animeStatusLabel } from "@/lib/anime";
import { initializeAnimeDetails, refreshAnimeDetails } from "@/lib/api/client";
import type { UpdateDossier } from "@/lib/notes";
import type { components } from "@/lib/api/schema";

type AnimeEntry = components["schemas"]["AnimeEntry"];
const seasonLabels: Record<string, string> = {
  WINTER: "Hiver", SPRING: "Printemps", SUMMER: "Été", FALL: "Automne",
};

export function AnimeDetails({ anime, franchiseId, onChange }: {
  anime: AnimeEntry; franchiseId: number; onChange: UpdateDossier;
}) {
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [failedImage, setFailedImage] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const refreshStarted = useRef(false);
  const updateDetails = useCallback((saved: AnimeEntry) => {
    onChange((dossier) => ({
      ...dossier,
      franchise: dossier.franchise.root_anilist_id === saved.anilist_id && saved.details?.cover_image
        ? { ...dossier.franchise, default_cover_image: saved.details.cover_image }
        : dossier.franchise,
      anime_entries: dossier.anime_entries.map((included) =>
        included.anime_entry.id === saved.id ? { ...included, anime_entry: { ...included.anime_entry, details: saved.details } } : included),
    }));
  }, [onChange]);

  async function refreshDetails() {
    if (refreshStarted.current) return;
    refreshStarted.current = true; setRefreshing(true); setError("");
    try {
      updateDetails(await refreshAnimeDetails(franchiseId, anime.id));
      setFailedImage(null);
    } catch (caught) {
      setError(caught instanceof TypeError ? "L’API locale est injoignable. Les données enregistrées sont conservées."
        : caught instanceof Error && caught.name !== "TimeoutError" ? caught.message
        : "L’actualisation n’a pas pu être confirmée. Rechargez le dossier pour vérifier les détails enregistrés.");
    } finally { refreshStarted.current = false; setRefreshing(false); }
  }

  useEffect(() => {
    if (anime.details != null) return;
    let active = true;

    initializeAnimeDetails(franchiseId, anime.id)
      .then((saved) => {
        if (active) updateDetails(saved);
      })
      .catch((error: unknown) => {
        if (!active) return;
        const message = error instanceof DOMException && error.name === "TimeoutError" ? "Le chargement des détails a pris trop de temps."
          : error instanceof TypeError ? "L’API locale est injoignable."
          : error instanceof Error ? error.message : "Les détails AniList sont indisponibles.";
        setError(message);
      });

    // L’écriture initiale continue si l’onglet se ferme ; seule l’interface se désabonne.
    return () => { active = false; };
  }, [anime.id, anime.details, franchiseId, updateDetails, attempt]);

  const detail = anime.details;
  const loading = detail == null && !error;
  const season = detail?.season ? seasonLabels[detail.season] ?? detail.season : null;
  const release = [season, detail?.year].filter((value) => value != null).join(" ");
  const image = detail?.cover_image;
  const fields: { label: string; value: string | number }[] = [
    { label: "Format", value: detail?.format ?? anime.format ?? "—" },
    { label: "Épisodes", value: detail?.episodes ?? "—" },
    { label: "Statut", value: animeStatusLabel(detail?.status) },
    { label: "Saison", value: release || "—" },
    { label: "Score AniList", value: detail?.average_score != null ? `${detail.average_score}/100` : "—" },
    { label: (detail?.studios?.length ?? 0) > 1 ? "Studios" : "Studio", value: detail?.studios?.join(", ") || "—" },
  ];

  return <article aria-label={`Fiche de ${anime.title}`} aria-busy={loading || refreshing} className="flex items-start gap-3 py-2 sm:gap-4">
    <div className="flex h-30 w-20 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-line bg-panel sm:h-36 sm:w-24">
      {image && image !== failedImage
        ? <Image src={image} alt={`Affiche de ${anime.title}`} width={96} height={144} unoptimized
            loading="lazy" referrerPolicy="no-referrer" className="size-full object-cover object-top" onError={() => setFailedImage(image)} />
        : !loading && <span className="px-2 text-center text-xs text-muted">Affiche indisponible</span>}
    </div>
    <div className="min-w-0 flex-1">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="min-w-0 break-words text-base font-semibold tracking-tight">{anime.title}</h3>
        <Button type="button" size="1" variant="soft" disabled={loading || refreshing}
          aria-label={`Actualiser les détails AniList de ${anime.title}`} title="Récupérer les détails récents depuis AniList"
          onClick={() => void refreshDetails()}>
          <RefreshCw size={14} aria-hidden="true" className={refreshing ? "animate-spin" : undefined} />
          {refreshing ? "Actualisation…" : "Actualiser"}
        </Button>
      </div>
      <dl className="mt-3 grid gap-x-4 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-6">
        {fields.map(({ label, value }) => <div key={label} className="min-w-0">
          <dt className="text-xs text-muted">{label}</dt>
          <dd className="mt-1 break-words font-medium">{value}</dd>
        </div>)}
      </dl>
      {detail && <div className="mt-3">
        <p className="text-xs text-muted">Genres</p>
        {detail.genres?.length ? <ul aria-label="Genres" className="mt-1 flex flex-wrap gap-1.5">
          {detail.genres.map((genre) => <li key={genre} className="min-w-0 max-w-full">
            <Badge size="1" color="violet" variant="soft" className="max-w-full whitespace-normal break-words">{genre}</Badge>
          </li>)}
        </ul> : <p className="mt-1 text-sm text-muted">Non renseignés</p>}
      </div>}
      <AnimeKeyframeLink title={detail?.title ?? null} />
      {error && <div className="mt-3 flex flex-wrap items-center gap-2">
        <p role="alert" className="text-xs text-danger">{error} Vos notes et votre staff restent accessibles.</p>
        <Button type="button" size="1" variant="soft" disabled={refreshing} onClick={() => {
          if (anime.details != null) void refreshDetails();
          else { setError(""); setAttempt((value) => value + 1); }
        }}>Réessayer</Button>
      </div>}
    </div>
  </article>;
}
