import createClient from "openapi-fetch";

import type { components, paths } from "@/lib/api/schema";

export const apiBaseUrl = process.env.NEXT_PUBLIC_ANINOTE_API_URL ?? "http://127.0.0.1:8000";
const apiClient = createClient<paths>({ baseUrl: apiBaseUrl });

export async function getStaffDetail(staffId: number, signal: AbortSignal) {
  const { data, error, response } = await apiClient.GET("/staff/{staff_id}", {
    params: { path: { staff_id: staffId } }, signal, cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de lire cette fiche staff.");
  return data;
}

export async function setAnimeDocumentationStatus(franchiseId: number, animeId: number, documentationStatus: components["schemas"]["DocumentationStatus"]) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/anime/{anime_id}/documentation-status", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId } }, body: { documentation_status: documentationStatus },
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de modifier l’état de documentation.");
  return data;
}

export async function removeDossierAnime(franchiseId: number, animeId: number) {
  const { data, error, response } = await apiClient.DELETE("/dossiers/{franchise_id}/anime/{anime_id}", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId } }, signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Le retrait n’a pas pu être confirmé. Actualisez le dossier pour vérifier son état.");
  return data;
}

export async function addDossierAnime(franchiseId: number, body: components["schemas"]["AnimeEntryBase"]) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/anime", {
    params: { path: { franchise_id: franchiseId } }, body, signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’ajouter cette œuvre au dossier.");
  return data;
}

export async function previewSource(url: string, signal: AbortSignal, refresh = false) {
  const { data, response } = await apiClient.POST("/sources/preview", { body: { url, refresh }, signal });
  if (!response.ok || !data) throw new Error("Impossible de charger l’aperçu. Le lien peut être enregistré sans aperçu.");
  return data;
}

// Partager seulement l’initialisation en cours ; la fiche persistée vit en SQLite.
const pendingAnimeDetails = new Map<string, Promise<components["schemas"]["AnimeEntry"]>>();

export function initializeAnimeDetails(franchiseId: number, animeId: number) {
  const key = `${franchiseId}:${animeId}`;
  const pending = pendingAnimeDetails.get(key);
  if (pending) return pending;
  const request = apiClient.POST("/dossiers/{franchise_id}/anime/{anime_id}/details", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId } }, signal: AbortSignal.timeout(30_000),
  }).then(({ data, error, response }) => {
    if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’enregistrer les détails de cette œuvre.");
    return data;
  }).finally(() => pendingAnimeDetails.delete(key));
  pendingAnimeDetails.set(key, request);
  return request;
}

export async function refreshAnimeDetails(franchiseId: number, animeId: number) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/anime/{anime_id}/details/refresh", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId } }, signal: AbortSignal.timeout(30_000),
  });
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’actualiser les détails AniList. Les données enregistrées sont conservées.");
  return data;
}

export async function setDossierCover(franchiseId: number, coverImage: string | null) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/cover", {
    params: { path: { franchise_id: franchiseId } }, body: { cover_image: coverImage }, signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’enregistrer cette couverture.");
  return data;
}

export async function uploadDossierCover(franchiseId: number, file: File) {
  const form = new FormData();
  form.set("file", file);
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/cover/file", {
    params: { path: { franchise_id: franchiseId } }, body: { file: file.name },
    bodySerializer: () => form, signal: AbortSignal.timeout(20_000),
  });
  if (!response.ok || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’importer cette image.");
  return data;
}

function staffError(detail: unknown): string {
  return typeof detail === "string" ? detail : "Impossible de modifier le staff. Vérifiez les champs saisis.";
}

