"use client";

import { useEffect, useId, useRef, useState, type SubmitEvent } from "react";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import { NoteToolbar } from "@/components/notes/note-toolbar";
import { normalizeHttpUrl, normalizeNoteFormatting, noteExtensions, withNoteComments, type NoteComment } from "@/lib/note-content";
import { NoteCommentTool } from "@/components/notes/note-comment-tool";
import { createNote, updateNote } from "@/lib/api/client";
import { mutationMessage, type Note } from "@/lib/notes";
import type { components } from "@/lib/api/schema";

type Props = {
  franchiseId: number;
  animeEntryId: number | null;
  sourceId?: number;
  staffId?: number;
  note: Note | null;
  onSaved: (note: Note) => void;
  onBusyChange: (busy: boolean) => void;
  onCancel?: () => void;
};

export function NoteForm({ franchiseId, animeEntryId, sourceId, staffId, note, onSaved, onBusyChange, onCancel }: Props) {
  return <NoteEditor note={note} defaultCategory={staffId ? "staff" : "misc"}
    onBusyChange={onBusyChange} onCancel={onCancel} onSave={async (body) => {
      const saved = note ? await updateNote(franchiseId, note.id, body)
        : await createNote(franchiseId, { ...body, anime_entry_id: animeEntryId, source_id: sourceId, staff_id: staffId });
      onSaved(saved);
    }} />;
}

type NoteBody = components["schemas"]["NoteBase"];

type NoteEditorProps = {
  note: NoteBody | null;
  defaultCategory?: NoteBody["category"];
  disabled?: boolean;
  onSave: (body: NoteBody) => Promise<void>;
  onBusyChange: (busy: boolean) => void;
  onCancel?: () => void;
};

export function NoteEditor(props: NoteEditorProps) {
  const [draftVersion, setDraftVersion] = useState(0);
  // L’éditeur et ses contrôles sont remontés ensemble après un ajout réussi.
  return <NoteEditorForm key={draftVersion} {...props} onAdded={() => setDraftVersion((version) => version + 1)} />;
}

function NoteEditorForm({ note, defaultCategory = "misc", disabled = false, onSave, onBusyChange, onCancel, onAdded }:
  NoteEditorProps & { onAdded: () => void }) {
  const id = useId();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [comments, setComments] = useState<NoteComment[]>(() => note?.content.comments ?? []);
  const started = useRef(false);
  const label = note ? "Modifier le texte de la note" : "Écrire une note";
  const editor = useEditor({
    extensions: noteExtensions,
    content: note?.content ?? { type: "doc", content: [{ type: "paragraph" }] },
    immediatelyRender: false,
    editable: !saving && !disabled,
    editorProps: {
      attributes: { role: "textbox", "aria-multiline": "true", "aria-labelledby": `${id}-label`,
        class: "note-content min-h-24 px-3 py-2 outline-none" },
      handlePaste: (view, event) => {
        const clipboard = event.clipboardData;
        if (!clipboard || view.state.selection.empty) return false;
        const href = normalizeHttpUrl(clipboard.getData("text/plain"));
        if (!href) return false;
        const { from, to } = view.state.selection;
        const link = view.state.schema.marks.link?.create({ href });
        if (!link) return false;
        view.dispatch(view.state.tr.addMark(from, to, link).scrollIntoView());
        event.preventDefault();
        return true;
      },
    },
  });
  useEffect(() => {
    editor?.setEditable(!saving && !disabled, false);
  }, [editor, saving, disabled]);
  const empty = useEditorState({ editor, selector: ({ editor }) => !editor?.getText().trim() });

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled || started.current || !editor || !editor.getText().trim()) return;
    started.current = true; setSaving(true); onBusyChange(true); setError("");
    try {
      const body = { category: note?.category ?? defaultCategory, title: note?.title ?? null,
        content: withNoteComments(normalizeNoteFormatting(editor.getJSON() as Note["content"]), comments) };
      await onSave(body);
      if (!note) onAdded();
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setSaving(false); onBusyChange(false); }
  }

  return <form onSubmit={submit} className="space-y-2">
    <div className={`rounded-lg border border-control-line bg-control focus-within:outline-2 focus-within:outline-accent ${saving ? "opacity-60" : ""}`}>
      <NoteToolbar editor={editor} disabled={saving || disabled} label={label} labelId={`${id}-label`}>
        {editor && <NoteCommentTool editor={editor} disabled={saving || disabled} comments={comments} onChange={setComments} />}
      </NoteToolbar>
      <EditorContent editor={editor} />
    </div>
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    <div className="flex justify-end gap-2">
      {onCancel && <button type="button" disabled={saving || disabled} onClick={onCancel} className="px-2 py-1.5 text-xs text-muted hover:text-main">Annuler</button>}
      <button disabled={saving || disabled || !editor || empty !== false} className="rounded-lg bg-action px-3 py-1.5 text-xs font-medium hover:bg-action-hover disabled:opacity-50">{saving ? "Enregistrement…" : note ? "Enregistrer" : "Ajouter la note"}</button>
    </div>
  </form>;
}
