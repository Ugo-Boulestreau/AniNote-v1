"use client";

import { AlertDialog } from "radix-ui";
import Trash from "lucide-react/icons/trash";
import { useRef, useState } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { deleteDossier } from "@/lib/api/client";

export function DossierRemove({ franchise, compact = false, disabled = false, onDeleted }: {
  franchise: { id: number; name: string };
  compact?: boolean;
  disabled?: boolean;
  onDeleted: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);

  async function remove() {
    if (started.current) return;
    started.current = true;
    setBusy(true);
    setError("");
    try {
      await deleteDossier(franchise.id);
      setOpen(false);
      onDeleted();
    } catch (caught: unknown) {
      setError(caught instanceof TypeError ? "L’API locale est injoignable. Vérifiez que le backend est lancé."
        : caught instanceof Error && caught.name !== "TimeoutError" ? caught.message
        : "La suppression n’a pas pu être confirmée. Actualisez la liste des dossiers pour vérifier son état.");
    } finally {
      started.current = false;
      setBusy(false);
    }
  }

  return <AlertDialog.Root open={open} onOpenChange={(value) => {
    if (!busy) { setOpen(value); setError(""); }
  }}>
    <AlertDialog.Trigger asChild>
      {compact
        ? <IconButton icon={Trash} label={`Supprimer le dossier ${franchise.name}`} tone="danger" disabled={disabled}
            className="border border-line bg-canvas/90" />
        : <button type="button" disabled={disabled}
            className="inline-flex items-center gap-2 rounded-lg border border-danger px-3 py-2 text-sm text-danger hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50">
            <Trash size={16} aria-hidden="true" />Supprimer le dossier
          </button>}
    </AlertDialog.Trigger>
    <AlertDialog.Portal>
      <AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl">
        <AlertDialog.Title className="break-words text-lg font-semibold">Supprimer « {franchise.name} » ?</AlertDialog.Title>
        <AlertDialog.Description className="mt-2 text-sm text-muted">Cette suppression est définitive. Elle concerne ce dossier et ses données :</AlertDialog.Description>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
          <li>Ses notes, liens de documentation et associations au staff.</li>
          <li>Ses œuvres inutilisées ailleurs et les crédits sans rattachement restant.</li>
        </ul>
        <p className="mt-3 text-sm text-muted">Les œuvres encore présentes dans d’autres dossiers et les fiches staff sont conservées. Un crédit reste seulement si la personne est encore rattachée à cette œuvre dans un autre dossier.</p>
        {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <AlertDialog.Cancel asChild><button type="button" disabled={busy}
            className="rounded-lg border border-control-line px-3 py-2 text-sm disabled:opacity-50">Annuler</button></AlertDialog.Cancel>
          <AlertDialog.Action asChild><button type="button" disabled={busy} onClick={(event) => { event.preventDefault(); void remove(); }}
            className="rounded-lg border border-danger px-3 py-2 text-sm text-danger disabled:opacity-50">{busy ? "Suppression…" : "Confirmer la suppression"}</button></AlertDialog.Action>
        </div>
      </AlertDialog.Content>
    </AlertDialog.Portal>
  </AlertDialog.Root>;
}
