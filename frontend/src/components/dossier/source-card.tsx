"use client";

import Check from "lucide-react/icons/check";
import type { MouseEvent, ReactNode } from "react";
import { SourcePreviewContent } from "@/components/dossier/source-preview";
import { categoryLabels, platformHeadingStyles, platformLabels, type Source, type SourcePlatform } from "@/lib/sources";

const publicationDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" });

export function SourceGroup({ platform, heading: Heading, count, children }: {
  platform: SourcePlatform;
  heading: "h3" | "h5";
  count: number;
  children: ReactNode;
}) {
  return <section aria-label={platformLabels[platform]}>
    <Heading className={`mb-2 flex items-center justify-between gap-3 rounded-lg border border-l-4 px-3 py-2 text-sm font-semibold ${platformHeadingStyles[platform]}`}>
      {platformLabels[platform]}<span className="text-xs font-normal">{count} {count === 1 ? "lien" : "liens"}</span>
    </Heading>
    <ul className="space-y-2">{children}</ul>
  </section>;
}

function openSourceCard(event: MouseEvent<HTMLLIElement>) {
  if (event.defaultPrevented || event.button !== 0) return;
  const target = event.target;
  if (!(target instanceof Element) || target.closest("a, button, input, textarea, select, [role='button'], [contenteditable], [data-source-notes]")) return;
  if (window.getSelection()?.isCollapsed === false) return;
  event.currentTarget.querySelector<HTMLAnchorElement>("[data-source-link]")?.click();
}

export function SourceCard({ source, heading: Heading, actions, error, children }: {
  source: Source;
  heading: "h3" | "h4" | "h6";
  actions?: ReactNode;
  error?: string;
  children?: ReactNode;
}) {
  return <li id={`source-${source.id}`} tabIndex={-1} onClick={openSourceCard}
    className={`min-w-0 cursor-pointer scroll-mt-4 rounded-lg border p-3 transition-colors focus:outline-2 focus:outline-accent ${source.is_read
      ? "border-emerald-400/20 bg-emerald-400/8 hover:border-emerald-400/35"
      : "border-line bg-control hover:border-control-line"}`}>
    <a data-source-link href={source.url} target="_blank" rel="noopener noreferrer"
      className="sr-only focus:not-sr-only focus:mb-2 focus:block focus:rounded focus:text-accent focus:outline-2 focus:outline-accent">
      Ouvrir la source : {source.title} (nouvel onglet)
    </a>
    <header className="flex items-start justify-between gap-2">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="rounded-full border border-line px-2 py-0.5 text-muted">{categoryLabels[source.category]}</span>
          {source.source_theme && <span aria-label={`Thème : ${source.source_theme}`} className="min-w-0 max-w-full rounded-full border border-tag-line bg-tag-panel px-2 py-0.5 break-words font-medium text-tag-text">{source.source_theme}</span>}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Heading className="min-w-0 break-words text-sm font-semibold">{source.title}</Heading>
          {source.is_read && <span className="inline-flex items-center gap-1 rounded-full bg-emerald-400/15 px-2 py-0.5 text-xs font-semibold text-emerald-300">
            <Check size={13} aria-hidden="true" /> Lu
          </span>}
        </div>
        {error && <p role="alert" className="mt-1 text-xs text-danger">{error}</p>}
      </div>
      {actions && <div className="flex shrink-0 gap-1">{actions}</div>}
    </header>
    {source.preview && <SourcePreviewContent preview={source.preview} />}
    {source.description && <p className="mt-1.5 whitespace-pre-wrap break-words text-sm leading-6 text-muted">{source.description}</p>}
    {children}
    {source.published_on && <footer className="mt-2 border-t border-line pt-2 text-xs leading-5 text-muted">
      <p>Publié le <time dateTime={source.published_on}>{publicationDate.format(new Date(`${source.published_on}T00:00:00`))}</time></p>
    </footer>}
  </li>;
}
