import assert from "node:assert/strict";
import { test } from "node:test";
import { compareCreditPriority, parseEpisodes } from "../src/lib/credits.ts";

test("classe le staff par portée, puis selon le rôle du meilleur crédit", () => {
  const staff = [
    { name: "Sans crédit", credits: [] },
    { name: "Director d’épisode", credits: [{ scope: "episodes", role: "Director" }] },
    { name: "Rôle libre", credits: [{ scope: "anime", role: "Consultant" }] },
    { name: "Sans rôle", credits: [{ scope: "anime", role: null }] },
    { name: "Storyboard", credits: [{ scope: "episodes", role: "Director" }, { scope: "anime", role: "Storyboard" }] },
    { name: "Director", credits: [{ scope: "anime", role: " director " }] },
  ];
  const names = staff
    .map(({ name, credits }) => ({ name, preview: credits.sort(compareCreditPriority)[0] }))
    .sort((a, b) => compareCreditPriority(a.preview, b.preview))
    .map(({ name }) => name);
  assert.deepEqual(names, ["Director", "Storyboard", "Rôle libre", "Sans rôle", "Director d’épisode", "Sans crédit"]);
});

test("normalise plusieurs épisodes dans un seul crédit", () => {
  assert.deepEqual(parseEpisodes("3, 1 2; 3\n0"), [0, 1, 2, 3]);
  assert.deepEqual(parseEpisodes("01, 1"), [1]);
  assert.deepEqual(parseEpisodes("9007199254740991"), [Number.MAX_SAFE_INTEGER]);
});

test("refuse les épisodes ambigus ou hors entier sûr", () => {
  for (const text of ["", " , ; ", "-1", "1.5", "1-3", "1e2", "+1", "Infinity", "9007199254740992", "abc", "1, deux"]) {
    assert.throws(() => parseEpisodes(text), Error, text);
  }
});
