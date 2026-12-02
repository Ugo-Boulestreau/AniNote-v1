"use client";

import Image from "next/image";
import { Dialog, Tabs } from "radix-ui";
import { Select, TextField, Theme } from "@radix-ui/themes";
import Pencil from "lucide-react/icons/pencil";
import { useEffect, useId, useRef, useState, type SubmitEvent } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { apiBaseUrl, initializeAnimeDetails, setDossierCover, uploadDossierCover } from "@/lib/api/client";
import { mutationMessage, type Dossier, type UpdateDossier } from "@/lib/notes";

function useDossierAnimeCover(dossier: Dossier, anilistId: number | null, onChange: UpdateDossier) {
  const [result, setResult] = useState<{ id: number; url: string | null; error: string } | null>(null);
  const selected = dossier.anime_entries.find((entry) => entry.anime_entry.anilist_id === anilistId);
  const selectedDetails = selected?.anime_entry.details;
  const selectedEntryId = selected?.anime_entry.id;
  const hasDetails = selectedDetails !== null && selectedDetails !== undefined;
  useEffect(() => {
    if (anilistId === null || selectedEntryId === undefined || hasDetails) return;
    let active = true;
    initializeAnimeDetails(dossier.franchise.id, selectedEntryId)
      .then((anime) => {
        if (!active) return;
        onChange((current) => ({
          ...current,
          franchise: current.franchise.root_anilist_id === anime.anilist_id && anime.details?.cover_image
            ? { ...current.franchise, default_cover_image: anime.details.cover_image }
            : current.franchise,
          anime_entries: current.anime_entries.map((entry) => entry.anime_entry.id === anime.id
            ? { ...entry, anime_entry: { ...entry.anime_entry, details: anime.details } }
            : entry),
        }));
        setResult({ id: anilistId, url: anime.details?.cover_image ?? null, error: "" });
      })
      .catch(() => { if (active) setResult({ id: anilistId, url: null, error: "L’affiche n’a pas pu être lue depuis la base. Réessayez." }); });
    return () => { active = false; };
  }, [anilistId, dossier.franchise.id, selectedEntryId, hasDetails, onChange]);
  return {
    url: hasDetails ? selectedDetails?.cover_image ?? null : result?.id === anilistId ? result.url : null,
    error: result?.id === anilistId ? result.error : "",
    loading: anilistId !== null && selectedEntryId !== undefined && !hasDetails && result?.id !== anilistId,
  };
}

export function DossierCoverImage({ franchise, objectPosition = "top" }: {
  franchise: Dossier["franchise"];
  objectPosition?: "top" | "bottom";
}) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const cover = franchise.cover_image ?? franchise.default_cover_image;
  const src = cover?.startsWith("/") ? `${apiBaseUrl}${cover}` : cover;
  return <div className="relative flex size-full items-center justify-center overflow-hidden bg-linear-to-br from-action/30 via-control to-panel">
    {src && src !== failedSrc
      ? <Image key={src} src={src} alt={`Couverture de ${franchise.name}`} fill unoptimized sizes="(max-width: 640px) 100vw, 360px"
          loading="lazy" referrerPolicy="no-referrer" className={`object-cover ${objectPosition === "bottom" ? "object-bottom" : "object-top"}`} onError={() => setFailedSrc(src)} />
      : <span aria-hidden="true" className="text-3xl font-semibold text-accent">{franchise.name.slice(0, 1).toLocaleUpperCase("fr-FR")}</span>}
  </div>;
}

