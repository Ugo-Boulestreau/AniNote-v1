"use client";

import { NoteContent } from "@/components/notes/note-content";
import { AlertDialog } from "radix-ui";
import Pencil from "lucide-react/icons/pencil";
import Trash from "lucide-react/icons/trash";
import { useId, useRef, useState } from "react";
import { NoteForm } from "@/components/notes/note-form";
import { NoteStaffLinks } from "@/components/notes/note-staff-links";
import { IconButton } from "@/components/ui/icon-button";
import { deleteNote } from "@/lib/api/client";
import { mutationMessage, pruneStaff, type Dossier, type Note, type UpdateDossier } from "@/lib/notes";

type Props = {
  dossier: Dossier;
  animeEntryId: number | null;
  sourceId?: number;
  staffId?: number;
  onChange: UpdateDossier;
};

export function NotesSection({ dossier, animeEntryId, sourceId, staffId, onChange }: Props) {
  const headingId = useId();
  const section = useRef<HTMLDivElement>(null);
  const [editing, setEditing] = useState<Note | null>(null);
  const [busy, setBusy] = useState(false);
  const [target, setTarget] = useState<Note | null>(null);
  const [error, setError] = useState("");
  const started = useRef(false);
  const notes = (dossier.notes ?? []).filter((note) => (sourceId !== undefined ? note.source_id === sourceId
    : note.source_id == null && (note.anime_entry_id ?? null) === animeEntryId && (note.staff_id ?? null) === (staffId ?? null)))
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id);
  const label = sourceId ? "Notes sur cette source" : staffId ? "Note personnelle de staff" : "Notes personnelles";
  const Heading = staffId ? "h5" : sourceId ? "h6" : animeEntryId === null ? "h2" : "h4";
  const affectedStaffIds = new Set([
    ...(dossier.note_staff_links ?? []).filter((link) => link.note_id === target?.id).map((link) => link.staff_id),
    ...(target?.staff_id != null ? [target.staff_id] : []),
  ]);
  const affectedStaff = (dossier.staff ?? []).filter((member) => affectedStaffIds.has(member.id));

  function saved(note: Note) {
    onChange((current) => ({ ...current, notes: [...(current.notes ?? []).filter((item) => item.id !== note.id), note] }));
    setEditing(null);
    if (editing) section.current?.focus();
  }
  async function remove() {
    if (!target || started.current) return;
    started.current = true; setBusy(true); setError("");
    try {
      await deleteNote(dossier.franchise.id, target.id);
      onChange((current) => pruneStaff({ ...current, notes: (current.notes ?? []).filter((item) => item.id !== target.id),
        note_staff_links: (current.note_staff_links ?? []).filter((link) => link.note_id !== target.id) }));
      setTarget(null);
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  return <div ref={section} tabIndex={-1} aria-label={sourceId ? label : undefined} aria-labelledby={sourceId ? undefined : headingId}
    className="mt-3 min-w-0 space-y-3 focus-visible:outline-2 focus-visible:outline-accent">
    {!sourceId && <Heading id={headingId} className="text-sm font-semibold">{label}</Heading>}
    <ul className="divide-y divide-line">{notes.map((note) => <li key={note.id} className="min-w-0 py-3 first:pt-0">
      {editing?.id === note.id ? (
        <NoteForm franchiseId={dossier.franchise.id} animeEntryId={animeEntryId} sourceId={sourceId} staffId={staffId}
          note={note} onSaved={saved} onBusyChange={setBusy} onCancel={() => { setEditing(null); section.current?.focus(); }} />
      ) : <>
        {note.title && <p className="mb-1 break-words text-sm font-semibold">{note.title}</p>}
        <NoteContent content={note.content} className="whitespace-pre-wrap break-words text-sm leading-6" />
        <div className="mt-1 flex flex-wrap items-center justify-end gap-1">
          <IconButton icon={Pencil} label={`Modifier la note ${note.title ?? note.id}`} title="Modifier la note"
            disabled={busy} onClick={() => setEditing(note)} />
          <IconButton icon={Trash} label={`Supprimer la note ${note.title ?? note.id}`} title="Supprimer la note" tone="danger"
            disabled={busy} onClick={() => { setError(""); setTarget(note); }} />
          {note.source_id != null && note.category !== "staff" && <NoteStaffLinks dossier={dossier} note={note} onChange={onChange} />}
        </div>
      </>}
    </li>)}</ul>
    {(!staffId || notes.length === 0) && <div hidden={editing !== null}>
      <NoteForm franchiseId={dossier.franchise.id} animeEntryId={animeEntryId}
        sourceId={sourceId} staffId={staffId} note={null} onSaved={saved} onBusyChange={setBusy} />
    </div>}
    <AlertDialog.Root open={target !== null} onOpenChange={(value) => { if (!value && !busy) setTarget(null); }}>
      <AlertDialog.Portal><AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" /><AlertDialog.Content onCloseAutoFocus={(event) => { event.preventDefault(); section.current?.focus(); }} className="fixed top-1/2 left-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-control-line bg-panel p-4 shadow-xl">
        <AlertDialog.Title className="text-lg font-semibold">Supprimer la note ?</AlertDialog.Title>
        <AlertDialog.Description asChild>
          <div className="mt-2 space-y-2 text-sm text-muted">
            <p>Le texte de cette note sera supprimé.</p>
            {affectedStaff.length > 0 && <div className="rounded-lg border border-warning/40 bg-warning/10 p-3">
              <p className="font-semibold text-warning">Fiches Staff concernées</p>
              <ul className="mt-2 max-h-48 list-disc space-y-1 overflow-y-auto pl-5 text-main">
                {affectedStaff.map((member) => <li key={member.id} className="break-words font-medium">{member.name}</li>)}
              </ul>
              <p className="mt-2">La note sera retirée de ces fiches et ses associations seront supprimées automatiquement.</p>
            </div>}
            {target?.source_id != null && <p>Le lien source sera conservé.</p>}
          </div>
        </AlertDialog.Description>
        {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
        <div className="mt-4 flex justify-end gap-2"><AlertDialog.Cancel asChild><button type="button" disabled={busy} className="rounded-lg border border-control-line px-3 py-2 text-sm">Annuler</button></AlertDialog.Cancel><AlertDialog.Action asChild><button type="button" disabled={busy} onClick={(event) => { event.preventDefault(); void remove(); }} className="rounded-lg border border-danger/40 bg-danger/15 px-3 py-2 text-sm text-danger disabled:opacity-50">{busy ? "Suppression…" : "Supprimer la note"}</button></AlertDialog.Action></div>
      </AlertDialog.Content></AlertDialog.Portal>
    </AlertDialog.Root>
  </div>;
}
