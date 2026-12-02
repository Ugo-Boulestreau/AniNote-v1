import assert from "node:assert/strict";
import { test } from "node:test";
import { dossierContextHref, readContextId, resolveDossierContext } from "../src/lib/dossier-navigation.ts";

const dossier = {
  anime_entries: [{ anime_entry: { id: 10 } }, { anime_entry: { id: 20 } }],
  sources: [{ id: 1, anime_entry_id: 20 }, { id: 2, anime_entry_id: null }],
};

test("les paramètres absents, répétés ou invalides ne sélectionnent aucun identifiant", () => {
  for (const value of [undefined, ["10", "20"], "0", "-1", "1.2", "abc", "9007199254740992"]) {
    assert.equal(readContextId(value), undefined);
  }
  assert.equal(readContextId("20"), 20);
});

test("la source sélectionne son œuvre même si l’URL indique un autre onglet", () => {
  assert.deepEqual(resolveDossierContext(dossier, 10, 1), { animeId: 20, sourceId: 1, generalOpen: false });
  assert.deepEqual(resolveDossierContext(dossier, 20, 2), { animeId: 10, sourceId: 2, generalOpen: true });
});

test("une œuvre ou source absente du dossier est ignorée", () => {
  assert.equal(resolveDossierContext(dossier, 99, 99).animeId, 10);
  assert.deepEqual(resolveDossierContext(dossier, 20, 99), { animeId: 20, sourceId: undefined, generalOpen: false });
});

test("les liens conservent le dossier, l’œuvre et l’ancre documentaire", () => {
  assert.equal(dossierContextHref(3), "/dossiers/3");
  assert.equal(dossierContextHref(3, 20), "/dossiers/3?anime=20");
  assert.equal(dossierContextHref(3, 20, 1), "/dossiers/3?anime=20&source=1#source-1");
  assert.equal(dossierContextHref(3, null, 2), "/dossiers/3?source=2#source-2");
});
