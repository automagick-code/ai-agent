// Pieces page: the thinking without the drawing (no DOM here, tests/test_pieces_page.py runs it with node).
// A plan row is {use, what, keep?} or a box of rows: {loop, until, max, ask?, detour?} or {each, max}, as in core/pieces/plan.py.

export const labelOf = (name) => { const t = String(name || "").replace(/_job$/, "").replace(/_+/g, " ").trim(); return t.slice(0, 1).toUpperCase() + t.slice(1); };
export const slug = (text) => String(text || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, 41);

// ---------- rows by path: [2, "loop", 0] is the first step in the box at place 3; a list is a path without its last number ----------
export const boxKind = (row) => (row?.loop ? "loop" : row?.each ? "each" : "");
export const listAt = (rows, list) => list.reduce((r, k) => r?.[k], rows);
export const numberOf = (path) => path.filter((k) => typeof k === "number").map((k) => k + 1).join(".");
export const insert = (rows, list, at, row) => { const out = structuredClone(rows); listAt(out, list).splice(at, 0, row); return out; };
export const remove = (rows, path) => { const out = structuredClone(rows); listAt(out, path.slice(0, -1)).splice(path.at(-1), 1); return out; };
export const change = (rows, path, part) => { const out = structuredClone(rows); Object.assign(listAt(out, path), part); return out; };
/** One step up (-1) or down (1): over a step, into a box, or out of it. {rows, path} or null at the very end. */
export function step(rows, path, by) {
  const list = path.slice(0, -1), i = path.at(-1), mate = listAt(rows, list)[i + by], out = structuredClone(rows);
  if (!mate && !list.length) return null;
  const row = listAt(out, list).splice(i, 1)[0];
  let to;
  if (mate && boxKind(mate) && !boxKind(row)) { const at = by < 0 ? i - 1 : i, inside = [...list, at, boxKind(mate)]; to = [...inside, by < 0 ? listAt(out, inside).length : 0]; }
  else if (mate) to = [...list, i + by];
  else { const box = list.slice(0, -1); to = [...box.slice(0, -1), box.at(-1) + (by > 0 ? 1 : 0)]; }
  listAt(out, to.slice(0, -1)).splice(to.at(-1), 0, row);
  return { rows: out, path: to };
}
/** A new row for a card on the left. A tool or workflow of the user's own starts with the subject. */
export const newRow = (card) => (card.name === "loop:yes" ? { loop: [], until: "yes", max: 3 } : card.name === "loop:passed" ? { loop: [], until: "passed", max: 3 } : { use: card.name, what: card.start || "" });

// ---------- words ----------
/** Does it need a subject each time (does a step use {what})? */
export const usesSubject = (rows) => JSON.stringify(rows).includes("{what}");
/** What to type in the chat to start it. */
export const startWords = (name, subject) => `Run ${String(name).replace(/_/g, " ")}${subject ? ": " + subject : ""}`;
/** Text with {blanks} in parts: ["a ", {blank: "what"}, " b"]; the words shown for a blank. */
export const parts = (text) => String(text || "").split(/(\{\w+\})/).filter(Boolean).map((t) => (/^\{\w+\}$/.test(t) ? { blank: t.slice(1, -1) } : t));
export const blankName = (blank) => ({ what: "the subject", item: "this part" }[blank] || labelOf(blank).toLowerCase());
export const shortWords = (text) => wordList(text).filter((w) => w.replace(/[\s_-]+/g, " ").length < 4);
export const wordList = (text) => (Array.isArray(text) ? text : String(text || "").split(",")).map((w) => w.trim()).filter(Boolean);

// ---------- the tool editor ----------
const MARKS = /[\\.*+?^$()[\]{}|]/g;
/** Plain words, one per line, any of them counts -> a pattern for the app; and back (null = it is a real pattern, show it as it is). */
export const toPattern = (lines) => String(lines).split("\n").map((l) => l.trim()).filter(Boolean).map((l) => l.replace(MARKS, "\\$&")).join("|");
export function toPlain(pattern) {
  const parts = String(pattern || "").split(/(?<!\\)\|/).map((p) => p.replace(/\\([\\.*+?^$()[\]{}|])/g, "$1"));
  return toPattern(parts.join("\n")) === String(pattern || "") ? parts.join("\n") : null;
}
/** What is typed for a tool's argument <-> its value. Text with a {blank} stays text. */
export function toArg(type, text) {
  const t = String(text).trim();
  if (type === "integer" || type === "number") return /^-?\d+(\.\d+)?$/.test(t) ? Number(t) : t;
  if (type === "boolean") return t === "true" ? true : t === "false" ? false : t;
  if (type === "array") return t.split("\n").map((l) => l.trim()).filter(Boolean);
  if (type === "object") return Object.fromEntries(t.split("\n").filter((l) => l.includes("=")).map((l) => [l.slice(0, l.indexOf("=")).trim(), l.slice(l.indexOf("=") + 1).trim()]));
  return String(text);
}
export function fromArg(value) {
  if (Array.isArray(value)) return value.join("\n");
  if (value && typeof value === "object") return Object.entries(value).map(([k, v]) => `${k}=${v}`).join("\n");
  return value == null ? "" : String(value);
}
/** One way as the editor works on it: {name, own, args, ok, fixes: [{when, pairs: [[arg, value]], say}]}; and back. An own tool runs through the
 *  app's tool called "tool" ({op: use, name, inputs}): here it is a tool like the others. */
export function openWay(way) {
  const own = way.tool === "tool" && way.args?.op === "use", args = { ...(own ? way.args.inputs : way.args) };
  const pairs = (set) => (own ? Object.entries(set?.inputs || {}).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(args[k])) : Object.entries(set || {}));
  return { name: own ? String(way.args.name || "") : way.tool || "", own, args, ok: { ...way.ok }, types: way.types, fixes: (way.fixes || []).map((f) => ({ when: f.when || "", pairs: pairs(f.set), say: f.say || "" })) };
}
export function closeWay(m) {
  const put = (args) => (m.own ? { op: "use", name: m.name, inputs: args } : args), full = (v) => v !== "" && !(Array.isArray(v) && !v.length);
  const args = Object.fromEntries(Object.entries(m.args).filter(([, v]) => full(v)));
  const out = { tool: m.own ? "tool" : m.name, args: put(args), ok: Object.fromEntries(Object.entries(m.ok || {}).filter(([, v]) => v)), ...(m.types ? { types: m.types } : {}) };
  const fixes = m.fixes.map((f) => {
    const set = Object.fromEntries(f.pairs.filter(([k]) => k));
    return { when: f.when, ...(Object.keys(set).length ? { set: m.own ? { inputs: { ...args, ...set } } : set } : {}), ...(f.say ? { say: f.say } : {}) };
  });
  return fixes.length ? { ...out, fixes } : out;
}
/** A card to check or save: a fix that was only added, not filled in, is left out. */
export const prune = (card) => (card.do.tool ? { ...card, do: { tool: card.do.tool.map((w) => { const fixes = (w.fixes || []).filter((f) => f.when || f.set), { fixes: _, ...rest } = w; return fixes.length ? { ...rest, fixes } : rest; }) } } : card);
/** A new name for an input: its {blank} follows everywhere in the card. */
export const renameBlank = (value, was, now) => (typeof value === "string" ? value.replaceAll(`{${was}}`, `{${now}}`) : Array.isArray(value) ? value.map((v) => renameBlank(v, was, now))
  : value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([k, v]) => [k, renameBlank(v, was, now)])) : value);