export async function createStaff(body: components["schemas"]["StaffCreate"]) {
  const { data, error, response } = await apiClient.POST("/staff", { body });
  if (response.status !== 201 || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function createStaffSource(staffId: number, body: components["schemas"]["SourceBase"]) {
  const { data, error, response } = await apiClient.POST("/staff/{staff_id}/sources", {
    params: { path: { staff_id: staffId } }, body,
  });
  if (response.status !== 201 || !data) throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’ajouter la source.");
  return data;
}

export async function createCredit(franchiseId: number, animeId: number, staffId: number, body: components["schemas"]["CreditBase"]) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/anime/{anime_id}/staff/{staff_id}/credits", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId, staff_id: staffId } }, body,
  });
  if (response.status !== 201 || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function updateCredit(franchiseId: number, animeId: number, staffId: number, creditId: number, body: components["schemas"]["CreditBase"]) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/anime/{anime_id}/staff/{staff_id}/credits/{credit_id}", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId, staff_id: staffId, credit_id: creditId } }, body,
  });
  if (!response.ok || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function deleteCredit(franchiseId: number, animeId: number, staffId: number, creditId: number) {
  const { data, error, response } = await apiClient.DELETE("/dossiers/{franchise_id}/anime/{anime_id}/staff/{staff_id}/credits/{credit_id}", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId, staff_id: staffId, credit_id: creditId } },
  });
  if (!response.ok || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function listStaff(signal: AbortSignal) {
  const { data, error, response } = await apiClient.GET("/staff", { signal, cache: "no-store" });
  if (!response.ok || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function listStaffGallery(signal: AbortSignal) {
  const { data, error, response } = await apiClient.GET("/staff/gallery", { signal, cache: "no-store" });
  if (!response.ok || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function attachStaff(franchiseId: number, animeId: number, body: components["schemas"]["StaffAttachRequest"]) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/anime/{anime_id}/staff", {
    params: { path: { franchise_id: franchiseId, anime_id: animeId } }, body,
  });
  if (response.status !== 201 || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function renameStaff(staffId: number, name: string) {
  const { data, error, response } = await apiClient.PUT("/staff/{staff_id}", {
    params: { path: { staff_id: staffId } }, body: { name },
  });
  if (!response.ok || !data) throw new Error(staffError(error?.detail));
  return data;
}

export async function detachStaff(franchiseId: number, staffId: number, animeId: number | null) {
  const result = animeId === null
    ? await apiClient.DELETE("/dossiers/{franchise_id}/staff/{staff_id}", {
      params: { path: { franchise_id: franchiseId, staff_id: staffId } },
    })
    : await apiClient.DELETE("/dossiers/{franchise_id}/anime/{anime_id}/staff/{staff_id}", {
      params: { path: { franchise_id: franchiseId, anime_id: animeId, staff_id: staffId } },
    });
  if (!result.response.ok || !result.data) throw new Error(staffError(result.error?.detail));
  return result.data;
}

function noteError(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => typeof item?.msg === "string" ? item.msg : "Champ invalide").join(" ");
  return "Impossible d’enregistrer la note. Vérifiez les champs saisis.";
}

export async function createNote(franchiseId: number, body: components["schemas"]["NoteCreateRequest"]) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/notes", {
    params: { path: { franchise_id: franchiseId } }, body,
  });
  if (response.status !== 201 || !data) throw new Error(noteError(error?.detail));
  return data;
}

export async function updateNote(franchiseId: number, noteId: number, body: components["schemas"]["NoteBase"]) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/notes/{note_id}", {
    params: { path: { franchise_id: franchiseId, note_id: noteId } }, body,
  });
  if (!response.ok || !data) throw new Error(noteError(error?.detail));
  return data;
}

export async function deleteNote(franchiseId: number, noteId: number) {
  const { error, response } = await apiClient.DELETE("/dossiers/{franchise_id}/notes/{note_id}", {
    params: { path: { franchise_id: franchiseId, note_id: noteId } },
  });
  if (response.status !== 204) throw new Error(noteError(error?.detail));
}

export async function createStaffNote(staffId: number, body: components["schemas"]["NoteBase"]) {
  const { data, error, response } = await apiClient.POST("/staff/{staff_id}/notes", {
    params: { path: { staff_id: staffId } }, body, signal: AbortSignal.timeout(10_000),
  });
  if (response.status !== 201 || !data) throw new Error(noteError(error?.detail));
  return data;
}

export async function updateStaffNote(staffId: number, noteId: number, body: components["schemas"]["NoteBase"]) {
  const { data, error, response } = await apiClient.PUT("/staff/{staff_id}/notes/{note_id}", {
    params: { path: { staff_id: staffId, note_id: noteId } }, body, signal: AbortSignal.timeout(10_000),
  });
  if (response.status !== 200 || !data) throw new Error(noteError(error?.detail));
  return data;
}

export async function deleteStaffNote(staffId: number, noteId: number) {
  const { error, response } = await apiClient.DELETE("/staff/{staff_id}/notes/{note_id}", {
    params: { path: { staff_id: staffId, note_id: noteId } }, signal: AbortSignal.timeout(10_000),
  });
  if (response.status !== 204) throw new Error(noteError(error?.detail));
}

export async function addNoteStaffLink(franchiseId: number, noteId: number, body: components["schemas"]["NoteStaffLinkRequest"]) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/notes/{note_id}/staff-links", {
    params: { path: { franchise_id: franchiseId, note_id: noteId } }, body,
  });
  if (response.status !== 201 || !data) throw new Error(noteError(error?.detail));
  return data;
}

export async function removeNoteStaffLink(franchiseId: number, noteId: number, staffId: number) {
  const { error, response } = await apiClient.DELETE("/dossiers/{franchise_id}/notes/{note_id}/staff-links/{staff_id}", {
    params: { path: { franchise_id: franchiseId, note_id: noteId, staff_id: staffId } },
  });
  if (response.status !== 204) throw new Error(noteError(error?.detail));
}

export async function searchAnime(q: string, page: number, signal: AbortSignal) {
  const { data, error, response } = await apiClient.GET("/anime/search", {
    params: { query: { q, page } },
    signal,
    cache: "no-store",
  });

  if (!response.ok || !data) {
    const detail = error?.detail;
    throw new Error(typeof detail === "string" ? detail : "La recherche a échoué. Vérifiez le titre saisi, puis réessayez.");
  }

  return data;
}

