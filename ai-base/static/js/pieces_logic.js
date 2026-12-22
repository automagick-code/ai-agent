// Pieces page: the thinking without the drawing (no DOM here, tests/test_pieces_js.py runs it with node).
// A row is {use, what, fill: {slot: text}, from: {slot: number of an earlier row, counted from 1}}, as in core/pieces/chain.py.

export const labelOf = (name) => { const t = String(name || "").replace(/_job$/, "").replaceAll("_", " ").trim(); return t.slice(0, 1).toUpperCase() + t.slice(1); };
export const slug = (text) => String(text || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, 41);
export const needsOf = (card) => Object.entries(card?.in || {}).filter(([slot]) => slot !== "what");
export const newRow = (use, what = "") => ({ use, what, fill: {}, from: {} });

/** The rows as they are saved: nothing empty, nothing of the page's own. */
export const clean = (rows) => rows.map((r) => {
  const out = { use: r.use }, fill = Object.fromEntries(Object.entries(r.fill || {}).filter(([, v]) => String(v).trim()));
  if (String(r.what || "").trim()) out.what = r.what.trim();
  if (Object.keys(fill).length) out.fill = fill;
  if (Object.keys(r.from || {}).length) out.from = { ...r.from };
  return out;
});

// ---------- order: the numbers in "from" follow their piece ----------
/** list: old rows (by reference) and new ones, in the new order. lost: inputs whose source is gone or no longer above; the app picks again. */
export function arrange(rows, list) {
  const lost = [], place = new Map(list.map((r, i) => [r, i + 1]));
  const out = list.map((row, i) => {
    if (!rows.includes(row)) return row;
    const from = {};
    for (const [slot, n] of Object.entries(row.from || {})) {
      const now = place.get(rows[n - 1]);
      if (now && now < i + 1) from[slot] = now; else lost.push({ at: i + 1, slot });
    }
    return { ...row, from };
  });
  return { rows: out, lost };
}
export const insert = (rows, at, row) => arrange(rows, [...rows.slice(0, at), row, ...rows.slice(at)]);
export const remove = (rows, at) => arrange(rows, rows.filter((_, i) => i !== at));
/** to: the gap it goes into, counted in the old order (0 = before the first). */
export function move(rows, at, to) {
  if (to === at || to === at + 1) return { rows, lost: [] };
  const list = [...rows], [row] = list.splice(at, 1);
  list.splice(to > at ? to - 1 : to, 0, row);
  return arrange(rows, list);
}

// ---------- what fits ----------
const canBlank = (card, spec) => "tool" in card.do && ["text", "file", "folder", "facts"].includes(spec.type);     // the model fills it in (chain.py)
const holds = (name, cards, target, seen = new Set()) => name === target || (!seen.has(name) && !!seen.add(name)
  && (cards[name]?.do.chain || []).some((r) => holds(r.use, cards, target, seen)));

/** Would this piece fit in the gap at (0 = before the first)? {ok, why, never}. never: it cannot go in at all. given: what the workflow itself gets. */
export function fitAt(card, rows, at, cards, facts, given = {}, editing = "") {
  if (editing && holds(card.name, cards, editing)) return { ok: false, never: true, why: "A workflow cannot contain itself." };
  if (rows.length >= facts.max) return { ok: false, never: true, why: `At most ${facts.max} pieces. Put some of them into a workflow of their own.` };
  const above = rows.slice(0, at).map((r) => cards[r.use]?.out).filter(Boolean);
  for (const [, spec] of needsOf(card)) {
    if (spec.optional || canBlank(card, spec) || above.some((g) => facts.fits[g][spec.type]) || Object.entries(given).some(([slot, s]) => slot !== "what" && facts.fits[s.type][spec.type])) continue;
    return { ok: false, never: false, why: `Needs ${facts.types[spec.type].short}. ${at ? "Nothing above this spot gives that." : "Nothing comes before it."}` };
  }
  return { ok: true, never: false, why: "" };
}

/** A new row for this piece; what only the workflow's own start can give is taken from there. */
export function rowFor(card, rows, at, cards, facts, given = {}) {
  const row = newRow(card.name), above = rows.slice(0, at).map((r) => cards[r.use]?.out).filter(Boolean);
  for (const [slot, spec] of needsOf(card)) {
    if (above.some((g) => facts.fits[g][spec.type])) continue;
    const start = Object.entries(given).find(([name, s]) => name !== "what" && facts.fits[s.type][spec.type]);
    if (start) row.fill[slot] = `{${start[0]}}`;
  }
  return row;
}

