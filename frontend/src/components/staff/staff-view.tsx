"use client";

import { NoteContent } from "@/components/notes/note-content";
import { Button, IconButton } from "@radix-ui/themes";
import ArrowUpRight from "lucide-react/icons/arrow-up-right";
import ChevronRight from "lucide-react/icons/chevron-right";
import { Collapsible } from "radix-ui";
import Link from "next/link";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { CreditList } from "@/components/staff/staff-credits";
import { DossierCoverImage } from "@/components/dossier/dossier-cover";
import { createStaffSource, getStaffDetail } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { groupSourcesByPlatform, platformLabels, sortSources } from "@/lib/sources";
import { getStaffProfileDossiers } from "@/lib/staff";
import { dossierContextHref } from "@/lib/dossier-navigation";
import { StaffNotes } from "@/components/notes/staff-notes";
import { SourceCard, SourceGroup } from "@/components/dossier/source-card";
import { AddSourceButton, SourceDialog } from "@/components/dossier/source-dialog";

type StaffDetail = components["schemas"]["StaffDetail"];
type LoadState =
  | { status: "loading" }
  | { status: "not_found" }
  | { status: "error"; message: string }
  | { status: "success"; detail: StaffDetail };

export function StaffView({ staffId }: { staffId: number }) {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10_000);
    let active = true;
    getStaffDetail(staffId, controller.signal)
      .then((detail) => {
        if (active) setState(detail ? { status: "success", detail } : { status: "not_found" });
      })
      .catch((caught: unknown) => {
        if (!active) return;
        const message = controller.signal.aborted ? "La lecture de la fiche a pris trop de temps. Réessayez."
          : caught instanceof TypeError ? "L’API locale est injoignable. Vérifiez que le backend est lancé."
          : caught instanceof Error ? caught.message : "Impossible de lire cette fiche staff.";
        setState({ status: "error", message });
      })
      .finally(() => clearTimeout(timeout));
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, [staffId, attempt]);

  if (state.status === "loading") return <p role="status" className="mt-5 text-muted">Chargement de la fiche staff…</p>;
  if (state.status === "not_found") return <section className="mt-5 space-y-2">
    <h1 className="text-xl font-semibold">Personne introuvable</h1>
    <p className="text-muted">Cette personne n’existe pas dans votre bibliothèque.</p>
  </section>;
  if (state.status === "error") return <section aria-label="Lecture de la fiche staff" className="mt-5 space-y-3">
    <h1 className="text-xl font-semibold">Fiche staff indisponible</h1>
    <p role="alert" className="text-danger">{state.message}</p>
    <Button type="button" size="1" variant="soft" onClick={() => {
      setState({ status: "loading" }); setAttempt((value) => value + 1);
    }}>Réessayer</Button>
  </section>;

  const { detail } = state;
  const dossiers = getStaffProfileDossiers(detail);
  const sources = new Map((detail.sources ?? []).map((source) => [source.id, source]));
  const personalSources = (detail.sources ?? []).filter((source) => source.franchise_id === null);

  return <article aria-labelledby="staff-title" className="mt-4 rounded-2xl border border-line bg-panel/30 p-3 sm:p-5">
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-medium tracking-widest text-accent uppercase">Staff</p>
        <h1 id="staff-title" className="mt-1 break-words text-2xl font-semibold tracking-tight">{detail.staff.name}</h1>
      </div>
      {detail.staff.anilist_id != null && <a href={`https://anilist.co/staff/${detail.staff.anilist_id}`}
        target="_blank" rel="noopener noreferrer" className="text-sm text-accent underline underline-offset-4">Fiche AniList ↗</a>}
    </header>

    <StaffDocumentation key={staffId} staff={detail.staff} sources={personalSources} onSaved={(source) => {
      setState((current) => current.status === "success" && current.detail.staff.id === staffId
        ? { ...current, detail: { ...current.detail, sources: [...(current.detail.sources ?? []), source] } } : current);
    }} />

    <StaffNotes staffId={staffId} notes={detail.general_notes ?? []}
      onChange={(notes) => setState((current) => current.status === "success"
        ? { ...current, detail: { ...current.detail, general_notes: notes } } : current)} />

    <section aria-labelledby="staff-dossiers-title" className="mt-5 border-t border-line pt-4">
      <h2 id="staff-dossiers-title" className="text-lg font-semibold">Dossiers</h2>
      {dossiers.length === 0 && <p className="mt-2 text-sm text-muted">Aucune présence ni note associée dans vos dossiers.</p>}
      {dossiers.map(({ dossier, contexts }) => <Collapsible.Root key={dossier.id} className="border-b border-line py-2">
        <div className="relative flex items-center gap-3 rounded-md p-2 hover:bg-hover">
          <Collapsible.Trigger aria-label={`Afficher les œuvres de ${dossier.name}`} className="peer absolute inset-0 w-full rounded-md focus-visible:outline-2 focus-visible:outline-accent" />
          <span aria-hidden="true" className="pointer-events-none h-16 w-12 shrink-0 overflow-hidden rounded-md border border-line">
            <DossierCoverImage franchise={dossier} />
          </span>
          <h3 className="pointer-events-none flex min-w-0 flex-1 items-center gap-1">
            <span className="min-w-0 text-left text-base font-semibold break-words text-accent">{dossier.name}</span>
            <IconButton asChild size="1" variant="ghost" className="pointer-events-auto relative z-10 shrink-0">
              <Link href={dossierContextHref(dossier.id)} prefetch={false} aria-label={`Ouvrir le dossier ${dossier.name}`} title="Ouvrir le dossier"><ArrowUpRight size={15} aria-hidden="true" /></Link>
            </IconButton>
          </h3>
          <ChevronRight size={18} aria-hidden="true" className="pointer-events-none shrink-0 text-muted transition-transform peer-data-[state=open]:rotate-90" />
        </div>
        <Collapsible.Content className="pb-2 pl-3 sm:pl-16">
          {contexts.map((context) => <StaffWorkCollapsible key={context.animeEntryId ?? "general"} context={context} sources={sources} franchiseId={dossier.id} />)}
        </Collapsible.Content>
      </Collapsible.Root>)}
    </section>
  </article>;
}

