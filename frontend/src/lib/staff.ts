import type { components } from "./api/schema";

type Dossier = components["schemas"]["Dossier"];

export function getStaffContexts(dossier: Dossier, staffId: number) {
  const linkedNotes = new Set((dossier.note_staff_links ?? []).filter((link) => link.staff_id === staffId).map((link) => link.note_id));
  const contexts = [
    ...dossier.anime_entries.map(({ anime_entry: anime }) => ({ animeEntryId: anime.id as number | null, title: anime.title })),
    { animeEntryId: null, title: "Documentation générale" },
  ];
  return contexts.map((context) => {
    const attached = (dossier.staff_memberships ?? []).some((item) => item.staff_id === staffId && item.anime_entry_id === context.animeEntryId);
    const notes = (dossier.notes ?? []).filter((note) => (note.anime_entry_id ?? null) === context.animeEntryId && (note.staff_id === staffId || linkedNotes.has(note.id)));
    const sources = (dossier.sources ?? []).filter((source) => (source.anime_entry_id ?? null) === context.animeEntryId && source.staff_id === staffId);
    const credits = attached ? (dossier.credits ?? []).filter((credit) => credit.staff_id === staffId && credit.anime_entry_id === context.animeEntryId) : [];
    return { ...context, attached, notes, sources, credits };
  }).filter((context) => context.attached || context.notes.length > 0 || context.sources.length > 0);
}

export type StaffContext = ReturnType<typeof getStaffContexts>[number];

type StaffDetail = components["schemas"]["StaffDetail"];

export function getStaffProfileDossiers(detail: StaffDetail) {
  const animeContexts = [
    ...(detail.anime_entries ?? []).map((anime) => ({ animeEntryId: anime.id as number | null, title: anime.title, coverImage: anime.details?.cover_image ?? null })),
    { animeEntryId: null, title: "Documentation générale", coverImage: null },
  ];
  return (detail.dossiers ?? []).map((dossier) => {
    const notes = (detail.notes ?? []).filter((note) => note.franchise_id === dossier.id);
    const referencedSources = new Set(notes.map((note) => note.source_id));
    const sources = (detail.sources ?? []).filter((source) => source.franchise_id === dossier.id
      && source.staff_id === detail.staff.id && !referencedSources.has(source.id));
    const contexts = animeContexts.map((context) => {
      const credits = (detail.credits ?? []).filter((credit) => credit.anime_entry_id === context.animeEntryId);
      return {
        ...context,
        attached: (detail.staff_memberships ?? []).some((membership) => membership.franchise_id === dossier.id
          && membership.anime_entry_id === context.animeEntryId),
        credits,
        hasCredit: credits.length > 0,
        notes: notes.filter((note) => (note.anime_entry_id ?? null) === context.animeEntryId),
        sources: sources.filter((source) => (source.anime_entry_id ?? null) === context.animeEntryId),
      };
    }).filter((context) => context.attached || context.notes.length > 0 || context.sources.length > 0);
    return { dossier, contexts };
  });
}
