"use client";

import { NoteContent } from "@/components/notes/note-content";
import { Collapsible } from "radix-ui";
import ChevronRight from "lucide-react/icons/chevron-right";
import { useId } from "react";
import Link from "next/link";
import { useVisitedKeys } from "@/components/dossier/use-visited-keys";
import { NotesSection } from "@/components/notes/notes-section";
import { NoteStaffLinks } from "@/components/notes/note-staff-links";
import { StaffForm } from "@/components/staff/staff-form";
import { StaffRemove } from "@/components/staff/staff-remove";
import { CreditList, StaffCredits } from "@/components/staff/staff-credits";
import { compareCreditPriority, creditScopeLabel } from "@/lib/credits";
import { getStaffContexts, type StaffContext } from "@/lib/staff";
import type { Dossier, UpdateDossier } from "@/lib/notes";

export function DossierStaff({ dossier, animeEntryId, onChange, onSelectAnime }: {
  dossier: Dossier; animeEntryId: number | null; onChange: UpdateDossier; onSelectAnime?: (id: number) => void;
}) {
  const id = useId();
  const { visited, visit } = useVisitedKeys<number>();
  const Heading = animeEntryId === null ? "h2" : "h4";
  const summary = animeEntryId === null;
  const members = (dossier.staff ?? []).map((member) => {
    const contexts = getStaffContexts(dossier, member.id).filter((context) => summary || context.animeEntryId === animeEntryId);
    const credits = contexts.flatMap((context) => context.credits).sort(compareCreditPriority);
    return { member, contexts, preview: credits[0], creditCount: credits.length };
  }).filter(({ contexts }) => contexts.length > 0)
    .sort((a, b) => compareCreditPriority(a.preview, b.preview));

  return <section aria-labelledby={id} className="mt-4 rounded-xl border border-line bg-panel p-3 sm:p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <Heading id={id} className="text-lg font-semibold">{summary ? "Synthèse du staff" : "Staff"}</Heading>
      {animeEntryId !== null && <StaffForm dossier={dossier} animeEntryId={animeEntryId} onChange={onChange} />}
    </div>
    {members.length === 0 && <p className="mt-2 text-sm text-muted">{summary ? "Aucune personne dans ce dossier. Ajoutez le staff depuis une œuvre ou associez une note documentaire." : "Aucune personne pour cette œuvre."}</p>}
    {members.length > 0 && <div aria-hidden="true" className="mt-3 hidden grid-cols-[minmax(0,1fr)_4rem] gap-3 border-b border-line pb-2 text-xs font-medium text-muted md:grid">
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-3">
        <span className="pl-6">Personne</span><div className="grid grid-cols-2 gap-3"><span>Rôle</span><span>Portée</span></div>
      </div><span className="text-right">Actions</span>
    </div>}
    <div className="mt-2 divide-y divide-line">{members.map(({ member, contexts, preview, creditCount }) => {
      const contextLabel = contexts.map((context) => context.title).join(" · ");
      const previewScope = preview && creditScopeLabel(preview);
      const previewWork = summary && contexts.find((context) => context.animeEntryId === preview?.anime_entry_id)?.title;
      const previewLabel = previewWork ? `${previewScope} · ${previewWork}` : previewScope;
      return <Collapsible.Root key={member.id} onOpenChange={(open) => { if (open) visit(member.id); }} className="group/staff py-2">
        <div className="relative grid grid-cols-[minmax(0,1fr)_4rem] items-start gap-3 rounded-md hover:bg-hover">
          <Collapsible.Trigger aria-label={`Afficher les notes et crédits de ${member.name}`}
            className="absolute inset-0 w-full cursor-pointer rounded-md focus-visible:outline-2 focus-visible:outline-accent" />
          <div className="pointer-events-none grid min-w-0 gap-2 py-1 text-left text-sm md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] md:gap-3">
            <div className="flex min-w-0 items-start gap-2 font-semibold">
              <span className="shrink-0 p-0.5"><ChevronRight size={16} aria-hidden="true" className="transition-transform group-data-[state=open]/staff:rotate-90" /></span>
              <span className="min-w-0"><Link id={`${id}-staff-${member.id}`} href={`/staff/${member.id}`} prefetch={false} className="pointer-events-auto relative z-10 block break-words text-accent underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent">{member.name}</Link>{summary && <span className="block truncate text-xs font-normal text-muted" title={contextLabel}>{contextLabel}</span>}</span>
            </div>
            <span id={`${id}-credits-${member.id}`} className="min-w-0 space-y-1 pl-6 text-xs font-normal md:pl-0 md:text-sm">
              {preview ? <span className="grid grid-cols-2 gap-3">
                <span className="truncate text-main" title={preview.role ?? "Rôle à renseigner"}>{preview.role ?? "Rôle à renseigner"}</span>
                <span className="truncate text-main" title={previewLabel}>{previewLabel}</span>
              </span> : <span className="grid grid-cols-2 gap-3 text-muted"><span>Rôle à renseigner</span><span aria-label="Aucune portée">—</span></span>}
              {creditCount > 1 && <span className="block text-xs text-muted">+{creditCount - 1} crédit{creditCount > 2 ? "s" : ""}</span>}
            </span>
          </div>
          <div className="relative z-10 flex items-center justify-end">
            <StaffForm dossier={dossier} animeEntryId={animeEntryId} member={member} onChange={onChange} />
            <StaffRemove dossier={dossier} animeEntryId={animeEntryId} member={member} onChange={onChange} />
          </div>
        </div>
        <Collapsible.Content forceMount={visited.has(member.id) || undefined} className="min-w-0 pb-3 pl-6 data-[state=closed]:hidden">
          {summary ? <div className="mt-4 space-y-5">{contexts.map((context) => <section key={context.animeEntryId ?? "general"} aria-label={context.title} className="border-t border-control-line pt-5 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-center justify-between gap-2 border-l-4 border-accent bg-control px-3 py-2"><h3 className="min-w-0 break-words text-base font-semibold">{context.title}</h3>
              {context.animeEntryId !== null && onSelectAnime && <button type="button" onClick={() => { if (context.animeEntryId !== null) onSelectAnime(context.animeEntryId); }} className="rounded px-2 py-1 text-xs text-accent hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent">Voir dans l’œuvre<span className="sr-only"> : {context.title}</span></button>}
            </div>
            {context.animeEntryId !== null && <>
              {!context.attached && <p className="mt-1 text-xs text-muted">Mention documentaire ; aucune participation renseignée.</p>}
              {context.attached && context.credits.length === 0 && <p className="mt-1 text-xs text-muted">Aucun crédit renseigné.</p>}
              <CreditList credits={context.credits} />
              {context.notes.filter((note) => note.category === "staff").map((note) => <div key={note.id} className="mt-3"><p className="text-xs font-medium text-muted">Note personnelle</p><NoteContent content={note.content} className="mt-1 whitespace-pre-wrap break-words text-sm" /></div>)}
            </>}
            <StaffReferences dossier={dossier} context={context} onChange={onChange} linkSources={context.animeEntryId === null} />
          </section>)}</div> : <>
            <StaffCredits dossier={dossier} animeEntryId={animeEntryId} staffId={member.id} onChange={onChange} />
            <NotesSection dossier={dossier} animeEntryId={animeEntryId} staffId={member.id} onChange={onChange} />
            {contexts[0] && <StaffReferences dossier={dossier} context={contexts[0]} onChange={onChange} linkSources />}
          </>}
        </Collapsible.Content>
      </Collapsible.Root>;
    })}</div>
  </section>;
}

