"use client";

import { Button, TextField } from "@radix-ui/themes";
import Plus from "lucide-react/icons/plus";
import { Dialog } from "radix-ui";
import { useId, useRef, useState, type SubmitEvent } from "react";

import { createStaff } from "@/lib/api/client";
import { mutationMessage } from "@/lib/notes";

export function StaffGalleryAdd({ onAdded }: { onAdded: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  return <Dialog.Root open={open} onOpenChange={(value) => { if (!busy) setOpen(value); }}>
    <Dialog.Trigger asChild><Button type="button" size="1"><Plus size={14} aria-hidden="true" />Ajouter une personne</Button></Dialog.Trigger>
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <Dialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl">
        <Dialog.Title className="text-lg font-semibold">Ajouter une personne</Dialog.Title>
        <Dialog.Description className="mt-1 text-sm text-muted">
          Saisissez le nom de la personne.
        </Dialog.Description>
        <StaffGalleryAddFields busy={busy} setBusy={setBusy} onAdded={() => { setOpen(false); onAdded(); }} />
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}

function StaffGalleryAddFields({ busy, setBusy, onAdded }: {
  busy: boolean; setBusy: (value: boolean) => void; onAdded: () => void;
}) {
  const id = useId();
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const started = useRef(false);
  const trimmedName = name.trim();

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!trimmedName || started.current) return;
    started.current = true;
    setBusy(true);
    setError("");
    try { await createStaff({ name: trimmedName }); onAdded(); }
    catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  return <form onSubmit={submit} className="mt-4 space-y-3">
    <div>
      <label htmlFor={id} className="text-sm font-medium">Nom</label>
      <TextField.Root id={id} required value={name} disabled={busy}
        onChange={(event) => setName(event.target.value)} className="mt-1" />
    </div>
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    <div className="flex justify-end gap-2">
      <Dialog.Close asChild><Button type="button" variant="soft" disabled={busy}>Annuler</Button></Dialog.Close>
      <Button type="submit" disabled={busy || !trimmedName}>
        {busy ? "Enregistrement…" : "Ajouter"}
      </Button>
    </div>
  </form>;
}
