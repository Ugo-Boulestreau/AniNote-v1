"use client";

import { Button, Popover, TextArea } from "@radix-ui/themes";
import { useEditorState, type Editor } from "@tiptap/react";
import MessageSquare from "lucide-react/icons/message-square";
import { Toolbar } from "radix-ui";
import { useRef, useState, type ClipboardEvent } from "react";
import type { NoteComment } from "@/lib/note-content";

export function NoteCommentTool({ editor, disabled, comments, onChange }: {
  editor: Editor;
  disabled: boolean;
  comments: NoteComment[];
  onChange: (comments: NoteComment[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [images, setImages] = useState<string[]>([]);
  const [imageError, setImageError] = useState("");
  const [readingImages, setReadingImages] = useState(false);
  const pasteSession = useRef(0);
  const [target, setTarget] = useState<NoteComment>();
  const selection = useEditorState({
    editor,
    selector: ({ editor }) => {
      const { doc, selection: { from, to, empty } } = editor.state;
      const ids = new Set<string>();
      const mark = editor.schema.marks.comment;
      if (!mark) return { id: null, canAdd: false };
      if (empty) {
        const anchor = mark.isInSet(doc.resolve(from).marks());
        if (anchor) ids.add(anchor.attrs.comment_id);
      } else {
        doc.nodesBetween(from, to, (node) => {
          const anchor = mark.isInSet(node.marks);
          if (anchor) ids.add(anchor.attrs.comment_id);
        });
      }
      return {
        id: ids.size === 1 ? [...ids][0] : null,
        canAdd: ids.size === 0 && Boolean(doc.textBetween(from, to).trim()),
      };
    },
  });
  const existing = comments.find(({ id }) => id === selection.id);
  const label = existing ? "Modifier le commentaire" : "Ajouter un commentaire";
  const canApply = !disabled && !readingImages && (Boolean(draft.trim()) || images.length > 0);

  async function pasteImages(event: ClipboardEvent) {
    const files = Array.from(event.clipboardData.files).filter((file) => file.type.startsWith("image/"));
    if (!files.length) return;
    event.preventDefault();
    if (disabled || readingImages) return;
    setImageError("");
    if (images.length + files.length > 5) {
      setImageError("Tu peux ajouter jusqu’à cinq images par commentaire.");
      return;
    }
    if (files.some((file) => !["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 2 * 1024 * 1024)) {
      setImageError("Utilise une image PNG, JPEG ou WebP de 2 Mio maximum.");
      return;
    }
    const session = pasteSession.current;
    setReadingImages(true);
    try {
      const pasted = await Promise.all(files.map((file) => new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
      })));
      if (session === pasteSession.current) setImages((current) => [...current, ...pasted]);
    } catch {
      if (session === pasteSession.current) setImageError("Impossible de lire cette image.");
    } finally {
      if (session === pasteSession.current) setReadingImages(false);
    }
  }

  function apply() {
    if (!canApply) return;
    const id = target?.id ?? globalThis.crypto.randomUUID();
    if (!target && !editor.commands.setMark("comment", { comment_id: id })) return;
    onChange([...comments.filter((comment) => comment.id !== id), { id, text: draft, images }]);
    setOpen(false);
  }

  function remove() {
    if (!target || disabled) return;
    const { state, view } = editor;
    const mark = state.schema.marks.comment?.create({ comment_id: target.id });
    if (!mark) return;
    view.dispatch(state.tr.removeMark(0, state.doc.content.size, mark));
    // Garder le texte en brouillon pour qu’Annuler (Ctrl+Z) puisse restaurer la marque.
    setOpen(false);
  }

  return <Popover.Root modal open={open} onOpenChange={(next) => {
    if (next) {
      pasteSession.current += 1;
      setTarget(existing);
      setDraft(existing?.text ?? "");
      setImages(existing?.images ?? []);
      setImageError("");
      setReadingImages(false);
    }
    setOpen(next);
  }}>
    <Popover.Trigger>
      <Toolbar.Button type="button" disabled={disabled || (!existing && !selection.canAdd)}
        aria-label={label} title={label} onMouseDown={(event) => event.preventDefault()}
        className="inline-flex size-7 items-center justify-center rounded text-muted hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50">
        <MessageSquare size={16} aria-hidden="true" />
      </Toolbar.Button>
    </Popover.Trigger>
    <Popover.Content size="1" width="320px" maxWidth="calc(100vw - 2rem)" aria-label="Commentaire sur le passage"
      onPaste={(event) => void pasteImages(event)}
      className="max-h-[75dvh] overflow-auto"
      onCloseAutoFocus={(event) => { event.preventDefault(); editor.commands.focus(); }}>
      <label className="block text-xs font-medium">
        Texte du commentaire
        <TextArea value={draft} onChange={(event) => setDraft(event.target.value)} rows={4} mt="2" />
      </label>
      {readingImages && <p role="status" className="mt-2 text-xs text-muted">Lecture des images…</p>}
      {imageError && <p role="alert" className="mt-2 text-xs text-danger">{imageError}</p>}
      {images.length > 0 && <ul className="mt-2 grid grid-cols-2 gap-2">
        {images.map((src, index) => <li key={index} className="min-w-0">
          {/* L’image provient du presse-papiers et est encodée dans le document. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt={`Image ${index + 1} du commentaire`} className="h-20 w-full rounded object-contain" />
          <Button type="button" size="1" variant="soft" disabled={disabled} onClick={() => {
            setImages((current) => current.filter((_, position) => position !== index));
            setImageError("");
          }}>Retirer l’image {index + 1}</Button>
        </li>)}
      </ul>}
      <div className="mt-3 flex flex-wrap justify-end gap-2">
        {target && <Button type="button" size="1" variant="soft" color="red" onClick={remove}>Retirer</Button>}
        <Button type="button" size="1" variant="soft" onClick={() => setOpen(false)}>Annuler</Button>
        <Button type="button" size="1" disabled={!canApply} onClick={apply}>Appliquer</Button>
      </div>
    </Popover.Content>
  </Popover.Root>;
}
