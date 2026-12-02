import assert from "node:assert/strict";
import { test } from "node:test";
import { filterDossiersByName } from "../src/components/dossier/dossier-search-filter.ts";
import { dossierBroadcastGroup, dossierGalleryGroup, dossierDocumentationStatus, filterDossiersBySeason, gallerySeasonOptions, galleryGroups } from "../src/lib/dossier-gallery.ts";

const broadcast = (status, season = "WINTER", year = 2026) => ({ status, season, year });
const dossier = (id, name, broadcasts) => ({ franchise: { id, name }, broadcasts, documentation_statuses: ["todo"] });

test("le dossier n’est documenté que si toutes les œuvres le sont", () => {
  assert.equal(dossierDocumentationStatus(["documented", "documented"]), "documented");
  assert.equal(dossierDocumentationStatus(["documented", "todo"]), "todo");
  assert.equal(dossierDocumentationStatus(["documented", "in_progress"]), "in_progress");
  assert.equal(dossierDocumentationStatus(["todo", "in_progress"]), "in_progress");
  assert.equal(dossierDocumentationStatus(["in_progress", "todo", "documented"]), "in_progress");
  assert.equal(dossierDocumentationStatus([]), "todo");
});

test("la documentation en cours possède son groupe prioritaire sans doublon avec la diffusion", () => {
  const entry = dossier(1, "Franchise", [broadcast("FINISHED"), broadcast("RELEASING")]);
  entry.documentation_statuses = ["documented", "in_progress"];
  assert.equal(dossierGalleryGroup(entry), "documentation");
  assert.equal(galleryGroups[0].id, "documentation");
  assert.equal(galleryGroups.filter((group) => dossierGalleryGroup(entry) === group.id).length, 1);
  entry.documentation_statuses = ["documented", "todo"];
  assert.equal(dossierGalleryGroup(entry), "ongoing");
  entry.broadcasts = [broadcast("FINISHED")];
  assert.equal(dossierGalleryGroup(entry), "other");
});

test("toute œuvre en diffusion classe le dossier en cours, indépendamment de son ordre", () => {
  for (const entries of [[broadcast("FINISHED"), broadcast("RELEASING")],
    [broadcast("RELEASING"), broadcast("NOT_YET_RELEASED")],
    [broadcast(null), broadcast("RELEASING")]]) {
    assert.equal(dossierBroadcastGroup(entries), "ongoing");
    assert.equal(dossierBroadcastGroup(entries.toReversed()), "ongoing");
  }
});

test("sans œuvre en diffusion, le dossier appartient au groupe sans nom", () => {
  assert.equal(dossierBroadcastGroup([broadcast("FINISHED"), broadcast("FINISHED")]), "other");
  assert.equal(dossierBroadcastGroup([broadcast("FINISHED"), broadcast("NOT_YET_RELEASED")]), "other");
  for (const status of [null, "HIATUS", "CANCELLED", "NEW_STATUS"]) {
    assert.equal(dossierBroadcastGroup([broadcast("FINISHED"), broadcast(status)]), "other");
  }
  assert.equal(dossierBroadcastGroup([]), "other");
});

test("la recherche par nom ignore accents et casse, et se combine avec toute saison du dossier", () => {
  const first = dossier(1, "L’Été de Frieren", [broadcast("FINISHED", "WINTER", 2025), broadcast("RELEASING", "FALL", 2026)]);
  const second = dossier(2, "Autre dossier", [broadcast("FINISHED", "FALL", 2026)]);
  const entries = [first, second];
  assert.deepEqual(filterDossiersByName(filterDossiersBySeason(entries, "2026-FALL"), " ETE "), [first]);
  assert.deepEqual(filterDossiersByName(filterDossiersBySeason(entries, "2026-WINTER"), "FRIEREN"), []);
  assert.deepEqual(filterDossiersByName(filterDossiersBySeason(entries, "all"), ""), entries);
  assert.equal(dossierBroadcastGroup(filterDossiersBySeason([first], "2025-WINTER")[0].broadcasts), "ongoing");
});

test("les options de saisons sont uniques, récentes en premier, et les inconnues restent filtrables", () => {
  const known = dossier(1, "Connu", [broadcast("FINISHED", "WINTER", 2025), broadcast("RELEASING", "FALL", 2026)]);
  const mixed = dossier(2, "Partiel", [broadcast("FINISHED", "WINTER", 2025), broadcast(null, null, null)]);
  assert.deepEqual(gallerySeasonOptions([known, mixed]).map(({ value, label }) => ({ value, label })),
    [{ value: "2026-FALL", label: "Automne 2026" }, { value: "2025-WINTER", label: "Hiver 2025" }]);
  assert.deepEqual(filterDossiersBySeason([known, mixed], "unknown"), [mixed]);
});
