"use client";

import { Dialog, Select } from "radix-ui";
import Link from "next/link";
import UserRoundArrowLeft from "lucide-react/icons/user-round-arrow-left";
import { useId, useRef, useState, type SubmitEvent } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { addNoteStaffLink, removeNoteStaffLink } from "@/lib/api/client";
import { mutationMessage, pruneStaff, type Dossier, type Note, type UpdateDossier } from "@/lib/notes";

export function NoteStaffLinks({ dossier, note, onChange }: { dossier: Dossier; note: Note; onChange: UpdateDossier }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [choice, setChoice] = useState("new");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const links = (dossier.note_staff_links ?? []).filter((link) => link.note_id === note.id);
  const available = (dossier.staff ?? []).filter((member) => !links.some((link) => link.staff_id === member.id));

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (started.current || (choice === "new" && !name.trim())) return;
    started.current = true; setBusy(true); setError("");
    try {
      const result = await addNoteStaffLink(dossier.franchise.id, note.id,
        choice === "new" ? { staff_name: name.trim() } : { staff_id: Number(choice) });
      onChange((current) => ({ ...current,
        staff: (current.staff ?? []).some((member) => member.id === result.staff.id) ? current.staff : [...(current.staff ?? []), result.staff],
        note_staff_links: [...(current.note_staff_links ?? []), result.link],
      }));
      setOpen(false); setName(""); setChoice("new");
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  async function remove(staffId: number) {
    if (started.current) return;
    started.current = true; setBusy(true); setError("");
    try {
      await removeNoteStaffLink(dossier.franchise.id, note.id, staffId);
      onChange((current) => pruneStaff({ ...current, note_staff_links: (current.note_staff_links ?? []).filter(
        (link) => link.note_id !== note.id || link.staff_id !== staffId,
      ) }));
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  return <div className="min-w-0 max-w-full">
    <div className="flex flex-wrap items-center gap-2">
      <Dialog.Root open={open} onOpenChange={(value) => { if (!busy) { setOpen(value); setError(""); } }}>
        <Dialog.Trigger asChild><IconButton icon={UserRoundArrowLeft} label="Associer au staff" tone="accent" disabled={busy} /></Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
          <Dialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl">
            <Dialog.Title className="text-lg font-semibold">Associer la note au staff</Dialog.Title>
            <Dialog.Description className="mt-1 text-sm text-muted">La fiche Staff affichera cette note dans son contexte actuel. Retirer sa dernière association supprime la fiche si elle n’a plus aucun autre rattachement, aucune référence documentaire ni note générale.</Dialog.Description>
            {links.length > 0 && <div className="mt-3">
              <p className="text-sm font-medium">Staff déjà associé</p>
              <ul className="mt-1 space-y-1">{links.map((link) => {
                const member = (dossier.staff ?? []).find((item) => item.id === link.staff_id);
                return <li key={link.staff_id} className="flex items-center justify-between gap-2 text-sm">
                  <Link href={`/staff/${link.staff_id}`} prefetch={false} className="min-w-0 break-words text-accent underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent">{member?.name ?? "Fiche staff"}</Link>
                  <button type="button" disabled={busy} aria-label={`Retirer l’association à ${member?.name}`} onClick={() => void remove(link.staff_id)} className="rounded px-2 py-1 text-muted hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50">×</button>
                </li>;
              })}</ul>
            </div>}
            <form onSubmit={submit} className="mt-4 space-y-3">
              <label id={`${id}-person-label`} htmlFor={`${id}-person`} className="text-sm">Personne</label>
              <Select.Root value={choice} onValueChange={setChoice} disabled={busy}>
                <Select.Trigger id={`${id}-person`} aria-labelledby={`${id}-person-label`} className="flex w-full justify-between rounded-lg border border-control-line bg-control px-3 py-2 text-sm"><Select.Value /><Select.Icon>⌄</Select.Icon></Select.Trigger>
                <Select.Portal><Select.Content position="popper" className="z-50 max-h-64 overflow-auto rounded-lg border border-control-line bg-control p-1 shadow-xl"><Select.Viewport>
                  <Select.Item value="new" className="rounded px-3 py-2 text-sm outline-none data-highlighted:bg-hover"><Select.ItemText>Nouvelle personne…</Select.ItemText></Select.Item>
                  {available.map((member) => <Select.Item key={member.id} value={String(member.id)} className="rounded px-3 py-2 text-sm outline-none data-highlighted:bg-hover"><Select.ItemText>{member.name} · #{member.id}</Select.ItemText></Select.Item>)}
                </Select.Viewport></Select.Content></Select.Portal>
              </Select.Root>
              {choice === "new" && <div><label htmlFor={`${id}-name`} className="text-sm">Nom du membre du staff</label><input id={`${id}-name`} required value={name} disabled={busy} onChange={(event) => setName(event.target.value)} className="mt-1 w-full rounded-lg border border-control-line bg-control px-3 py-2 text-sm" /><p className="mt-1 text-xs text-muted">Une personne locale sera créée. Pour réutiliser une personne du dossier, choisissez-la dans la liste.</p></div>}
              {error && <p role="alert" className="text-sm text-danger">{error}</p>}
              <div className="flex justify-end gap-2"><Dialog.Close asChild><button type="button" disabled={busy} className="rounded-lg border border-control-line px-3 py-2 text-sm">Annuler</button></Dialog.Close><button disabled={busy || (choice === "new" && !name.trim())} className="rounded-lg bg-action px-3 py-2 text-sm disabled:opacity-50">{busy ? "Association…" : "Associer"}</button></div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
    {error && !open && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
  </div>;
}