function StaffReferences({ dossier, context, onChange, linkSources }: {
  dossier: Dossier; context: StaffContext; onChange: UpdateDossier; linkSources: boolean;
}) {
  const references = context.notes.filter((note) => note.category !== "staff");
  const directSources = context.sources.filter((source) => !references.some((note) => note.source_id === source.id));
  return <>
    <p className="mt-3 text-sm font-medium">Références documentaires</p>
    {references.length === 0 && directSources.length === 0 && <p className="mt-1 text-sm text-muted">Aucune référence pour ce contexte.</p>}
    <ul className="mt-2 divide-y divide-line">{references.map((note) => {
      const source = (dossier.sources ?? []).find((item) => item.id === note.source_id);
      return <li key={note.id} className="min-w-0 py-3 first:pt-0">
        {source && (linkSources ? <a href={`#source-${source.id}`} className="break-words text-sm text-accent underline underline-offset-4">{source.title}</a> : <p className="break-words text-sm text-accent">{source.title}</p>)}
        {note.title && <p className="mt-2 break-words text-sm font-semibold">{note.title}</p>}
        <NoteContent content={note.content} className="mt-1 whitespace-pre-wrap break-words text-sm leading-6" />
        <div className="mt-2"><NoteStaffLinks dossier={dossier} note={note} onChange={onChange} /></div>
      </li>;
    })}{directSources.map((source) => <li key={`source-${source.id}`} className="py-2 text-sm">{linkSources ? <a href={`#source-${source.id}`} className="break-words text-accent underline underline-offset-4">{source.title}</a> : <span className="break-words text-accent">{source.title}</span>}</li>)}</ul>
  </>;
}
