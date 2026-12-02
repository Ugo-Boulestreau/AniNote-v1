"use client";

import { Dialog } from "radix-ui";
import type { ComponentProps, Ref } from "react";
import { SourceForm } from "@/components/dossier/source-form";

export function AddSourceButton({ onClick, ref }: { onClick: () => void; ref: Ref<HTMLButtonElement> }) {
  return <button ref={ref} type="button" onClick={onClick}
    className="rounded-lg bg-action px-3 py-2 text-sm font-semibold text-main hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
    Ajouter un lien
  </button>;
}

export function SourceDialog({ open, onOpenChange, returnFocus, form }: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  returnFocus: () => void;
  form: ComponentProps<typeof SourceForm>;
}) {
  return <Dialog.Root open={open} onOpenChange={onOpenChange}>
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <Dialog.Content onCloseAutoFocus={(event) => { event.preventDefault(); returnFocus(); }}
        className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-2xl sm:p-5">
        <Dialog.Title className="text-xl font-semibold">{form.source ? "Modifier le lien" : "Ajouter un lien"}</Dialog.Title>
        <Dialog.Description className="mt-2 text-sm leading-6 text-muted">Collez une adresse</Dialog.Description>
        <SourceForm key={form.source?.id ?? "new"} {...form} />
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}
