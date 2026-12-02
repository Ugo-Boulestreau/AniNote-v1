"use client";

import { NoteContent } from "@/components/notes/note-content";
import { AlertDialog } from "radix-ui";
import UserRoundMinus from "lucide-react/icons/user-round-minus";
import { useRef, useState } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { detachStaff } from "@/lib/api/client";
import { mutationMessage, type Dossier, type UpdateDossier } from "@/lib/notes";

export function StaffRemove({ dossier, animeEntryId, member, onChange }: {
  dossier: Dossier; animeEntryId: number | null; member: NonNullable<Dossier["staff"]>[number]; onChange: UpdateDossier;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const inScope = (workId: number | null | undefined) => animeEntryId === null || workId === animeEntryId;
  const notes = (dossier.notes ?? []).filter((note) => inScope(note.anime_entry_id));
  const personal = notes.filter((note) => note.category === "staff" && note.staff_id === member.id);
  const linked = new Set((dossier.note_staff_links ?? []).filter((link) => link.staff_id === member.id).map((link) => link.note_id));
  const references = notes.filter((note) => linked.has(note.id) || (note.staff_id === member.id && note.category !== "staff"));
  const sources = (dossier.sources ?? []).filter((source) => inScope(source.anime_entry_id) && source.staff_id === member.id);
  const workName = (workId: number | null | undefined) => dossier.anime_entries.find((item) => item.anime_entry.id === workId)?.anime_entry.title ?? "Documentation générale";
  const affected = new Set([
    ...(dossier.staff_memberships ?? []).filter((item) => item.staff_id === member.id && inScope(item.anime_entry_id)).map((item) => item.anime_entry_id),
    ...personal.map((note) => note.anime_entry_id), ...references.map((note) => note.anime_entry_id), ...sources.map((source) => source.anime_entry_id),
  ]);

  async function remove() {
    if (started.current) return;
    started.current = true; setBusy(true); setError("");
    try {
      const updated = await detachStaff(dossier.franchise.id, member.id, animeEntryId);
      onChange(() => updated); setOpen(false);
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  return <AlertDialog.Root open={open} onOpenChange={(value) => { if (!busy) { setOpen(value); setError(""); } }}>
    <AlertDialog.Trigger asChild><IconButton icon={UserRoundMinus} label={`Retirer ${member.name} ${animeEntryId === null ? "du dossier" : "de cette œuvre"}`} tone="danger" /></AlertDialog.Trigger>
    <AlertDialog.Portal>
      <AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl">
        <AlertDialog.Title className="text-lg font-semibold">Retirer {member.name} ?</AlertDialog.Title>
        <AlertDialog.Description className="mt-2 text-sm text-muted">{animeEntryId === null ? "Le retrait concerne tout ce dossier." : "Le retrait concerne uniquement cette œuvre."} Les notes personnelles ci-dessous seront supprimées et les associations documentaires retirées. Les textes documentaires et la fiche staff sont conservés. Les crédits de chaque œuvre seront supprimés si aucun autre dossier ne rattache cette personne à cette œuvre.</AlertDialog.Description>
        <p className="mt-3 text-sm font-medium">Contextes concernés</p>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">{[...affected].map((workId) => <li key={workId ?? "general"}>{workName(workId)}</li>)}</ul>
        <p className="mt-3 text-sm font-medium">Notes personnelles supprimées : {personal.length}</p>
        {personal.length > 0 && <ul className="mt-1 list-disc space-y-2 pl-5 text-sm text-warning">{personal.map((note) => <li key={note.id}><span className="font-medium">{workName(note.anime_entry_id)}</span><NoteContent content={note.content} className="max-h-32 overflow-auto whitespace-pre-wrap break-words text-main" /></li>)}</ul>}
        <p className="mt-3 text-sm text-muted">Associations retirées : {references.length} note(s) documentaire(s), {sources.length} source(s) directement rattachée(s).</p>
        {(references.length > 0 || sources.length > 0) && <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
          {references.map((note) => <li key={`note-${note.id}`} className="break-words">{(dossier.sources ?? []).find((source) => source.id === note.source_id)?.title ?? note.title ?? `Note #${note.id}`} · {workName(note.anime_entry_id)}</li>)}
          {sources.map((source) => <li key={`source-${source.id}`} className="break-words">{source.title} · {workName(source.anime_entry_id)}</li>)}
        </ul>}
        {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <AlertDialog.Cancel asChild><button disabled={busy} className="rounded-lg border border-control-line px-3 py-2 text-sm disabled:opacity-50">Annuler</button></AlertDialog.Cancel>
          <AlertDialog.Action asChild><button disabled={busy} onClick={(event) => { event.preventDefault(); void remove(); }} className="rounded-lg border border-danger px-3 py-2 text-sm text-danger disabled:opacity-50">{busy ? "Retrait…" : "Confirmer le retrait"}</button></AlertDialog.Action>
        </div>
      </AlertDialog.Content>
    </AlertDialog.Portal>
  </AlertDialog.Root>;
}
