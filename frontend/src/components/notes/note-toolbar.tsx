"use client";

import { Button, Popover, Select, TextField } from "@radix-ui/themes";
import { useEditorState, type Editor } from "@tiptap/react";
import Bold from "lucide-react/icons/bold";
import LinkIcon from "lucide-react/icons/link";
import Palette from "lucide-react/icons/palette";
import { Toolbar } from "radix-ui";
import { useState, type ReactNode } from "react";
import { normalizeHttpUrl } from "@/lib/note-content";

const colors = [
  { name: "Indigo", value: "#9eb1ff" }, { name: "Violet", value: "#baa7ff" },
  { name: "Rouge", value: "#ff374e" }, { name: "Ambre", value: "#fbbf24" },
  { name: "Vert", value: "#86efac" }, { name: "Bleu", value: "#7dd3fc" },
];
const toolClass = "inline-flex size-7 items-center justify-center rounded text-muted hover:bg-hover aria-pressed:bg-action/25 aria-pressed:text-accent focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50";

export function NoteToolbar({ editor, disabled, label, labelId, children }: {
  editor: Editor | null; disabled: boolean; label: string; labelId: string;
  children?: ReactNode;
}) {
  const [colorOpen, setColorOpen] = useState(false);
  const [linkOpen, setLinkOpen] = useState(false);
  const [url, setUrl] = useState("");
  const state = useEditorState({ editor, selector: ({ editor }) => ({
    bold: editor?.isActive("bold") ?? false,
    heading: editor?.isActive("heading") ? String(editor.getAttributes("heading").level) : "paragraph",
    color: (editor?.getAttributes("textStyle").color ?? "") as string,
    href: (editor?.getAttributes("link").href ?? "") as string,
    canLink: editor ? !editor.state.selection.empty || editor.isActive("link") : false,
    selectedText: editor ? editor.state.doc.textBetween(editor.state.selection.from, editor.state.selection.to, " ") : "",
  }) });
  const unavailable = disabled || !editor;

  function chooseColor(value: string) {
    if (!editor) return;
    if (value) editor.chain().focus().setColor(value).run();
    else editor.chain().focus().unsetColor().run();
    setColorOpen(false);
  }

  function applyLink() {
    if (!editor || editor.state.selection.empty) return;
    const href = normalizeHttpUrl(url);
    const chain = editor.chain().focus();
    if (href) chain.setLink({ href }).run();
    else chain.unsetLink().run();
    setLinkOpen(false);
  }

  function addTitle(value: string) {
    if (!editor) return;
    if (value === "paragraph") { editor.chain().focus().setParagraph().run(); return; }
    const level = Number(value) as 2 | 3 | 4;
    const { $from, $to } = editor.state.selection;
    if (!editor.state.selection.empty) {
      editor.chain().focus().setHeading({ level }).run();
      return;
    }
    if (editor.isActive("heading") && $from.sameParent($to)) {
      editor.chain().focus().setHeading({ level }).run();
      return;
    }
    // Tiptap sépare le paragraphe au curseur et préserve le texte des deux côtés.
    const { $head } = editor.state.selection;
    // À l’intérieur du texte, compter la fermeture du paragraphe et l’ouverture du titre.
    const titleStart = $head.pos + ($head.depth === 0 ? 1 : $head.parentOffset > 0 ? 2 : 0);
    editor.chain().focus().insertContentAt($head.pos, {
      type: "heading", attrs: { level }, content: [{ type: "text", text: "Titre" }],
    }).setTextSelection({ from: titleStart, to: titleStart + "Titre".length }).run();
  }

  return <Toolbar.Root aria-label="Mise en forme de la note" className="flex flex-wrap items-center gap-2 border-b border-line px-2 py-1">
    <Select.Root size="1" disabled={unavailable} value={state?.heading === "paragraph" ? "" : state?.heading ?? ""} onValueChange={addTitle}>
      <Toolbar.Button asChild><Select.Trigger aria-label="Ajouter ou modifier un titre" placeholder="Ajouter un titre" /></Toolbar.Button>
      <Select.Content>
        {state?.heading !== "paragraph" && <Select.Item value="paragraph">Texte normal</Select.Item>}
        <Select.Item value="4">Petit titre</Select.Item>
        <Select.Item value="3">Titre moyen</Select.Item>
        <Select.Item value="2">Grand titre</Select.Item>
      </Select.Content>
    </Select.Root>
    <Toolbar.Button type="button" disabled={unavailable} aria-label="Gras" title="Gras (Ctrl+B)" aria-pressed={state?.bold ?? false}
      onMouseDown={(event) => event.preventDefault()} onClick={() => editor?.chain().focus().toggleBold().run()} className={toolClass}>
      <Bold size={16} aria-hidden="true" />
    </Toolbar.Button>
    <Popover.Root open={colorOpen} onOpenChange={setColorOpen}>
      <Popover.Trigger><Toolbar.Button type="button" disabled={unavailable} aria-label="Couleur du texte" title="Couleur du texte"
        onMouseDown={(event) => event.preventDefault()} className={toolClass}><Palette size={16} aria-hidden="true" /></Toolbar.Button></Popover.Trigger>
      <Popover.Content size="1" aria-label="Choisir la couleur du texte" onCloseAutoFocus={(event) => { event.preventDefault(); editor?.commands.focus(); }}>
        <p className="mb-2 text-xs font-medium">Couleur du texte</p>
        <div className="flex flex-wrap gap-2">{colors.map((color) => <button key={color.value} type="button" aria-label={`Couleur : ${color.name}`} title={color.name}
          aria-pressed={state?.color === color.value} onClick={() => chooseColor(color.value)} style={{ backgroundColor: color.value }}
          className="size-6 rounded-full border border-white/20 outline-offset-2 aria-pressed:outline-2 aria-pressed:outline-accent focus-visible:outline-2 focus-visible:outline-accent" />)}</div>
        <label className="mt-3 flex items-center gap-2 text-xs">Autre couleur
          <input type="color" aria-label="Autre couleur" value={/^#[\da-f]{6}$/i.test(state?.color ?? "") ? state!.color : "#9eb1ff"}
            onChange={(event) => chooseColor(event.target.value)} className="h-7 w-9 cursor-pointer rounded border border-line" />
        </label>
        <Button type="button" size="1" variant="soft" mt="3" onClick={() => chooseColor("")}>Couleur normale</Button>
      </Popover.Content>
    </Popover.Root>
    <Popover.Root open={linkOpen} onOpenChange={(open) => {
      if (open && editor) {
        // Un curseur dans un lien permet de modifier ses mots existants.
        if (editor.state.selection.empty) editor.commands.extendMarkRange("link");
        setUrl(editor.getAttributes("link").href ?? "");
      }
      setLinkOpen(open);
    }}>
      <Popover.Trigger><Toolbar.Button type="button" disabled={unavailable || !state?.canLink} aria-label="Ajouter ou modifier un lien" title="Sélectionnez les mots à transformer en lien"
        aria-pressed={Boolean(state?.href)} onMouseDown={(event) => event.preventDefault()} className={toolClass}><LinkIcon size={16} aria-hidden="true" /></Toolbar.Button></Popover.Trigger>
      <Popover.Content size="1" width="300px" maxWidth="calc(100vw - 2rem)" aria-label="Lien du texte" onCloseAutoFocus={(event) => { event.preventDefault(); editor?.commands.focus(); }}>
        <p className="mb-2 break-words text-xs text-muted">Mots sélectionnés : <span className="font-medium text-main">{state?.selectedText}</span></p>
        <label className="block text-xs font-medium">Adresse du lien
          <TextField.Root size="1" type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://…" mt="2"
            onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); applyLink(); } }} />
        </label>
        <div className="mt-3 flex justify-end gap-2">
          <Button type="button" size="1" variant="soft" disabled={!state?.href} onClick={() => { editor?.chain().focus().unsetLink().run(); setLinkOpen(false); }}>Retirer le lien</Button>
          <Button type="button" size="1" onClick={applyLink}>Appliquer</Button>
        </div>
      </Popover.Content>
    </Popover.Root>
    {children}
    <span id={labelId} className="text-xs text-muted">{label}</span>
  </Toolbar.Root>;
}
