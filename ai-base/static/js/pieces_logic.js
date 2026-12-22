// Pieces page: the thinking without the drawing (no DOM here, tests/test_pieces_js.py runs it with node).
// A row is {use, what, fill: {slot: text}, from: {slot: number of an earlier row, counted from 1}} or a box of rows, as in core/pieces/chain.py.

/** Names for people; the same list as NAMES in core/pieces/describe.py (a test compares them). */
export const NAMES = { research_and_decide: "Research it", choose: "Decide", ask_user: "Ask me", build_and_test: "Build and test it", fix_job: "Fix it",
  write_file: "Write a document", tell_user: "Tell me", search_web: "Search the web", check_facts: "Check the facts", find_in_files: "Find in my files",
  explain: "Find out why", plan_work: "Make a plan", draft: "Write a text", run_script: "Run a program", run_tests: "Run the tests",
  check_file: "Check the file", list_parts: "Split it into parts", bug_hunt: "Hunt the bug", build_in_parts: "Build something big", feature_job: "Add something new",
  change_job: "Change something", operate_job: "Install or set up", analyze_job: "Work out numbers", answer_job: "Answer from my files", investigate_job: "Find the cause",
  create_job: "Make one file", research_job: "Research in depth", advise_job: "Compare and recommend", communicate_job: "Write a message", transform_job: "Turn it into another form",
  app_job: "Remember or set something" };
export const labelOf = (name) => { if (Object.hasOwn(NAMES, name)) return NAMES[name]; const t = String(name || "").replace(/_job$/, "").replace(/_+/g, " ").trim(); return t.slice(0, 1).toUpperCase() + t.slice(1); };
export const slug = (text) => String(text || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, 41);
export const needsOf = (card) => Object.entries(card?.in || {}).filter(([slot]) => slot !== "what");
export const newRow = (use, what = "") => ({ use, what, fill: {}, from: {} });

// ---------- boxes: a row that holds rows: {loop, until, max, detour} or {each, max} (chain.py) ----------
const KEYS = ["loop", "each", "detour"];
export const boxKind = (row) => (row?.loop ? "loop" : row?.each ? "each" : "");
export const held = (row) => row?.loop || row?.each || [];
/** The boxes as things to drop in, by name. */
export const BOXES = { "box:passed": { label: "Repeat until it works", about: "Does the steps inside again until the tests at the end pass.", make: () => ({ loop: [newRow("run_tests")], until: "passed", max: 3 }) },
  "box:yes": { label: "Repeat until I say yes", about: "Does the steps inside, asks you, and does them again until you say yes.", make: () => ({ loop: [newRow("ask_user", "Is this right? Yes, or what has to change.")], until: "yes", max: 3 }) },
  "box:each": { label: "Do for each", about: "Does the steps inside once for every part of a list.", make: () => ({ each: [], max: 10 }) } };
/** A row from a saved card, with everything the page needs in it; a box keeps its rows. */
export const toRow = (r) => (boxKind(r) ? { ...(r.loop ? { loop: r.loop.map(toRow), until: r.until || "passed", ...(r.detour ? { detour: r.detour.map(toRow) } : {}) } : { each: r.each.map(toRow) }), max: r.max ?? (r.loop ? 3 : 10) }
  : { use: r.use, what: r.what || "", fill: r.fill || {}, from: r.from || {} });

/** A path is [2, "loop", 0]: the first piece in the box at place 3. A list is a path without its last number: [] or [2, "loop"]. */
export const parse = (key) => (key === "" ? [] : key.split(".").map((x) => (/^\d+$/.test(x) ? Number(x) : x)));
export const listAt = (rows, list) => list.reduce((r, k) => r?.[k], rows);
export const setAt = (rows, path, part) => { const [k, ...rest] = path, out = Array.isArray(rows) ? [...rows] : { ...rows }; out[k] = rest.length ? setAt(rows[k], rest, part) : part; return out; };
/** The number on the piece: 2.1 is the first one in box 2; the pieces one level down count on. */
export function numberOf(rows, path) {
  const out = [];
  let row = null;
  path.forEach((k, i) => { if (typeof k === "number") { out.push(k + 1 + (path[i - 1] === "detour" ? held(row).length : 0)); row = listAt(rows, path.slice(0, i + 1)); } });
  return out.join(".");
}
/** Every row with its path; item: it stands in a "do for each" box. */
export const every = (rows, path = [], item = false) => rows.flatMap((r, i) => [{ row: r, path: [...path, i], item }, ...KEYS.flatMap((k) => (r[k] ? every(r[k], [...path, i, k], item || k === "each") : []))]);
/** The paths of the rows before a box, for the pieces in it: from -1 is the first of these (chain.check: outer). */
export function outside(list) {
  const out = [];
  for (let n = 0; n + 1 < list.length; n += 2) for (let i = 0; i < list[n]; i++) out.push([...list.slice(0, n), i]);
  return out;
}
/** The path of the row that a "from" number means, seen from the row at path; null = none. */
export function pathOf(rows, path, n) {
  const list = path.slice(0, -1);
  return n > 0 ? (n <= path.at(-1) ? [...list, n - 1] : null) : n < 0 ? outside(list)[-n - 1] || null : null;
}
/** What a row gives: its piece's card, for a box the card of its last piece. */
export const outCard = (row, cards) => (boxKind(row) ? outCard(held(row).at(-1), cards) : cards[row?.use]);