/** The earlier pieces whose result can go into this input, nearest first. */
export function sources(rows, at, spec, cards, facts) {
  return rows.slice(0, at).map((r, i) => ({ n: i + 1, label: labelOf(r.use), fit: facts.fits[cards[r.use]?.out]?.[spec.type] || 0 })).filter((s) => s.fit).reverse();
}

/** Where an input comes from now: {how: from | start | words | blank | none | wrong, n, text, auto}. wired: this row as chain.check gave it. */
export function sourceOf(row, wired, slot, spec) {
  const own = String(row.fill?.[slot] ?? ""), start = own.trim().match(/^\{(\w+)\}$/);
  if (start) return { how: "start", text: start[1], auto: false };
  if (slot in (row.fill || {})) return { how: "words", text: own, auto: false };
  if (row.from?.[slot]) return { how: wired?.from?.[slot] === row.from[slot] ? "from" : "wrong", n: row.from[slot], auto: false };
  if (wired?.from?.[slot]) return { how: "from", n: wired.from[slot], auto: true };
  if (wired?.blanks?.includes(slot)) return { how: "blank", auto: true };
  return { how: spec.optional ? "none" : "wrong", auto: true };
}

/** Pieces that can take this one's place: they give the same, and need nothing this one did not need. */
export function swaps(name, cards, editing = "") {
  const old = cards[name], types = needsOf(old).map(([, s]) => s.type);
  if (!old) return [];
  return Object.values(cards).filter((c) => c.name !== name && c.out === old.out && !(editing && holds(c.name, cards, editing))
    && needsOf(c).every(([, s]) => s.optional || types.includes(s.type)) && needsOf(old).every(([, s]) => s.optional || needsOf(c).some(([, t]) => t.type === s.type)))
    .sort((a, b) => rank(a) - rank(b));
}
const rank = (c) => (c.by !== "app" ? 0 : "job" in c.do ? 2 : 1);           // your own first, whole jobs last
/** The new piece keeps the words; inputs go over by name, else by type. */
export function swap(rows, at, name, cards) {
  const old = rows[at], row = newRow(name, old.what), was = cards[old.use];
  for (const [slot, spec] of needsOf(cards[name])) {
    const mate = was?.in[slot]?.type === spec.type ? slot : needsOf(was).find(([, s]) => s.type === spec.type)?.[0];
    if (mate && mate in (old.fill || {})) row.fill[slot] = old.fill[mate];
    if (mate && old.from?.[mate]) row.from[slot] = old.from[mate];
  }
  return rows.map((r, i) => (i === at ? row : r));
}

// ---------- the workflow as a card ----------
/** given: what it gets besides the request. "what" (the chat request) is an input when a piece uses {what}. */
export function flowCard(flow, cards) {
  const rows = clean(flow.rows), uses = rows.some((r) => [r.what || "", ...Object.values(r.fill || {})].some((t) => t.includes("{what}")));
  const given = Object.fromEntries(Object.entries(flow.given || {}).filter(([slot]) => slot !== "what"));
  const card = { name: flow.name, about: String(flow.about || "").trim(), in: { ...(uses ? { what: { type: "text", about: "what exactly, in words" } } : {}), ...given },
    out: cards[rows.at(-1)?.use]?.out || "text", do: { chain: rows } };
  const words = (Array.isArray(flow.words) ? flow.words : String(flow.words || "").split(",")).map((w) => w.trim()).filter(Boolean);
  if (words.length) card.words = words;
  return card;
}
export const shortWords = (text) => String(text || "").split(",").map((w) => w.trim()).filter((w) => w && w.replace(/[\s_-]+/g, " ").length < 4);

/** Problems by row (0-based) and those of the whole row (key "all"). */
export function byRow(problems, count) {
  const out = { all: [] };
  for (const p of problems || []) { const key = p.at >= 1 && p.at <= count ? p.at - 1 : "all"; (out[key] ||= []).push(p); }
  return out;
}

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
  return { name: own ? String(way.args.name || "") : way.tool || "", own, args, ok: { ...way.ok }, fixes: (way.fixes || []).map((f) => ({ when: f.when || "", pairs: pairs(f.set), say: f.say || "" })) };
}
export function closeWay(m) {
  const put = (args) => (m.own ? { op: "use", name: m.name, inputs: args } : args), full = (v) => v !== "" && !(Array.isArray(v) && !v.length);
  const args = Object.fromEntries(Object.entries(m.args).filter(([, v]) => full(v)));
  const out = { tool: m.own ? "tool" : m.name, args: put(args), ok: Object.fromEntries(Object.entries(m.ok || {}).filter(([, v]) => v)) };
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
