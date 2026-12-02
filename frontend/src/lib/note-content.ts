import StarterKit from "@tiptap/starter-kit";
import { Color, TextStyle } from "@tiptap/extension-text-style";
import { Mark } from "@tiptap/react";
import type { components } from "@/lib/api/schema";

export type NoteComment = components["schemas"]["NoteComment"];
type NoteDocument = components["schemas"]["NoteContent"];

export function normalizeNoteFormatting(document: NoteDocument): NoteDocument {
  return {
    ...document,
    content: document.content.map((block) => ({
      ...block,
      content: block.content?.map((node) => {
        if (node.type !== "text" || !node.marks) return node;
        return { ...node, marks: node.marks.filter((mark) => {
          if (mark.type === "textStyle") return typeof mark.attrs?.color === "string" && CSS.supports("color", mark.attrs.color);
          if (mark.type === "link") return typeof mark.attrs?.href === "string" && normalizeHttpUrl(mark.attrs.href) !== null;
          return true;
        }) };
      }),
    })),
  };
}

export function withNoteComments(document: NoteDocument, comments: NoteComment[]): NoteDocument {
  const anchored = new Set<string>();
  for (const block of document.content) {
    for (const node of block.content ?? []) {
      if (node.type !== "text") continue;
      for (const mark of node.marks ?? []) {
        if (mark.type === "comment") anchored.add(mark.attrs.comment_id);
      }
    }
  }
  return { ...document, comments: comments.filter(({ id }) => anchored.has(id)) };
}

const CommentMark = Mark.create({
  name: "comment",
  priority: 1100, // Dans la lecture, le bouton de commentaire doit rester extérieur à un lien.
  inclusive: false,
  addAttributes() {
    return { comment_id: { default: null, rendered: false } };
  },
  // La marque est chargée depuis le JSON. Un collage HTML ne transporte pas ses références.
  renderHTML() {
    return ["span", { class: "note-comment-anchor" }, 0];
  },
});

export function normalizeHttpUrl(value: string): string | null {
  try {
    const parsed = new URL(value.trim());
    if (!["http:", "https:"].includes(parsed.protocol)) return null;
    return parsed.href;
  } catch {
    return null;
  }
}

// Même schéma pour la saisie et la lecture.
export const noteExtensions = [StarterKit.configure({
  blockquote: false, bulletList: false, code: false, codeBlock: false,
  dropcursor: false, gapcursor: false, heading: { levels: [2, 3, 4] }, horizontalRule: false,
  italic: false, link: {
    openOnClick: false, autolink: false, linkOnPaste: false,
    HTMLAttributes: { target: "_blank", rel: "noopener noreferrer", class: null },
    isAllowedUri: (url) => { try { return ["http:", "https:"].includes(new URL(url).protocol); } catch { return false; } },
  }, listItem: false, listKeymap: false,
  orderedList: false, strike: false, underline: false, trailingNode: false,
}), TextStyle, Color, CommentMark];