/** The rows as they are saved: nothing empty, nothing of the page's own. */
export const clean = (rows) => rows.map((r) => {
  if (boxKind(r)) return { ...(r.loop ? { loop: clean(r.loop), until: r.until } : { each: clean(r.each) }), max: r.max, ...(r.detour?.length ? { detour: clean(r.detour) } : {}) };
  const out = { use: r.use }, fill = Object.fromEntries(Object.entries(r.fill || {}).filter(([, v]) => String(v).trim()));
  if (String(r.what || "").trim()) out.what = r.what.trim();
  if (Object.keys(fill).length) out.fill = fill;
  if (Object.keys(r.from || {}).length) out.from = { ...r.from };
  return out;
});

// ---------- order: the numbers in "from" follow their piece, in and out of boxes ----------
/** Works on a copy where "from" holds the rows themselves. work(copy) changes it and gives back the row to look at (or null).
 *  far: a piece in a box may name a row outside it. lost: inputs whose source is gone or no longer above; the app picks again. */
function change(rows, far, work) {
  const twin = new Map(), lost = [];
  const copy = (list) => list.map((r) => { const c = { ...r }; twin.set(r, c); for (const k of KEYS) if (r[k]) c[k] = copy(r[k]); return c; });
  const top = copy(rows);
  for (const { row, path } of every(rows)) if (row.from) twin.get(row).from = Object.fromEntries(Object.entries(row.from).map(([slot, n]) => { const p = pathOf(rows, path, n); return [slot, n === 0 ? 0 : p ? twin.get(listAt(rows, p)) : null]; }));
  const look = work(top);
  let at = null;
  const all = every(top), where = new Map(all.map((e) => [e.row, e.path]));
  for (const { row, path } of all) {
    if (row === look) at = path;
    if (!row.from) continue;
    const from = {}, far_ = outside(path.slice(0, -1)).map((p) => p.join("."));
    for (const [slot, src] of Object.entries(row.from)) {
      if (typeof src === "number") { from[slot] = src; continue; }
      const p = src && where.get(src), near = p && p.length === path.length && p.slice(0, -1).join(".") === path.slice(0, -1).join(".") && p.at(-1) < path.at(-1);
      const out = p && far ? far_.indexOf(p.join(".")) : -1;
      if (near) from[slot] = p.at(-1) + 1; else if (out >= 0) from[slot] = -out - 1; else lost.push({ path, slot });
    }
    row.from = from;
  }
  return { rows: top, lost, at };
}
export const insert = (rows, list, at, row, far = false) => change(rows, far, (top) => { listAt(top, list).splice(at, 0, row); return row; });
export const remove = (rows, path, far = false) => change(rows, far, (top) => { listAt(top, path.slice(0, -1)).splice(path.at(-1), 1); return null; });
/** The box goes, its pieces stay where it was. */
export const unwrap = (rows, path, far = false) => change(rows, far, (top) => { const list = listAt(top, path.slice(0, -1)), box = list[path.at(-1)]; list.splice(path.at(-1), 1, ...held(box), ...(box.detour || [])); return held(box)[0] || null; });
/** Into the gap at (0 = before the first) of that list, both counted before the move. A box cannot go into itself. */
export function move(rows, path, list, at, far = false) {
  const home = path.slice(0, -1).join("."), same = home === list.join(".");
  if ((same && (at === path.at(-1) || at === path.at(-1) + 1)) || [...list, ""].join(".").startsWith([...path, ""].join("."))) return { rows, lost: [], at: path };
  return change(rows, far, (top) => {
    const from = listAt(top, path.slice(0, -1)), to = listAt(top, list), row = from[path.at(-1)], next = to[at];
    from.splice(path.at(-1), 1);
    to.splice(next ? to.indexOf(next) : to.length, 0, row);
    return row;
  });
}
/** Where one step up (-1) or down (1) leads: over a piece, into a box, or out of it. {list, at} or null at the very end. */
export function nextPlace(rows, path, by) {
  const list = path.slice(0, -1), i = path.at(-1), mates = listAt(rows, list), mate = mates[i + by];
  if (mate) {
    if (!boxKind(mate)) return { list, at: by < 0 ? i - 1 : i + 2 };
    const key = by < 0 && mate.detour ? "detour" : boxKind(mate);
    return { list: [...list, i + by, key], at: by < 0 ? mate[key].length : 0 };
  }
  if (!list.length) return null;
  const box = list.slice(0, -1), row = listAt(rows, box), key = list.at(-1);
  if (by < 0 && key === "detour") return { list: [...box, boxKind(row)], at: held(row).length };
  if (by > 0 && key !== "detour" && row.detour) return { list: [...box, "detour"], at: 0 };
  return { list: box.slice(0, -1), at: box.at(-1) + (by > 0 ? 1 : 0) };
}

