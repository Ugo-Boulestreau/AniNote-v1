"use client";

import { AlertDialog, Collapsible, Progress, Select } from "radix-ui";
import Check from "lucide-react/icons/check";
import Pencil from "lucide-react/icons/pencil";
import Trash from "lucide-react/icons/trash";
import { useId, useRef, useState } from "react";

import { AddSourceButton, SourceDialog } from "@/components/dossier/source-dialog";
import { SourceCard, SourceGroup } from "@/components/dossier/source-card";
import { useVisitedKeys } from "@/components/dossier/use-visited-keys";
import { NotesSection } from "@/components/notes/notes-section";
import { IconButton } from "@/components/ui/icon-button";
import { mutationMessage, type UpdateDossier } from "@/lib/notes";
import { createSource, deleteSource, setSourceReadStatus, updateSource } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { categoryLabels, groupSourcesByPlatform, platformLabels, sortSources, type Source } from "@/lib/sources";

type Dossier = components["schemas"]["Dossier"];
type AnimeEntry = Dossier["anime_entries"][number]["anime_entry"];
type Props = {
  dossier: Dossier;
  currentAnime: AnimeEntry | null;
  focusedSourceId?: number;
  onSourcesChange: (sources: Source[]) => void;
  onDossierChange: UpdateDossier;
};

const buttonClass = "rounded-lg border border-control-line bg-control px-3 py-2 text-sm font-medium hover:bg-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent disabled:opacity-50";

