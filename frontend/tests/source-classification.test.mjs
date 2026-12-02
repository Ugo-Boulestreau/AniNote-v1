import assert from "node:assert/strict";
import { test } from "node:test";
import { classifySource } from "../src/lib/source-classification.ts";

test("classe les domaines et chemins sans appel réseau", (t) => {
  const fetch = t.mock.method(globalThis, "fetch", () => { throw new Error("Aucun réseau autorisé"); });
  const examples = [
    ["https://x.com/example/status/123?lang=fr", "x", "social_post"],
    ["https://www.twitter.com/example/status/123", "x", "social_post"],
    ["https://mobile.twitter.com/i/web/status/123", "x", "social_post"],
    ["https://m.twitter.com/example/status/123", "x", "social_post"],
    ["https://x.com/example", "x", "unclassified"],
    ["https://blog.sakugabooru.com/2026/11/article-fictif/", "sakugablog", "article"],
    ["https://blog.sakugabooru.com/2026/11/12/article-fictif/", "sakugablog", "article"],
    ["https://blog.sakugabooru.com/?s=interview", "sakugablog", "unclassified"],
    ["https://www.youtube.com/watch?v=example", "youtube", "video"],
    ["https://youtu.be/example", "youtube", "video"],
    ["https://www.youtu.be/example", "youtube", "video"],
    ["https://youtube.com/shorts/example", "youtube", "video"],
    ["https://youtube.com/live/example", "youtube", "video"],
    ["https://youtube.com/embed/example", "youtube", "video"],
    ["https://www.youtube.com/@example", "youtube", "unclassified"],
    ["https://youtube.com/watch?v=", "youtube", "unclassified"],
    ["https://t.co/short", "other", "unclassified"],
    ["https://x.com.example.org/example/status/123", "other", "unclassified"],
    ["https://x.com@example.org/example/status/123", "other", "unclassified"],
    ["https://example.com/article", "other", "unclassified"],
  ];
  for (const [url, platform, category] of examples) {
    const result = classifySource(url);
    assert.deepEqual([result?.platform, result?.category], [platform, category], url);
  }
  assert.equal(fetch.mock.callCount(), 0);
});

test("génère les titres uniquement depuis l’adresse", () => {
  const examples = [
    ["https://x.com/example/status/123", "Publication de @example — 123"],
    ["https://twitter.com/i/web/status/123", "Publication X — 123"],
    ["https://blog.sakugabooru.com/2026/11/frieren-production-notes/", "Frieren production notes — blog.sakugabooru.com"],
    ["https://youtu.be/abc123", "Titre Vidéo"],
    ["https://youtube.com/watch?v=abc123", "Titre Vidéo"],
    ["https://example.com/caf%C3%A9-animation", "Café animation — example.com"],
    ["https://example.com/", "Lien — example.com"],
    ["https://example.com/123", "Lien — example.com"],
  ];
  for (const [url, title] of examples) assert.equal(classifySource(url)?.title, title, url);
  assert.ok(classifySource("https://example.com/%E0%A4%A")?.title);
});

test("propose seulement des dates Sakugablog complètes et valides", () => {
  const examples = [
    ["2026/11/12/article/", "2026-11-12"],
    ["2026/11/12/article?ref=test", "2026-11-12"],
    ["2024/02/29/article/", "2024-02-29"],
    ["2000/02/29/article/", "2000-02-29"],
    ["0099/11/12/article/", "0099-11-12"],
    ["2026/11/article/", null],
    ["2026/02/29/article/", null],
    ["1900/02/29/article/", null],
    ["2026/02/30/article/", null],
    ["2026/13/01/article/", null],
    ["2026/11/00/article/", null],
    ["0000/11/12/article/", null],
  ];
  for (const [path, expected] of examples) {
    const result = classifySource(`https://blog.sakugabooru.com/${path}`);
    assert.equal(result?.category, "article", path);
    assert.equal(result.published_on, expected, path);
  }
  for (const url of ["https://blog.sakugabooru.com/", "https://x.com/example/status/123", "https://example.com/2026/11/12/article/"]) {
    assert.equal(classifySource(url)?.published_on, null, url);
  }
});

test("ignore les adresses invalides et les protocoles hors HTTP(S)", () => {
  for (const url of ["", "pas un lien", "/article", "file:///secret", "javascript:alert(1)", "ftp://example.com/article"]) {
    assert.equal(classifySource(url), null, url);
  }
  assert.equal(classifySource("  HTTPS://WWW.X.COM/example/status/123  ")?.platform, "x");
});