// ---------- what fits ----------
const ends = (list) => (list || []).map((e) => e.toLowerCase());
/** 0 = does not fit, 2 = the same thing, 1 = can be used as it; the kind of file counts too (types.joins). */
export const joins = (giver, spec, facts) => { const has = ends(giver?.out_ext), wants = ends(spec.ext); return giver && !(has.length && wants.length && !has.some((e) => wants.includes(e))) ? facts.fits[giver.out]?.[spec.type] || 0 : 0; };
const canBlank = (card, spec, facts) => "tool" in card.do && facts.request.includes(spec.type);     // the model fills it in (chain.py)
const holds = (name, cards, target, seen = new Set()) => name === target || (!seen.has(name) && !!seen.add(name)
  && every(cards[name]?.do.chain || []).some(({ row }) => row.use && holds(row.use, cards, target, seen)));
/** The cards above a gap, in this list and before its boxes. */
const above = (rows, list, at, cards) => [...outside(list).map((p) => listAt(rows, p)), ...listAt(rows, list).slice(0, at)].map((r) => outCard(r, cards)).filter(Boolean);

/** Would this piece fit in the gap at (0 = before the first) of that list? {ok, why, never}. never: it cannot go in at all. given: what the workflow itself gets. */
export function fitAt(card, rows, list, at, cards, facts, given = {}, editing = "") {
  if (editing && card.name && holds(card.name, cards, editing)) return { ok: false, never: true, why: "A workflow cannot contain itself." };
  if (listAt(rows, list).length >= facts.max) return { ok: false, never: true, why: `At most ${facts.max} pieces. Put some of them into a workflow of their own.` };
  const givers = above(rows, list, at, cards);
  for (const [, spec] of needsOf(card)) {
    if (spec.optional || canBlank(card, spec, facts) || givers.some((g) => joins(g, spec, facts)) || Object.entries(given).some(([slot, s]) => slot !== "what" && facts.fits[s.type][spec.type])) continue;
    return { ok: false, never: false, why: `Needs ${facts.types[spec.type].short}. ${givers.length ? "Nothing above this spot gives that." : "Nothing comes before it."}` };
  }
  return { ok: true, never: false, why: "" };
}
/** The same for a box: only "do for each" needs something, a list above it. */
export const fitBox = (name, rows, list, at, cards, facts) => fitAt({ name: "", do: {}, in: name === "box:each" ? { list: { type: "list" } } : {} }, rows, list, at, cards, facts);

/** A new row for this piece; what only the workflow's own start can give is taken from there. */
export function rowFor(card, rows, list, at, cards, facts, given = {}) {
  const row = newRow(card.name), givers = above(rows, list, at, cards);
  for (const [slot, spec] of needsOf(card)) {
    if (givers.some((g) => joins(g, spec, facts))) continue;
    const start = Object.entries(given).find(([name, s]) => name !== "what" && facts.fits[s.type][spec.type]);
    if (start) row.fill[slot] = `{${start[0]}}`;
  }
  return row;
}

