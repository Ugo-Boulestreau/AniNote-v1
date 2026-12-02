import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { renderToReactElement } from "@tiptap/static-renderer/pm/react";
import { normalizeHttpUrl, noteExtensions, withNoteComments } from "../src/lib/note-content.ts";

test("une annotation et un lien coexistent et les commentaires sans passage sont écartés", () => {
  const id = "7a07ce6d-29bc-4596-8707-57ff200a1079";
  const comments = [{ id, text: "Explication" }, { id: "unused", text: "Passage supprimé" }];
  const content = withNoteComments({ type: "doc", content: [{ type: "paragraph", content: [
    { type: "text", text: "Passage", marks: [
      { type: "link", attrs: { href: "https://example.com" } },
      { type: "comment", attrs: { comment_id: id } },
    ] },
  ] }] }, comments);
  assert.deepEqual(content.comments, [comments[0]]);
  const html = renderToStaticMarkup(renderToReactElement({ content, extensions: noteExtensions }));
  assert.match(html, /<span class="note-comment-anchor"><a [^>]*>Passage<\/a><\/span>/);
});

test("normalise uniquement les liens HTTP(S)", () => {
  assert.equal(normalizeHttpUrl("https://example.com/article"), "https://example.com/article");
  assert.equal(normalizeHttpUrl("  http://example.com  "), "http://example.com/");
  assert.equal(normalizeHttpUrl("javascript:alert(1)"), null);
  assert.equal(normalizeHttpUrl("example.com/article"), null);
  assert.equal(normalizeHttpUrl(""), null);
});

test("la lecture statique rend le gras et les retours sans instance d’éditeur", () => {
  const content = { type: "doc", content: [{ type: "paragraph", content: [
    { type: "text", text: "  Avant " },
    { type: "text", text: "important", marks: [{ type: "bold" }] },
    { type: "hardBreak" }, { type: "text", text: "après" },
  ] }, { type: "paragraph" }] };
  const html = renderToStaticMarkup(renderToReactElement({ content, extensions: noteExtensions }));
  assert.match(html, /<strong>important<\/strong>/);
  assert.match(html, /<br\/>après/);
  assert.match(html, /  Avant /);
  assert.equal(html.endsWith("<p></p>"), true);
});

test("du HTML saisi dans une note reste du texte échappé", () => {
  const content = { type: "doc", content: [{ type: "paragraph", content: [
    { type: "text", text: '<img src=x onerror="alert(1)">' },
  ] }] };
  const html = renderToStaticMarkup(renderToReactElement({ content, extensions: noteExtensions }));
  assert.equal(html.includes("<img"), false);
  assert.match(html, /&lt;img/);
});

test("titres, couleur et liens partagent le rendu de lecture", () => {
  const content = { type: "doc", content: [
    { type: "heading", attrs: { level: 3 }, content: [{ type: "text", text: "Mise en scène" }] },
    { type: "paragraph", content: [{ type: "text", text: "Référence", marks: [
      { type: "bold" }, { type: "textStyle", attrs: { color: "#fbbf24" } },
      { type: "link", attrs: { href: "https://example.com/article" } },
    ] }] },
  ] };
  const html = renderToStaticMarkup(renderToReactElement({ content, extensions: noteExtensions }));
  assert.match(html, /<h3>Mise en scène<\/h3>/);
  assert.match(html, /color:#fbbf24/);
  assert.match(html, /href="https:\/\/example.com\/article"/);
  assert.match(html, /target="_blank"/);
  assert.match(html, /rel="noopener noreferrer"/);
  assert.match(html, /<strong>Référence<\/strong>/);
});

test("un lien sur quelques mots et un titre restent distincts du reste de la note", () => {
  const content = { type: "doc", content: [
    { type: "paragraph", content: [
      { type: "text", text: "Lire " },
      { type: "text", text: "cet entretien", marks: [{ type: "link", attrs: { href: "https://example.com/" } }] },
      { type: "text", text: " pour comprendre la scène." },
    ] },
    { type: "heading", attrs: { level: 4 }, content: [{ type: "text", text: "Mise en scène" }] },
    { type: "paragraph", content: [{ type: "text", text: "Le corps de la note reste du texte normal." }] },
  ] };
  const html = renderToStaticMarkup(renderToReactElement({ content, extensions: noteExtensions }));
  assert.match(html, /<p>Lire <a [^>]+>cet entretien<\/a> pour comprendre la scène\.<\/p>/);
  assert.match(html, /<h4>Mise en scène<\/h4><p>Le corps de la note reste du texte normal\.<\/p>/);
});

test("les trois niveaux de titre restent disponibles dans le même document", () => {
  const content = { type: "doc", content: [
    { type: "heading", attrs: { level: 2 }, content: [{ type: "text", text: "Grand titre" }] },
    { type: "heading", attrs: { level: 3 }, content: [{ type: "text", text: "Titre moyen" }] },
    { type: "heading", attrs: { level: 4 }, content: [{ type: "text", text: "Petit titre" }] },
  ] };
  const html = renderToStaticMarkup(renderToReactElement({ content, extensions: noteExtensions }));
  assert.match(html, /<h2>Grand titre<\/h2>/);
  assert.match(html, /<h3>Titre moyen<\/h3>/);
  assert.match(html, /<h4>Petit titre<\/h4>/);
});
