"use client";

import { Button, Select, TextField, Theme } from "@radix-ui/themes";
import Download from "lucide-react/icons/download";
import { Dialog } from "radix-ui";
import { useEffect, useId, useRef, useState } from "react";

import { getDossier, importCapture, syncCaptureInbox } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type Capture = components["schemas"]["CaptureInboxItem"];
type CaptureRow = { item: Capture; title: string; error: string };
type DossierSummary = components["schemas"]["DossierSummary"];

const dateFormatter = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function CaptureInboxImport({ dossiers }: { dossiers: DossierSummary[] }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [dialogBoundary, setDialogBoundary] = useState<HTMLDivElement | null>(null);
  const [dossierId, setDossierId] = useState(() => String(dossiers[0]?.franchise.id ?? ""));
  const [animeEntryId, setAnimeEntryId] = useState("general");
  const [works, setWorks] = useState<{
    dossierId: string; entries: components["schemas"]["IncludedAnimeEntry"][]; error: string;
  } | null>(null);
  const [worksAttempt, setWorksAttempt] = useState(0);
  const [captures, setCaptures] = useState<CaptureRow[] | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState("");
  const [syncInfo, setSyncInfo] = useState("");
  const [acknowledgementWarning, setAcknowledgementWarning] = useState("");
  const [importingId, setImportingId] = useState<string | null>(null);
  const syncStarted = useRef(false);
  const importStarted = useRef(false);

  const selectedDossierId = dossiers.some(({ franchise }) => String(franchise.id) === dossierId)
    ? dossierId
    : String(dossiers[0]?.franchise.id ?? "");
  const busy = syncing || importingId !== null;
  const destination = works?.dossierId === selectedDossierId ? works : null;
  const destinationReady = destination !== null && !destination.error;

  useEffect(() => {
    if (!open || !selectedDossierId) return;
    const controller = new AbortController();
    let active = true;
    getDossier(Number(selectedDossierId), AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]))
      .then((dossier) => {
        if (active) {
          setWorks({ dossierId: selectedDossierId, entries: dossier.anime_entries, error: "" });
          setAnimeEntryId((current) => dossier.anime_entries.some(({ anime_entry }) => String(anime_entry.id) === current)
            ? current : "general");
        }
      })
      .catch(() => {
        if (active) setWorks({ dossierId: selectedDossierId, entries: [], error: "Impossible de lire les œuvres du dossier. Réessayez." });
      });
    return () => { active = false; controller.abort(); };
  }, [open, selectedDossierId, worksAttempt]);

  async function synchronize() {
    if (syncStarted.current || importStarted.current) return;
    syncStarted.current = true;
    setSyncing(true);
    setSyncError("");
    setSyncInfo("");
    try {
      const result = await syncCaptureInbox();
      setCaptures((current) => {
        const previous = new Map(current?.map((row) => [row.item.id, row]));
        return result.captures.map((item) => ({
          item,
          title: previous.get(item.id)?.title ?? item.label,
          error: "",
        }));
      });
      if (result.acknowledged_imports > 0) {
        setAcknowledgementWarning("");
        setSyncInfo(
          `${result.acknowledged_imports} capture${result.acknowledged_imports === 1 ? "" : "s"} déjà importée${result.acknowledged_imports === 1 ? "" : "s"} retirée${result.acknowledged_imports === 1 ? "" : "s"} de la boîte.`,
        );
      }
    } catch (caught) {
      const message = caught instanceof TypeError
        ? "Impossible de joindre l’API locale. Vérifiez que le backend est lancé."
        : caught instanceof Error && caught.name === "TimeoutError"
          ? "La synchronisation a dépassé le délai maximal. Vous pouvez réessayer."
          : caught instanceof Error ? caught.message : "Impossible de synchroniser la boîte de captures.";
      setSyncError(message);
    } finally {
      syncStarted.current = false;
      setSyncing(false);
    }
  }

  async function importOne(row: CaptureRow) {
    if (importStarted.current || syncStarted.current || !selectedDossierId || !destinationReady || !row.title.trim()) return;
    importStarted.current = true;
    setImportingId(row.item.id);
    setSyncError("");
    setCaptures((current) => current?.map((item) => item.item.id === row.item.id ? { ...item, error: "" } : item) ?? null);
    try {
      const result = await importCapture(row.item.id, Number(selectedDossierId), row.title.trim(),
        animeEntryId === "general" ? null : Number(animeEntryId));
      setCaptures((current) => current?.filter((item) => item.item.id !== row.item.id) ?? null);
      if (result.acknowledgement_pending) {
        setAcknowledgementWarning(
          "La source a été enregistrée, mais la suppression de la capture dans la boîte n’a pas été confirmée. Synchronisez à nouveau pour réessayer ; le reçu local empêchera tout doublon.",
        );
      }
    } catch (caught) {
      const message = caught instanceof TypeError || (caught instanceof Error && caught.name === "TimeoutError")
        ? "La réponse n’a pas été confirmée. L’import peut déjà être enregistré ; réessayez ou synchronisez la boîte, le reçu local évite les doublons."
        : caught instanceof Error ? caught.message : "Impossible d’importer cette capture.";
      setCaptures((current) => current?.map((item) => item.item.id === row.item.id ? { ...item, error: message } : item) ?? null);
    } finally {
      importStarted.current = false;
      setImportingId(null);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={(value) => {
      if (!busy && !syncStarted.current && !importStarted.current) {
        setOpen(value);
        if (value) { setSyncError(""); setWorks(null); }
      }
    }}>
      <Dialog.Trigger asChild>
        <Button type="button" size="1" variant="soft" disabled={dossiers.length === 0}
          title={dossiers.length === 0 ? "Créez d’abord un dossier pour importer une capture." : undefined}>
          <Download size={15} aria-hidden="true" />
          Importer des captures
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
        <Theme asChild hasBackground={false} className="font-sans text-sm text-main">
          <Dialog.Content
            ref={setDialogBoundary}
            aria-busy={busy}
            className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-2xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-control p-4 shadow-xl sm:p-5"
          >
            <Dialog.Title className="text-lg font-semibold">Importer des captures</Dialog.Title>
            <Dialog.Description className="mt-1 text-sm leading-6 text-muted">
              Choisissez un dossier puis une œuvre, ou sa Documentation générale. Vous pouvez corriger le titre des liens avant l’import.
            </Dialog.Description>

            <div className="mt-4">
              <label htmlFor={`${id}-dossier`} className="mb-1.5 block text-sm font-medium">Dossier de destination</label>
              <Select.Root value={selectedDossierId} onValueChange={(value) => {
                setDossierId(value); setAnimeEntryId("general"); setWorks(null);
              }} disabled={busy}>
                <Select.Trigger id={`${id}-dossier`} className="w-full" aria-label="Dossier de destination" />
                <Select.Content
                  container={dialogBoundary}
                  position="popper"
                  sideOffset={5}
                  collisionBoundary={dialogBoundary}
                  collisionPadding={8}
                >
                  {dossiers.map(({ franchise }) => (
                    <Select.Item key={franchise.id} value={String(franchise.id)}>{franchise.name}</Select.Item>
                  ))}
                </Select.Content>
              </Select.Root>
            </div>

            <div className="mt-3">
              <label htmlFor={`${id}-work`} className="mb-1.5 block text-sm font-medium">Œuvre de destination</label>
              <Select.Root value={animeEntryId} onValueChange={setAnimeEntryId} disabled={busy || !destinationReady}>
                <Select.Trigger id={`${id}-work`} className="w-full" aria-label="Œuvre de destination" />
                <Select.Content container={dialogBoundary} position="popper" sideOffset={5}
                  collisionBoundary={dialogBoundary} collisionPadding={8}>
                  <Select.Item value="general">Documentation générale du dossier</Select.Item>
                  {destination?.entries.map(({ anime_entry: anime }) => (
                    <Select.Item key={anime.id} value={String(anime.id)}>{anime.title}</Select.Item>
                  ))}
                </Select.Content>
              </Select.Root>
              {!destination && <p role="status" className="mt-2 text-xs text-muted">Chargement des œuvres…</p>}
              {destination?.error && <div className="mt-2 flex flex-wrap items-center gap-2">
                <p role="alert" className="text-xs text-danger">{destination.error}</p>
                <Button type="button" size="1" variant="soft" disabled={busy}
                  onClick={() => { setWorks(null); setWorksAttempt((value) => value + 1); }}>Réessayer</Button>
              </div>}
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-medium">Liens en attente</h3>
              <Button type="button" size="1" variant="soft" disabled={busy} onClick={() => void synchronize()}>
                {syncing ? "Synchronisation…" : "Synchroniser la boîte"}
              </Button>
            </div>

            {syncError && <p role="alert" className="mt-3 text-sm text-danger">{syncError}</p>}
            {syncInfo && <p role="status" className="mt-3 text-sm text-muted">{syncInfo}</p>}
            {acknowledgementWarning && <p role="status" className="mt-3 rounded-lg border border-warning-line bg-warning-panel p-3 text-sm text-warning">{acknowledgementWarning}</p>}
            {captures === null && !syncing && (
              <p className="mt-3 text-sm text-muted">Synchronisez la boîte pour afficher les liens en attente.</p>
            )}
            {captures?.length === 0 && (
              <p className="mt-3 text-sm text-muted">Aucune capture en attente.</p>
            )}
            {captures && captures.length > 0 && (
              <ul className="mt-3 space-y-3">
                {captures.map((row) => {
                  const fieldId = `${id}-title-${row.item.id}`;
                  const importing = importingId === row.item.id;
                  return (
                    <li key={row.item.id} className="min-w-0 rounded-lg border border-line bg-panel p-3">
                      <p className="break-all text-xs leading-5 text-muted">
                        <a href={row.item.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-main">
                          {row.item.url}
                        </a>
                      </p>
                      <p className="mt-1 text-xs text-muted">
                        Capturé le <time dateTime={row.item.created_at}>{dateFormatter.format(new Date(row.item.created_at))}</time>
                      </p>
                      <div className="mt-3 flex flex-wrap items-end gap-2">
                        <div className="min-w-0 flex-1">
                          <label htmlFor={fieldId} className="mb-1 block text-xs font-medium">Titre du lien</label>
                          <TextField.Root id={fieldId} value={row.title} disabled={busy} onChange={(event) => {
                            const title = event.target.value;
                            setCaptures((current) => current?.map((item) => item.item.id === row.item.id
                              ? { ...item, title, error: "" } : item) ?? null);
                          }} />
                        </div>
                        <Button type="button" size="2" disabled={busy || !destinationReady || !row.title.trim()} onClick={() => void importOne(row)}>
                          {importing ? "Import…" : "Importer"}
                        </Button>
                      </div>
                      {row.error && <p role="alert" className="mt-2 text-sm text-danger">{row.error}</p>}
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="mt-5 flex justify-end">
              <Dialog.Close asChild>
                <Button type="button" variant="soft" disabled={busy}>Fermer</Button>
              </Dialog.Close>
            </div>
          </Dialog.Content>
        </Theme>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