type ProfileContext = ReturnType<typeof getStaffProfileDossiers>[number]["contexts"][number];
type Source = components["schemas"]["Source"];

function StaffDocumentation({ staff, sources, onSaved }: {
  staff: StaffDetail["staff"];
  sources: Source[];
  onSaved: (source: Source) => void;
}) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const addButton = useRef<HTMLButtonElement>(null);
  const groups = groupSourcesByPlatform(sortSources(sources));

  return <section aria-labelledby="staff-source-title" className="mt-4 rounded-xl border border-line bg-panel p-3 sm:p-4">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <h2 id="staff-source-title" className="text-lg font-semibold tracking-tight">Documentation</h2>
      <AddSourceButton ref={addButton} onClick={() => setOpen(true)} />
    </div>
    {groups.size === 0 ? <p className="mt-3 rounded-lg border border-dashed border-line p-3 text-sm leading-6 text-muted">
      Aucun lien pour le moment. Ajoutez une publication, un article ou une vidéo pour commencer votre documentation.
    </p> : <div className="mt-4 space-y-4">
      {Array.from(groups, ([platform, group]) => <SourceGroup key={platform} platform={platform} heading="h3" count={group.length}>
        {group.map((source) => <SourceCard key={source.id} source={source} heading="h4" />)}
      </SourceGroup>)}
    </div>}
    <SourceDialog open={open} onOpenChange={(value) => { if (!saving) setOpen(value); }}
      returnFocus={() => addButton.current?.focus()} form={{
        source: null, contextLabel: staff.name, onBusyChange: setSaving, onSave: async (body) => {
          onSaved(await createStaffSource(staff.id, body));
          setOpen(false);
        },
      }} />
  </section>;
}