export function DossierCoverEditor({ dossier, disabled, onChange, onSavingChange }: {
  dossier: Dossier; disabled: boolean; onChange: UpdateDossier; onSavingChange: (saving: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  return <div className="relative h-32 w-24 shrink-0 overflow-hidden rounded-lg border border-line">
    <DossierCoverImage franchise={dossier.franchise} />
    <Dialog.Root open={open} onOpenChange={(value) => { if (!saving) setOpen(value); }}>
      <Dialog.Trigger asChild><IconButton icon={Pencil} label="Modifier la couverture du dossier" disabled={disabled}
        className="absolute right-1 bottom-1 border border-line bg-canvas/90" /></Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
        <Theme asChild hasBackground={false} className="font-sans text-sm text-main">
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl">
          <Dialog.Title className="text-lg font-semibold">Couverture du dossier</Dialog.Title>
          <Dialog.Description className="mt-1 text-sm text-muted">Choisissez une affiche, importez un fichier ou collez une URL. Par défaut, l’affiche est celle de l’anime de départ.</Dialog.Description>
          <CoverForm dossier={dossier} onChange={onChange} onSavingChange={(value) => { setSaving(value); onSavingChange(value); }} onClose={() => setOpen(false)} />
        </Dialog.Content>
        </Theme>
      </Dialog.Portal>
    </Dialog.Root>
  </div>;
}

function CoverForm({ dossier, onChange, onSavingChange, onClose }: {
  dossier: Dossier; onChange: UpdateDossier; onSavingChange: (saving: boolean) => void; onClose: () => void;
}) {
  const inputId = useId();
  const [mode, setMode] = useState("work");
  const [selectedId, setSelectedId] = useState(String(dossier.anime_entries[0]?.anime_entry.anilist_id ?? ""));
  const [url, setUrl] = useState(dossier.franchise.cover_image?.startsWith("http") ? dossier.franchise.cover_image : "");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const selectedCover = useDossierAnimeCover(
    dossier, mode === "work" && selectedId ? Number(selectedId) : null, onChange,
  );

  async function save(reset = false) {
    if (started.current) return;
    if (!reset && mode === "file" && (!file || file.size > 5 * 1024 * 1024)) {
      setError("Choisissez une image PNG, JPEG ou WebP de 5 Mo maximum."); return;
    }
    started.current = true; setBusy(true); onSavingChange(true); setError("");
    try {
      const updated = !reset && mode === "file" && file
        ? await uploadDossierCover(dossier.franchise.id, file)
        : await setDossierCover(dossier.franchise.id, reset ? null : mode === "work" ? selectedCover.url : url.trim());
      onChange((current) => ({ ...current, franchise: updated.franchise }));
      onClose();
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); onSavingChange(false); }
  }

  function submit(event: SubmitEvent<HTMLFormElement>) { event.preventDefault(); void save(); }
  return <form onSubmit={submit} className="mt-4">
    <fieldset disabled={busy}>
      <Tabs.Root value={mode} onValueChange={setMode}>
        <Tabs.List aria-label="Origine de la couverture" className="mb-4 flex gap-1 border-b border-line">
          {[["work", "Œuvre"], ["file", "Fichier"], ["url", "URL"]].map(([value, label]) => <Tabs.Trigger key={value} value={value!}
            className="border-b-2 border-transparent px-3 py-2 text-sm data-[state=active]:border-accent data-[state=active]:text-accent">{label}</Tabs.Trigger>)}
        </Tabs.List>
        <Tabs.Content value="work">
          <label htmlFor={`${inputId}-work`} className="mb-2 block text-sm">Œuvre du dossier</label>
          <Select.Root value={selectedId} onValueChange={setSelectedId} disabled={busy}>
            <Select.Trigger id={`${inputId}-work`} className="w-full" />
            <Select.Content>{dossier.anime_entries.map(({ anime_entry: anime }) => <Select.Item key={anime.id} value={String(anime.anilist_id)}>{anime.title}</Select.Item>)}</Select.Content>
          </Select.Root>
          {selectedCover.loading && <p role="status" className="mt-2 text-sm text-muted">Chargement de l’affiche…</p>}
          {selectedCover.error && <p role="alert" className="mt-2 text-sm text-danger">{selectedCover.error}</p>}
          {selectedCover.url && <div className="relative mx-auto mt-3 h-36 w-24 overflow-hidden rounded-md"><Image src={selectedCover.url} alt="Affiche de l’œuvre sélectionnée" fill unoptimized className="object-cover" referrerPolicy="no-referrer" /></div>}
          {!selectedCover.loading && !selectedCover.url && !selectedCover.error && <p className="mt-2 text-sm text-muted">Cette œuvre n’a pas d’affiche disponible.</p>}
        </Tabs.Content>
        <Tabs.Content value="file">
          <label htmlFor={`${inputId}-file`} className="mb-2 block text-sm">Image sur mon ordinateur</label>
          <input id={`${inputId}-file`} type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="w-full min-w-0 text-sm file:mr-2 file:rounded-md file:border file:border-control-line file:px-2 file:py-1" />
          <p className="mt-2 text-xs text-muted">PNG, JPEG ou WebP · 5 Mo maximum. Le fichier est conservé localement.</p>
          {file && <p className="mt-1 break-words text-sm">Fichier sélectionné : {file.name}</p>}
        </Tabs.Content>
        <Tabs.Content value="url">
          <label htmlFor={`${inputId}-url`} className="mb-2 block text-sm">URL de l’image</label>
          <TextField.Root id={`${inputId}-url`} type="url" value={url} required={mode === "url"} onChange={(event) => setUrl(event.target.value)} placeholder="https://…" />
          <p className="mt-2 text-xs text-muted">Lien direct vers une image ; sa page n’est pas extraite.</p>
        </Tabs.Content>
      </Tabs.Root>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => void save(true)} className="mr-auto text-sm text-accent underline">Revenir à l’affiche par défaut</button>
        <button type="button" disabled={busy} onClick={onClose} className="rounded-lg border border-control-line px-3 py-2 text-sm">Annuler</button>
        <button type="submit" disabled={busy || (mode === "work" && !selectedCover.url) || (mode === "file" && !file) || (mode === "url" && !url.trim())}
          className="rounded-lg bg-action px-3 py-2 text-sm disabled:opacity-50">{busy ? "Enregistrement…" : "Enregistrer"}</button>
      </div>
    </fieldset>
  </form>;
}
