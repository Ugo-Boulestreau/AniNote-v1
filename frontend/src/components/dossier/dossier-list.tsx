"use client";

import Link from "next/link";
import { AspectRatio } from "radix-ui";
import { Button, Select } from "@radix-ui/themes";
import { DossierSearchField } from "@/components/dossier/dossier-search-field";
import { useEffect, useId, useState } from "react";
import { DossierRemove } from "@/components/dossier/dossier-remove";
import { DossierCoverImage } from "@/components/dossier/dossier-cover";
import { DossierDocumentationStatus } from "@/components/dossier/dossier-documentation-status";
import { CaptureInboxImport } from "@/components/dossier/capture-inbox-import";

import { listDossiers } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { galleryGroups, dossierGalleryGroup, filterDossiersBySeason, gallerySeasonOptions } from "@/lib/dossier-gallery";

type ListState =
  | { status: "loading" }
  | { status: "success"; dossiers: components["schemas"]["DossierSummary"][] }
  | { status: "error"; message: string };

const dateFormatter = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function DossierList() {
  const id = useId();
  const [state, setState] = useState<ListState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [season, setSeason] = useState("all");
  const isLoading = state.status === "loading";

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10_000);
    let active = true;

    listDossiers(controller.signal)
      .then((dossiers) => {
        if (active) setState({ status: "success", dossiers });
      })
      .catch((error: unknown) => {
        if (!active) return;
        let message = "Impossible de lire la liste des dossiers.";
        if (controller.signal.aborted) {
          message = "La lecture des dossiers a pris trop de temps. Réessayez.";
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
  }, [attempt]);

  const dossiers = state.status === "success" ? state.dossiers : null;
  const seasonOptions = gallerySeasonOptions(dossiers ?? []);
  const seasonDossiers = filterDossiersBySeason(dossiers ?? [], season);

  return <DossierSearchField dossiers={seasonDossiers}>{({ field, results: visibleDossiers, hasQuery, clear }) => (
    <section aria-labelledby="dossiers-title" className="rounded-xl border border-line bg-panel p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="dossiers-title" className="text-lg font-semibold tracking-tight">Vos dossiers de franchises</h2>
        </div>
        {dossiers && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
          <CaptureInboxImport dossiers={dossiers} />
          {dossiers.length === 0 && <span className="text-xs text-muted">Créez un dossier pour activer l’import.</span>}
          {dossiers.length > 0 && <>
          <div className="w-56 min-w-0 max-w-full">
            {field}
          </div>
          <div className="min-w-0 max-w-full">
            <label htmlFor={`${id}-season`} className="sr-only">Saison de diffusion</label>
            <Select.Root size="1" value={season} onValueChange={setSeason}>
              <Select.Trigger id={`${id}-season`} className="min-w-44 max-w-full" />
              <Select.Content>
                <Select.Item value="all">Toutes les saisons</Select.Item>
                {seasonOptions.map((option) => <Select.Item key={option.value} value={option.value}>{option.label}</Select.Item>)}
                <Select.Item value="unknown">Saison non renseignée</Select.Item>
              </Select.Content>
            </Select.Root>
          </div>
          {(hasQuery || season !== "all") && <Button type="button" size="1" variant="soft" onClick={() => { clear(); setSeason("all"); }}>Réinitialiser</Button>}
          </>}
        </div>}
      </div>

      <p role="status" className="mt-4 text-sm text-muted">
        {isLoading && "Chargement des dossiers…"}
      </p>
      {state.status === "error" && <div className="mt-3 flex flex-wrap items-center gap-3">
        <p role="alert" className="text-sm text-danger">{state.message}</p>
        <Button type="button" size="1" variant="soft" onClick={() => {
          setState({ status: "loading" }); setAttempt((previous) => previous + 1);
        }}>Réessayer</Button>
      </div>}
      {dossiers?.length === 0 && (
        <p className="mt-3 text-sm leading-7 text-muted">Aucun dossier pour le moment. Utilisez la recherche ci-dessus pour en créer un.</p>
      )}
      {dossiers && dossiers.length > 0 && (
        <>
          {visibleDossiers.length === 0 && <p className="mt-4 text-sm text-muted">Aucun dossier ne correspond à ces filtres.</p>}
          {galleryGroups.map((group) => {
            const entries = visibleDossiers.filter((dossier) => dossierGalleryGroup(dossier) === group.id);
            if (entries.length === 0) return null;
            return <section key={group.id} aria-labelledby={group.label ? `${id}-${group.id}` : undefined} className="mt-5 border-t border-line pt-3">
              {group.label && <h3 id={`${id}-${group.id}`} className="text-base font-semibold text-accent">{group.label} <span className="text-xs font-normal text-muted">({entries.length})</span></h3>}
              <ul className="mt-3 grid grid-cols-[repeat(auto-fill,10rem)] gap-3">
          {entries.map(({ franchise, anime_entry_count, documentation_statuses }) => (
            <li key={franchise.id} className="relative flex min-w-0 flex-col">
              <Link
                href={`/dossiers/${franchise.id}`}
                prefetch={false}
                className="group flex flex-1 flex-col overflow-hidden rounded-xl border border-line bg-control transition-colors hover:border-accent/65 hover:bg-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent"
              >
                <div aria-hidden="true" className="overflow-hidden border-b border-line">
                  <AspectRatio.Root ratio={9 / 10} className="flex items-center justify-center bg-linear-to-br from-action/45 via-control to-panel">
                    <DossierCoverImage franchise={franchise} objectPosition="bottom" />
                  </AspectRatio.Root>
                </div>
                <div className="flex flex-1 flex-col gap-1.5 p-2">
                  <h4 className="break-words text-sm leading-snug font-semibold">{franchise.name}</h4>
                  <p className="text-xs text-muted">
                    {anime_entry_count === 1 ? "1 œuvre" : `${anime_entry_count} œuvres`}
                  </p>
                  <div className="mt-auto flex items-end justify-between gap-2 border-t border-line pt-2">
                    <p className="text-xs leading-5 text-muted">
                      Modifié le<br />
                      <time dateTime={franchise.updated_at}>{dateFormatter.format(new Date(franchise.updated_at))}</time>
                    </p>
                    <span aria-hidden="true" className="text-sm font-medium text-accent">→</span>
                  </div>
                  <DossierDocumentationStatus statuses={documentation_statuses} />
                </div>
              </Link>
              <div className="absolute top-2 right-2">
                <DossierRemove franchise={franchise} compact onDeleted={() => {
                  setState((current) => current.status === "success"
                    ? { ...current, dossiers: current.dossiers.filter((item) => item.franchise.id !== franchise.id) }
                    : current);
                }} />
              </div>
            </li>
          ))}
              </ul>
            </section>;
          })}
        </>
      )}
    </section>
  )}</DossierSearchField>;
}