function StaffWorkCollapsible({ context, sources, franchiseId }: { context: ProfileContext; sources: ReadonlyMap<number, Source>; franchiseId?: number }) {
  return <Collapsible.Root className="min-w-0 border-l-2 border-line pl-3">
    <div className="relative flex items-center gap-2 rounded-md px-2 py-2 hover:bg-hover">
      <Collapsible.Trigger aria-label={`Afficher les notes et crédits de ${context.title}`} className="peer absolute inset-0 w-full rounded-md focus-visible:outline-2 focus-visible:outline-accent" />
      {context.animeEntryId != null && <StaffAnimeThumbnail src={context.coverImage} title={context.title} />}
      <h4 className="pointer-events-none flex min-w-0 flex-1 items-center gap-1">
        <span className="min-w-0 text-left text-sm font-semibold break-words">{context.title}</span>
        {franchiseId != null && context.animeEntryId != null && <IconButton asChild size="1" variant="ghost" className="pointer-events-auto relative z-10 shrink-0">
          <Link href={dossierContextHref(franchiseId, context.animeEntryId)} prefetch={false} aria-label={`Ouvrir l’œuvre ${context.title}`} title="Ouvrir l’œuvre"><ArrowUpRight size={15} aria-hidden="true" /></Link>
        </IconButton>}
      </h4>
      <ChevronRight size={16} aria-hidden="true" className="pointer-events-none shrink-0 text-muted transition-transform peer-data-[state=open]:rotate-90" />
    </div>
    <Collapsible.Content className="px-2 pb-3">
      {context.animeEntryId != null && <section aria-label={`Crédits de ${context.title}`}>
        <h5 className="text-sm font-semibold">Crédits</h5>
        {context.credits.length > 0 ? <CreditList credits={context.credits} />
          : <p className="mt-1 text-xs text-muted">{context.attached ? "Présence au staff, aucun crédit renseigné." : "Mention documentaire, aucun crédit renseigné."}</p>}
      </section>}
      <section className="mt-3" aria-label={`Notes de ${context.title}`}>
        <h5 className="text-sm font-semibold">Notes</h5>
        {context.notes.length === 0 && <p className="mt-1 text-sm text-muted">Aucune note associée.</p>}
        {context.notes.map((note) => {
          const source = note.source_id != null ? sources.get(note.source_id) : null;
          return <div key={note.id} className="mt-2 border-t border-line py-2">
            <p className="break-words text-xs text-muted">{source ? <Link href={dossierContextHref(note.franchise_id, source.anime_entry_id, source.id)} prefetch={false}
              className="text-accent underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent">{platformLabels[source.platform]} · {source.title}<span className="sr-only"> — retrouver la source dans le dossier</span></Link> : "Note personnelle"}</p>
            <NoteContent content={note.content} className="mt-1 whitespace-pre-wrap break-words text-sm" />
            {source && <a href={source.url} target="_blank" rel="noopener noreferrer" className="mt-1 block break-all text-xs text-muted underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent">{source.url}<span className="sr-only"> (nouvel onglet)</span></a>}
          </div>;
        })}
      </section>
      {context.sources.map((source) => <div key={source.id} className="mt-2 border-t border-line py-2">
        {source.franchise_id !== null && <Link href={dossierContextHref(source.franchise_id, source.anime_entry_id, source.id)} prefetch={false} className="break-words text-sm font-medium text-accent underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent">{source.title}<span className="sr-only"> — retrouver la source dans le dossier</span></Link>}
        <p className="mt-1 text-xs text-muted">{platformLabels[source.platform]}</p>
        {source.description && <p className="mt-1 whitespace-pre-wrap break-words text-sm">{source.description}</p>}
        <a href={source.url} target="_blank" rel="noopener noreferrer" className="mt-1 block break-all text-xs text-muted underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent">{source.url}<span className="sr-only"> (nouvel onglet)</span></a>
      </div>)}
    </Collapsible.Content>
  </Collapsible.Root>;
}

function StaffAnimeThumbnail({ src, title }: { src: string | null; title: string }) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  return <span aria-hidden="true" className="pointer-events-none relative flex h-12 w-8 shrink-0 items-center justify-center overflow-hidden rounded border border-line bg-control text-sm font-semibold text-accent">
    {src && src !== failedSrc
      ? <Image src={src} alt="" fill sizes="32px" unoptimized loading="lazy" referrerPolicy="no-referrer" className="object-cover object-top" onError={() => setFailedSrc(src)} />
      : title.slice(0, 1).toLocaleUpperCase("fr-FR")}
  </span>;
}