/** The earlier pieces whose result can go into this input, nearest first; those outside the box have n below 0. */
export function sources(rows, path, spec, cards, facts) {
  const list = path.slice(0, -1), far = facts.outside ? outside(list).map((p, i) => ({ n: -i - 1, p })) : [];
  return [...far, ...listAt(rows, list).slice(0, path.at(-1)).map((_, i) => ({ n: i + 1, p: [...list, i] }))]
    .map(({ n, p }) => { const row = listAt(rows, p); return { n, path: p, number: numberOf(rows, p), label: boxKind(row) ? `the box, ${labelOf(outCard(row, cards)?.name)}` : labelOf(row.use), fit: joins(outCard(row, cards), spec, facts) }; }).filter((s) => s.fit).reverse();
}

/** Where an input comes from now: {how: from | start | words | blank | none | wrong, n, text, auto}. wired: this row as chain.check gave it. */
export function sourceOf(row, wired, slot, spec) {
  const own = String(row.fill?.[slot] ?? ""), start = own.trim().match(/^\{(\w+)\}$/);
  if (start && start[1] !== "item" && start[1] !== "what") return { how: "start", text: start[1], auto: false };
  if (slot in (row.fill || {})) return { how: "words", text: own, auto: false };
  if (row.from?.[slot] === 0) return { how: "none", n: 0, auto: false };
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
export function swap(rows, path, name, cards) {
  const old = listAt(rows, path), row = newRow(name, old.what), was = cards[old.use];
  for (const [slot, spec] of needsOf(cards[name])) {
    const mate = was?.in[slot]?.type === spec.type ? slot : needsOf(was).find(([, s]) => s.type === spec.type)?.[0];
    if (mate && mate in (old.fill || {})) row.fill[slot] = old.fill[mate];
    if (mate && mate in (old.from || {})) row.from[slot] = old.from[mate];
  }
  return setAt(rows, path, row);
}

/** The line about a workflow when nobody wrote one: "Does this: research it, then tell me." */
export function aboutOf(rows) {
  const low = (t) => t.slice(0, 1).toLowerCase() + t.slice(1), names = rows.map((r) => (r.loop ? "repeat until it is right" : r.each ? "do each part" : low(labelOf(r.use))));
  return names.length ? `Does this: ${names.slice(0, 6).join(", then ")}${names.length > 6 ? ", and more" : ""}.` : "";
}
/** Does it need a subject each time (does a piece use {what})? */
export const usesSubject = (rows) => every(rows).some(({ row }) => [row.what || "", ...Object.values(row.fill || {})].some((t) => String(t).includes("{what}")));
/** What to type in the chat to start it. */
export const startWords = (name, subject) => `Run ${String(name).replace(/_/g, " ")}${subject ? ": " + subject : ""}`;
/** Text with {blanks} in parts: ["a ", {blank: "what"}, " b"]; the words shown for a blank. */
export const parts = (text) => String(text || "").split(/(\{\w+\})/).filter(Boolean).map((t) => (/^\{\w+\}$/.test(t) ? { blank: t.slice(1, -1) } : t));
export const blankName = (blank) => ({ what: "the subject", item: "this part" }[blank] || labelOf(blank).toLowerCase());

// ---------- the workflow as a card ----------
/** given: what it gets besides the request. "what" (the chat request) is an input when a piece uses {what}. */
export function flowCard(flow, cards) {
  const rows = clean(flow.rows), last = outCard(rows.at(-1), cards), uses = usesSubject(rows);
  const given = Object.fromEntries(Object.entries(flow.given || {}).filter(([slot]) => slot !== "what"));
  const card = { name: flow.name, about: String(flow.about || "").trim(), in: { ...(uses ? { what: { type: "text", about: "what exactly, in words" } } : {}), ...given }, out: last?.out || "text", do: { chain: rows } };
  if (last?.out_ext?.length) card.out_ext = last.out_ext;
  const words = (Array.isArray(flow.words) ? flow.words : String(flow.words || "").split(",")).map((w) => w.trim()).filter(Boolean);
  if (words.length) card.words = words;
  return card;
}
export const shortWords = (text) => String(text || "").split(",").map((w) => w.trim()).filter((w) => w && w.replace(/[\s_-]+/g, " ").length < 4);

/** Problems by the path of their row ("1.loop.0"), and those of the whole workflow (key "all"). */
export function byRow(problems, rows) {
  const out = { all: [] };
  for (const p of problems || []) { const key = p.path && listAt(rows, parse(p.path)) ? p.path : "all"; (out[key] ||= []).push(p); }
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
