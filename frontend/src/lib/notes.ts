import type { components } from "@/lib/api/schema";

export type Dossier = components["schemas"]["Dossier"];
export type Note = components["schemas"]["Note"];
export type UpdateDossier = (update: (dossier: Dossier) => Dossier) => void;

export function pruneStaff(dossier: Dossier): Dossier {
  const used = new Set([
    ...(dossier.staff_memberships ?? []).map((membership) => membership.staff_id),
    ...(dossier.credits ?? []).map((credit) => credit.staff_id),
    ...(dossier.notes ?? []).map((note) => note.staff_id),
    ...(dossier.sources ?? []).map((source) => source.staff_id),
    ...(dossier.note_staff_links ?? []).map((link) => link.staff_id),
  ]);
  return { ...dossier, staff: (dossier.staff ?? []).filter((member) => used.has(member.id)) };
}

export function mutationMessage(error: unknown): string {
  return error instanceof TypeError
    ? "L’enregistrement n’a pas pu être confirmé. Actualisez le dossier avant de réessayer."
    : error instanceof Error ? error.message : "Impossible d’effectuer cette opération.";
}
