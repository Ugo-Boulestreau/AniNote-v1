import { plainNote } from "./note-fixtures.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { getStaffProfileDossiers } from "../src/lib/staff.ts";

const detail = {
  staff: { id: 1, name: "Personne" },
  anime_entries: [{ id: 10, title: "Œuvre créditée" }, { id: 20, title: "Mention seule" }, { id: 30, title: "Présence seule" }],
  dossiers: [{ id: 100, name: "Premier dossier" }, { id: 200, name: "Deuxième dossier" }],
  credits: [{ id: 1, staff_id: 1, anime_entry_id: 10, role: "Storyboard" }],
  staff_memberships: [{ franchise_id: 100, anime_entry_id: 10, staff_id: 1 },
    { franchise_id: 100, anime_entry_id: 30, staff_id: 1 }],
  notes: [
    { id: 1, franchise_id: 100, anime_entry_id: 10, source_id: null, content: plainNote("Note du premier dossier") },
    { id: 2, franchise_id: 200, anime_entry_id: 10, source_id: null, content: plainNote("Note du deuxième dossier") },
    { id: 3, franchise_id: 100, anime_entry_id: 20, source_id: 4, content: plainNote("Mention documentaire") },
    { id: 4, franchise_id: 100, anime_entry_id: null, source_id: 5, content: plainNote("Mention générale") },
  ],
  sources: [
    { id: 4, franchise_id: 100, anime_entry_id: 20, staff_id: 1, title: "Source déjà citée sous la note" },
    { id: 5, franchise_id: 100, anime_entry_id: null, staff_id: null, title: "Source générale de la note" },
    { id: 6, franchise_id: 200, anime_entry_id: null, staff_id: 1, title: "Source directe sans note" },
  ],
};

test("les notes de deux dossiers restent séparées même pour une même œuvre", () => {
  const groups = getStaffProfileDossiers(detail);
  assert.deepEqual(groups.map((group) => group.dossier.id), [100, 200]);
  assert.deepEqual(groups[0].contexts.find((context) => context.animeEntryId === 10).notes.map((note) => note.id), [1]);
  assert.deepEqual(groups[1].contexts.find((context) => context.animeEntryId === 10).notes.map((note) => note.id), [2]);
  for (const group of groups) {
    assert.deepEqual(group.contexts.find((context) => context.animeEntryId === 10).credits, detail.credits);
  }
});

test("mentions générales et présences sans crédit restent distinctes", () => {
  const contexts = getStaffProfileDossiers(detail)[0].contexts;
  const mention = contexts.find((context) => context.animeEntryId === 20);
  assert.equal(mention.attached, false);
  assert.equal(mention.hasCredit, false);
  assert.deepEqual(mention.credits, []);
  const presence = contexts.find((context) => context.animeEntryId === 30);
  assert.equal(presence.attached, true);
  assert.equal(presence.hasCredit, false);
  assert.deepEqual(presence.notes, []);
  const general = contexts.find((context) => context.animeEntryId === null);
  assert.deepEqual(general.credits, []);
  assert.deepEqual(general.notes.map((note) => note.id), [4]);
});

test("une source citée par une note n’est pas affichée une seconde fois comme source directe", () => {
  const groups = getStaffProfileDossiers(detail);
  assert.deepEqual(groups[0].contexts.flatMap((context) => context.sources), []);
  assert.deepEqual(groups[1].contexts.find((context) => context.animeEntryId === null).sources.map((source) => source.id), [6]);
  assert.deepEqual(getStaffProfileDossiers({ staff: { id: 1 } }), []);
});
