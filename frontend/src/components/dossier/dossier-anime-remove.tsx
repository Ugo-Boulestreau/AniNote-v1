"use client";

import Trash from "lucide-react/icons/trash";
import { AlertDialog } from "radix-ui";
import { useRef, useState } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { removeDossierAnime } from "@/lib/api/client";
import { mutationMessage, type Dossier } from "@/lib/notes";

export function DossierAnimeRemove({ dossier, anime, disabled, onRemoved, onSavingChange }: {
  dossier: Dossier;
  anime: Dossier["anime_entries"][number]["anime_entry"];
  disabled: boolean;
  onRemoved: (saved: Dossier, animeId: number) => void;
  onSavingChange: (saving: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const last = dossier.anime_entries.length === 1;

  async function remove() {
    if (started.current || disabled || last) return;
    started.current = true; setBusy(true); onSavingChange(true); setError("");
    try {
      const saved = await removeDossierAnime(dossier.franchise.id, anime.id);
      setOpen(false);
      onRemoved(saved, anime.id);
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); onSavingChange(false); }
  }

  return <AlertDialog.Root open={open} onOpenChange={(value) => {
    if (!started.current) { setOpen(value); setError(""); }
  }}>
    <AlertDialog.Trigger asChild>
      <IconButton icon={Trash} label={`Retirer ${anime.title} du dossier`} tone="danger"
        disabled={disabled || last} title={last ? "Le dossier doit garder une œuvre. Pour tout retirer, supprimez le dossier." : undefined}
        className="mt-2 shrink-0 disabled:cursor-not-allowed disabled:text-muted disabled:hover:bg-transparent" />
    </AlertDialog.Trigger>
    <AlertDialog.Portal>
      <AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-control p-4 text-main shadow-xl">
        <AlertDialog.Title className="break-words text-lg font-semibold">Retirer « {anime.title} » ?</AlertDialog.Title>
        <AlertDialog.Description className="mt-2 text-sm text-muted">
          Ses notes, liens de documentation et associations au staff dans ce dossier seront supprimés définitivement.
        </AlertDialog.Description>
        <p className="mt-3 text-sm text-muted">L’œuvre reste enregistrée si un autre dossier l’utilise. Ses crédits sont conservés seulement si la personne est encore rattachée à cette œuvre dans un autre dossier. Une personne sans rattachement ni référence documentaire est supprimée. Les autres œuvres et la documentation générale ne changent pas.</p>
        {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <AlertDialog.Cancel asChild><button type="button" disabled={busy}
            className="rounded-lg border border-control-line px-3 py-2 text-sm disabled:opacity-50">Annuler</button></AlertDialog.Cancel>
          <AlertDialog.Action asChild><button type="button" disabled={busy} onClick={(event) => { event.preventDefault(); void remove(); }}
            className="rounded-lg border border-danger px-3 py-2 text-sm text-danger disabled:opacity-50">{busy ? "Retrait…" : "Confirmer le retrait"}</button></AlertDialog.Action>
        </div>
      </AlertDialog.Content>
    </AlertDialog.Portal>
  </AlertDialog.Root>;
}
