"use client";

import { HoverCard, Popover } from "@radix-ui/themes";
import { renderToReactElement } from "@tiptap/static-renderer/pm/react";
import MessageSquare from "lucide-react/icons/message-square";
import { useState, type ReactNode } from "react";
import { noteExtensions, type NoteComment } from "@/lib/note-content";
import type { Note } from "@/lib/notes";

export function NoteContent({ content, className = "" }: { content: Note["content"]; className?: string }) {
  const comments = new Map(content.comments?.map((comment) => [comment.id, comment]));
  return <div className={`note-content text-sm ${className}`}>
    {renderToReactElement({ content, extensions: noteExtensions, options: {
      markMapping: {
        comment: ({ mark, node, children }) => {
          const comment = comments.get(mark.attrs.comment_id);
          if (!comment) return <>{children}</>;
          const linked = node?.marks.some(({ type }) => type.name === "link");
          return <CommentAnchor comment={comment} linked={Boolean(linked)} passage={node?.text ?? "ce passage"}>
            {children}
          </CommentAnchor>;
        },
      },
    } })}
  </div>;
}

function CommentAnchor({ comment, linked, passage, children }: {
  comment: NoteComment; linked: boolean; passage: string; children: ReactNode;
}) {
  const [pinned, setPinned] = useState(false);
  const [preview, setPreview] = useState(false);
  const body = <>
    {comment.text && <p className="whitespace-pre-wrap wrap-anywhere text-sm">{comment.text}</p>}
    {comment.images?.map((src, index) => (
      // eslint-disable-next-line @next/next/no-img-element
      <img key={index} src={src} alt={`Image ${index + 1} du commentaire`} className="h-auto max-w-full rounded" />
    ))}
  </>;
  return <HoverCard.Root open={preview && !pinned} onOpenChange={(open) => setPreview(open && !pinned)}
    openDelay={250} closeDelay={150}>
    <HoverCard.Trigger>
      <span className="note-comment-anchor">
        <Popover.Root open={pinned} onOpenChange={(open) => { setPinned(open); setPreview(false); }}>
          {linked && children}
          <Popover.Trigger>
            <button type="button" aria-label={`Lire le commentaire sur « ${passage} »`}
              className="cursor-pointer rounded focus-visible:outline-2 focus-visible:outline-accent">
              {linked ? <MessageSquare size={13} className="ml-1 inline text-accent" aria-hidden="true" /> : children}
            </button>
          </Popover.Trigger>
          <Popover.Content size="1" width="320px" maxWidth="calc(100vw - 2rem)" aria-label="Commentaire"
            className="max-h-[75dvh] space-y-2 overflow-auto">{body}</Popover.Content>
        </Popover.Root>
      </span>
    </HoverCard.Trigger>
    <HoverCard.Content size="1" width="320px" maxWidth="calc(100vw - 2rem)"
      className="max-h-[75dvh] space-y-2 overflow-auto">{body}</HoverCard.Content>
  </HoverCard.Root>;
}