export function DossierDocumentation({ dossier, currentAnime, focusedSourceId, onSourcesChange, onDossierChange }: Props) {
  const headingId = useId();
  const Heading = currentAnime ? "h4" : "h2";
  const GroupHeading = currentAnime ? "h5" : "h3";
  const LinkHeading = currentAnime ? "h6" : "h4";
  const [platform, setPlatform] = useState("all");
  const [category, setCategory] = useState("all");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Source | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Source | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [readingSourceId, setReadingSourceId] = useState<number | null>(null);
  const [readError, setReadError] = useState<{ id: number; message: string } | null>(null);
  const { visited, visit } = useVisitedKeys<number>();
  const readStarted = useRef(false);
  const addButton = useRef<HTMLButtonElement>(null);
  const deleteStarted = useRef(false);
  const sources = dossier.sources ?? [];
  const contextSources = sources.filter((source) => (source.anime_entry_id ?? null) === (currentAnime?.id ?? null));
  const readCount = contextSources.filter((source) => source.is_read).length;
  const visibleSources = sortSources(contextSources.filter((source) =>
    (platform === "all" || source.platform === platform) && (category === "all" || source.category === category),
  ));
  const noteCountsBySource = new Map<number, number>();
  for (const { source_id: sourceId } of dossier.notes ?? []) {
    if (sourceId == null) continue;
    noteCountsBySource.set(sourceId, (noteCountsBySource.get(sourceId) ?? 0) + 1);
  }

  const sourceGroups = groupSourcesByPlatform(visibleSources);
  for (const group of sourceGroups.values()) {
    group.sort((a, b) => Number(Boolean(a.is_read)) - Number(Boolean(b.is_read)));
  }

  function contextLabel(source: Source | null) {
    const animeId = source ? source.anime_entry_id : currentAnime?.id;
    return dossier.anime_entries.find(({ anime_entry }) => anime_entry.id === animeId)?.anime_entry.title ?? "Dossier général";
  }

  function openForm(source: Source | null) {
    setEditing(source);
    setFormOpen(true);
  }

  async function saveSource(body: components["schemas"]["SourceBase"]) {
    const franchiseId = dossier.franchise.id;
    const source = editing
      ? await updateSource(franchiseId, editing.id, body)
      : await createSource(franchiseId, { ...body, anime_entry_id: currentAnime?.id ?? null });
    onSourcesChange(sortSources([...sources.filter((item) => item.id !== source.id), source]));
    // Montrer le résultat même si le classement a changé pendant l'édition.
    setPlatform("all");
    setCategory("all");
    setFormOpen(false);
  }

  async function toggleRead(source: Source) {
    if (readStarted.current) return;
    readStarted.current = true;
    setReadingSourceId(source.id);
    setReadError(null);
    try {
      const updated = await setSourceReadStatus(dossier.franchise.id, source.id, !source.is_read);
      onDossierChange((current) => ({
        ...current,
        sources: (current.sources ?? []).map((item) => item.id === updated.id
          ? { ...item, is_read: updated.is_read, updated_at: updated.updated_at } : item),
      }));
    } catch (error) {
      setReadError({ id: source.id, message: mutationMessage(error) });
    } finally {
      readStarted.current = false;
      setReadingSourceId(null);
    }
  }

  async function handleDelete() {
    if (!deleteTarget || deleteStarted.current) return;
    deleteStarted.current = true;
    setDeleting(true);
    setDeleteError("");
    try {
      await deleteSource(dossier.franchise.id, deleteTarget.id);
      onSourcesChange(sources.filter((source) => source.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (error) {
      setDeleteError(error instanceof TypeError ? "L’API locale est injoignable. Vérifiez que le backend est lancé."
        : error instanceof Error ? error.message : "Impossible de supprimer ce lien.");
    } finally {
      deleteStarted.current = false;
      setDeleting(false);
    }
  }

  const filters = [
    { label: "Filtrer par provenance", value: platform, onChange: setPlatform, options: { all: "Toutes les provenances", ...platformLabels } },
    { label: "Filtrer par sous-catégorie", value: category, onChange: setCategory, options: { all: "Toutes les sous-catégories", ...categoryLabels } },
  ];

  return (
    <section aria-labelledby={headingId} className="mt-4 rounded-xl border border-line bg-panel p-3 sm:p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Heading id={headingId} className="text-lg font-semibold tracking-tight">Documentation<span className="sr-only"> {currentAnime ? `de ${currentAnime.title}` : "du dossier"}</span></Heading>
        </div>
        <AddSourceButton ref={addButton} onClick={() => openForm(null)} />
      </div>
      {contextSources.length > 0 && (
        <div className="mt-3 space-y-1.5">
          <p className="text-xs text-muted">{readCount} / {contextSources.length} sources lues</p>
          <Progress.Root value={readCount} max={contextSources.length} aria-label="Progression de lecture des sources"
            getValueLabel={(value, max) => `${value} sur ${max}`}
            className="h-2 overflow-hidden rounded-full bg-control">
            <Progress.Indicator className="h-full rounded-full bg-emerald-400/70 motion-safe:transition-[width]"
              style={{ width: `${readCount / contextSources.length * 100}%` }} />
          </Progress.Root>
        </div>
      )}
      {contextSources.length > 0 && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          {filters.map((filter) => (
            <Select.Root key={filter.label} value={filter.value} onValueChange={filter.onChange}>
              <Select.Trigger aria-label={filter.label} className={`${buttonClass} flex w-full items-center justify-between gap-3 sm:w-auto`}>
                <Select.Value /><Select.Icon aria-hidden>⌄</Select.Icon>
              </Select.Trigger>
              <Select.Portal>
                <Select.Content position="popper" sideOffset={5} className="z-50 max-h-64 min-w-(--radix-select-trigger-width) overflow-auto rounded-lg border border-control-line bg-control p-1 shadow-xl">
                  <Select.Viewport>
                    {Object.entries(filter.options).map(([value, label]) => (
                      <Select.Item key={value} value={value} className="cursor-pointer rounded-md px-3 py-2.5 text-sm outline-none data-highlighted:bg-hover data-highlighted:text-accent">
                        <Select.ItemText>{label}</Select.ItemText>
                      </Select.Item>
                    ))}
                  </Select.Viewport>
                </Select.Content>
              </Select.Portal>
            </Select.Root>
          ))}
        </div>
      )}
      {contextSources.length === 0 ? (
        <p className="mt-3 rounded-lg border border-dashed border-line p-3 text-sm leading-6 text-muted">
          Aucun lien pour le moment. Ajoutez une publication, un article ou une vidéo pour commencer votre documentation.
        </p>
      ) : visibleSources.length === 0 ? (
        <div className="mt-5 text-sm text-muted">
          <p>Aucun lien ne correspond à ces filtres.</p>
          <button type="button" onClick={() => { setPlatform("all"); setCategory("all"); }} className="mt-3 text-accent underline underline-offset-4">Réinitialiser les filtres</button>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          {Array.from(sourceGroups, ([platform, group]) => (
            <SourceGroup key={platform} platform={platform} heading={GroupHeading} count={group.length}>
              {group.map((source) => (
                <SourceCard key={source.id} source={source} heading={LinkHeading}
                  error={readError?.id === source.id ? readError.message : undefined}
                  actions={<>
                      <IconButton icon={Check}
                        label={source.is_read ? `Marquer « ${source.title} » comme non lu` : `Marquer « ${source.title} » comme lu`}
                        title={source.is_read ? "Marquer comme non lu" : "Marquer comme lu"}
                        disabled={readingSourceId !== null} aria-busy={readingSourceId === source.id}
                        onClick={() => void toggleRead(source)} />
                      <IconButton icon={Pencil} label={`Modifier ${source.title}`} title="Modifier le lien" onClick={() => openForm(source)} />
                      <IconButton icon={Trash} label={`Supprimer ${source.title}`} title="Supprimer le lien" tone="danger"
                        onClick={() => { setDeleteError(""); setDeleteTarget(source); }} />
                  </>}>
                  <Collapsible.Root data-source-notes defaultOpen={source.id === focusedSourceId}
                    onOpenChange={(open) => { if (open) visit(source.id); }}
                    className="mt-2 cursor-auto border-t border-line pt-2">
                    <Collapsible.Trigger className="rounded px-2 py-1 text-xs font-medium text-accent hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent">
                      Notes sur cette source ({noteCountsBySource.get(source.id) ?? 0})
                    </Collapsible.Trigger>
                    <Collapsible.Content forceMount={visited.has(source.id) || source.id === focusedSourceId || undefined}
                      className="data-[state=closed]:hidden">
                      <NotesSection dossier={dossier} animeEntryId={source.anime_entry_id ?? null} sourceId={source.id} onChange={onDossierChange} />
                    </Collapsible.Content>
                  </Collapsible.Root>
                </SourceCard>
              ))}
            </SourceGroup>
          ))}
        </div>
      )}
      <SourceDialog open={formOpen} onOpenChange={(open) => { if (!saving) setFormOpen(open); }}
        returnFocus={() => addButton.current?.focus()} form={{
          source: editing, contextLabel: contextLabel(editing), onSave: saveSource, onBusyChange: setSaving,
        }} />
      <AlertDialog.Root open={deleteTarget !== null} onOpenChange={(open) => { if (!open && !deleting) setDeleteTarget(null); }}>
        <AlertDialog.Portal>
          <AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
          <AlertDialog.Content onCloseAutoFocus={(event) => { event.preventDefault(); addButton.current?.focus(); }}
            className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl border border-control-line bg-panel p-6 shadow-2xl">
            <AlertDialog.Title className="text-xl font-semibold">Supprimer ce lien ?</AlertDialog.Title>
            <AlertDialog.Description className="mt-3 break-words text-sm leading-7 text-muted">« {deleteTarget?.title} » sera retiré de Documentation.</AlertDialog.Description>
            {deleteError && <p role="alert" className="mt-4 text-sm leading-6 text-danger">{deleteError}</p>}
            <div className="mt-6 flex flex-wrap justify-end gap-3">
              <AlertDialog.Cancel asChild><button type="button" disabled={deleting} className={buttonClass}>Annuler</button></AlertDialog.Cancel>
              <AlertDialog.Action asChild><button type="button" disabled={deleting} onClick={(event) => { event.preventDefault(); void handleDelete(); }}
                className="rounded-lg border border-danger/40 bg-danger/15 px-4 py-2.5 text-sm font-semibold text-danger hover:bg-danger/25 disabled:opacity-50">{deleting ? "Suppression…" : "Supprimer le lien"}</button></AlertDialog.Action>
            </div>
          </AlertDialog.Content>
        </AlertDialog.Portal>
      </AlertDialog.Root>
    </section>
  );
}