export async function exploreAnimeRelations(anilistId: number, signal: AbortSignal) {
  const { data, error, response } = await apiClient.GET("/anime/{anilist_id}/relations", {
    params: { path: { anilist_id: anilistId } },
    signal,
    cache: "no-store",
  });

  if (!response.ok || !data) {
    const detail = error?.detail;
    throw new Error(typeof detail === "string" ? detail : "L’exploration a échoué. Réessayez.");
  }

  return data;
}

export class DossierAnimeConflictError extends Error {}

export async function createDossier(
  body: components["schemas"]["DossierCreate"],
  { rejectExisting = false }: { rejectExisting?: boolean } = {},
) {
  const { data, error, response } = await apiClient.POST("/dossiers", {
    body,
    ...(rejectExisting && { params: { query: { reject_existing: true } }, signal: AbortSignal.timeout(10_000) }),
  });

  if (response.status === 409) {
    throw new DossierAnimeConflictError("L’œuvre figure déjà dans un dossier.");
  }
  if (response.status !== 201 || !data) {
    const detail = error?.detail;
    throw new Error(typeof detail === "string" ? detail : "L’enregistrement a échoué. Vérifiez le nom et les œuvres retenues.");
  }

  return data;
}

export async function listDossiers(signal: AbortSignal) {
  const { data, response } = await apiClient.GET("/dossiers", {
    signal,
    cache: "no-store",
  });

  if (!response.ok || !data) {
    throw new Error("Impossible de lire la liste des dossiers. Réessayez.");
  }

  return data;
}

function captureInboxError(detail: unknown, fallback: string): string {
  return typeof detail === "string" ? detail : fallback;
}

export async function syncCaptureInbox() {
  const { data, error, response } = await apiClient.POST("/capture-inbox/sync", {
    signal: AbortSignal.timeout(10_000),
    cache: "no-store",
  });
  if (!response.ok || !data) {
    throw new Error(captureInboxError(error?.detail, "Impossible de synchroniser la boîte de captures."));
  }
  return data;
}

export async function importCapture(captureId: string, franchiseId: number, title: string, animeEntryId: number | null = null) {
  const { data, error, response } = await apiClient.POST("/capture-inbox/import", {
    body: { capture_id: captureId, franchise_id: franchiseId, title, anime_entry_id: animeEntryId },
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) {
    throw new Error(captureInboxError(error?.detail, "Impossible d’importer cette capture."));
  }
  return data;
}

export async function renameDossier(franchiseId: number, name: string) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/name", {
    params: { path: { franchise_id: franchiseId } },
    body: { name },
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de renommer ce dossier. Vérifiez le nom saisi.");
  }
  return data;
}

export async function deleteDossier(franchiseId: number) {
  const { error, response } = await apiClient.DELETE("/dossiers/{franchise_id}", {
    params: { path: { franchise_id: franchiseId } },
    signal: AbortSignal.timeout(10_000),
  });
  if (response.status !== 204) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de supprimer ce dossier. Réessayez.");
  }
}

export async function reorderDossierAnime(franchiseId: number, animeEntryIds: number[]) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/anime-order", {
    params: { path: { franchise_id: franchiseId } },
    body: { anime_entry_ids: animeEntryIds },
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’enregistrer l’ordre des œuvres. Réessayez.");
  }
  return data;
}

export async function getDossier(franchiseId: number, signal: AbortSignal) {
  const { data, error, response } = await apiClient.GET("/dossiers/{franchise_id}", {
    params: { path: { franchise_id: franchiseId } },
    signal,
  });

  if (!response.ok || !data) {
    const detail = error?.detail;
    throw new Error(typeof detail === "string" ? detail : "Impossible de lire ce dossier.");
  }

  return data;
}

export async function createSource(franchiseId: number, body: components["schemas"]["SourceCreateRequest"]) {
  const { data, error, response } = await apiClient.POST("/dossiers/{franchise_id}/sources", {
    params: { path: { franchise_id: franchiseId } }, body,
  });
  if (response.status !== 201 || !data) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible d’enregistrer le lien. Vérifiez les champs saisis.");
  }
  return data;
}

export async function updateSource(franchiseId: number, sourceId: number, body: components["schemas"]["SourceBase"]) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/sources/{source_id}", {
    params: { path: { franchise_id: franchiseId, source_id: sourceId } }, body,
  });
  if (!response.ok || !data) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de modifier le lien. Vérifiez les champs saisis.");
  }
  return data;
}

export async function setSourceReadStatus(franchiseId: number, sourceId: number, isRead: boolean) {
  const { data, error, response } = await apiClient.PUT("/dossiers/{franchise_id}/sources/{source_id}/read-status", {
    params: { path: { franchise_id: franchiseId, source_id: sourceId } },
    body: { is_read: isRead },
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !data) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de modifier l’état de lecture.");
  }
  return data;
}

export async function deleteSource(franchiseId: number, sourceId: number) {
  const { error, response } = await apiClient.DELETE("/dossiers/{franchise_id}/sources/{source_id}", {
    params: { path: { franchise_id: franchiseId, source_id: sourceId } },
  });
  if (response.status !== 204) {
    throw new Error(typeof error?.detail === "string" ? error.detail : "Impossible de supprimer ce lien. Réessayez.");
  }
}
