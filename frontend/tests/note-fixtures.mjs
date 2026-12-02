export function plainNote(text) {
  return { type: "doc", content: text.split("\n").map((line) => ({
    type: "paragraph", content: line ? [{ type: "text", text: line }] : [],
  })) };
}
