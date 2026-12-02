"use client";

import { AlertDialog } from "radix-ui";
import Pencil from "lucide-react/icons/pencil";
import Trash from "lucide-react/icons/trash";
import { useId, useRef, useState } from "react";
import { NoteContent } from "@/components/notes/note-content";
import { NoteEditor } from "@/components/notes/note-form";
import { IconButton } from "@/components/ui/icon-button";
import { createStaffNote, deleteStaffNote, updateStaffNote } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { mutationMessage } from "@/lib/notes";

type StaffNote = components["schemas"]["StaffNote"];

export function StaffNotes({ staffId, notes, onChange }: {
  staffId: number;
  notes: StaffNote[];
  onChange: (notes: StaffNote[]) => void;
}) {
  const headingId = useId();
  const section = useRef<HTMLElement>(null);
  const [editing, setEditing] = useState<StaffNote | null>(null);
  const [target, setTarget] = useState<StaffNote | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const sorted = [...notes].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id);

  function saved(note: StaffNote) {
    onChange([...notes.filter((item) => item.id !== note.id), note]);
    setEditing(null);
    if (editing) section.current?.focus();
  }

  async function remove() {
    if (!target || started.current) return;
    started.current = true; setBusy(true); setError("");
    try {
      await deleteStaffNote(staffId, target.id);
      onChange(notes.filter((note) => note.id !== target.id));
      setTarget(null);
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  return <section ref={section} tabIndex={-1} aria-labelledby={headingId}
    className="mt-5 min-w-0 space-y-3 border-t border-line pt-4 focus-visible:outline-2 focus-visible:outline-accent">
    <h2 id={headingId} className="text-lg font-semibold">Notes sur cette personne</h2>
    <ul className="divide-y divide-line">{sorted.map((note) => <li key={note.id} className="min-w-0 py-3 first:pt-0">
      {editing?.id === note.id ? <NoteEditor note={note} disabled={busy} onBusyChange={setBusy}
        onSave={async (body) => saved(await updateStaffNote(staffId, note.id, body))}
        onCancel={() => { setEditing(null); section.current?.focus(); }} /> : <>
        {note.title && <p className="mb-1 break-words text-sm font-semibold">{note.title}</p>}
        <NoteContent content={note.content} />
        <div className="mt-1 flex justify-end gap-1">
          <IconButton icon={Pencil} label={`Modifier la note ${note.title ?? note.id}`} title="Modifier la note"
            disabled={busy} onClick={() => setEditing(note)} />
          <IconButton icon={Trash} label={`Supprimer la note ${note.title ?? note.id}`} title="Supprimer la note" tone="danger"
            disabled={busy} onClick={() => { setError(""); setTarget(note); }} />
        </div>
      </>}
    </li>)}</ul>
    <div hidden={editing !== null}>
      <NoteEditor note={null} disabled={busy} onBusyChange={setBusy}
        onSave={async (body) => saved(await createStaffNote(staffId, body))} />
    </div>
    {error && !target && <p role="alert" className="text-sm text-danger">{error}</p>}
    <AlertDialog.Root open={target !== null} onOpenChange={(open) => { if (!open && !busy) setTarget(null); }}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
        <AlertDialog.Content onCloseAutoFocus={(event) => { event.preventDefault(); section.current?.focus(); }}
          className="fixed top-1/2 left-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-control-line bg-panel p-4 shadow-xl">
          <AlertDialog.Title className="text-lg font-semibold">Supprimer la note ?</AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-sm text-muted">
            Cette note générale sera supprimée.
          </AlertDialog.Description>
          {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
          <div className="mt-4 flex justify-end gap-2">
            <AlertDialog.Cancel asChild><button type="button" disabled={busy} className="rounded-lg border border-control-line px-3 py-2 text-sm">Annuler</button></AlertDialog.Cancel>
            <AlertDialog.Action asChild><button type="button" disabled={busy}
              onClick={(event) => { event.preventDefault(); void remove(); }}
              className="rounded-lg border border-danger/40 px-3 py-2 text-sm text-danger disabled:opacity-50">
              {busy ? "Suppression…" : "Supprimer la note"}
            </button></AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  </section>;
}
