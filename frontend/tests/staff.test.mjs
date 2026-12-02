import { plainNote } from "./note-fixtures.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { getStaffContexts } from "../src/lib/staff.ts";

const entries = [{ anime_entry: { id: 20, title: "Saison 2" } }, { anime_entry: { id: 10, title: "Saison 1" } }];

test("regroupe une personne par contexte dans l’ordre des œuvres, avec présences sans crédit", () => {
  const dossier = { anime_entries: entries, staff_memberships: [{ staff_id: 1, anime_entry_id: 10 }, { staff_id: 1, anime_entry_id: 20 }],
    credits: [{ id: 7, staff_id: 1, anime_entry_id: 10, role: "Storyboard" }] };
  const contexts = getStaffContexts(dossier, 1);
  assert.deepEqual(contexts.map((context) => context.animeEntryId), [20, 10]);
  assert.equal(contexts[0].attached, true);
  assert.deepEqual(contexts[0].credits, []);
  assert.equal(contexts[1].credits[0], dossier.credits[0]);
});

test("garde les mentions générales et par œuvre distinctes, sans copier les notes", () => {
  const general = { id: 1, content: plainNote("Générale"), anime_entry_id: null };
  const local = { id: 2, content: plainNote("Locale"), anime_entry_id: 20 };
  const dossier = { anime_entries: entries, notes: [general, local],
    note_staff_links: [{ note_id: 1, staff_id: 1 }, { note_id: 2, staff_id: 1 }, { note_id: 2, staff_id: 2 }],
    sources: [{ id: 3, staff_id: 1, anime_entry_id: 10 }],
  };
  const contexts = getStaffContexts(dossier, 1);
  assert.deepEqual(contexts.map((context) => context.animeEntryId), [20, 10, null]);
  assert.equal(contexts[0].notes[0], local);
  assert.equal(contexts[2].notes[0], general);
  assert.ok(contexts.every((context) => !context.attached && context.credits.length === 0));
  assert.deepEqual(getStaffContexts(dossier, 2).map((context) => context.animeEntryId), [20]);
});

test("un crédit global conservé ne réintroduit pas une personne retirée", () => {
  const dossier = { anime_entries: entries, credits: [{ id: 7, staff_id: 1, anime_entry_id: 10 }] };
  assert.deepEqual(getStaffContexts(dossier, 1), []);
  dossier.notes = [{ id: 1, staff_id: 1, anime_entry_id: 10, content: plainNote("Mention") }];
  const contexts = getStaffContexts(dossier, 1);
  assert.equal(contexts.length, 1);
  assert.equal(contexts[0].attached, false);
  assert.deepEqual(contexts[0].credits, []);
});
