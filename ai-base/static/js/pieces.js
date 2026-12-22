// Pieces page: the shared state, talking to the app, saving. pieces_list.js draws the left side, pieces_ask.js the box on top, pieces_flow.js the
// workflow, pieces_run.js Run / Save under it, pieces_edit.js one piece; pieces_logic.js holds the thinking, pieces_big.js the big pieces.
import { api, h, $ } from "./api.js";
import * as chat from "./chat.js";
import * as L from "./pieces_logic.js";
import { drawList } from "./pieces_list.js";
import { drawFlow } from "./pieces_flow.js";
import { drawEditor } from "./pieces_edit.js";
import { TEMPLATES } from "./pieces_templates.js";
import { firstWords } from "./pieces_big.js";
import { resume } from "./pieces_ask.js";

const KEY = "pieces-draft-v1";
const blankFlow = () => ({ mode: "flow", name: "", about: "", words: "", wish: "", given: {}, rows: [], saved: "", dirty: false });

/** cards by name; facts from the app; flow = the workflow being built; edit = a single piece being changed, or null; spot = the gap the next piece goes into
 *  ({list: the box it is in, [] = none; at: 0 = before the first}). */
export const S = { cards: {}, facts: null, tools: [], flow: blankFlow(), edit: null, spot: { list: [], at: 0 }, seen: null, said: "", bad: false, tryOut: null, versions: null, showAll: false, allPieces: false, undo: null, howTo: "", asking: false, fresh: "" };
/** The gap after the last piece. */
export const end = () => ({ list: [], at: S.flow.rows.length });
let checking = 0, timer = null, loaded = false, late = false;     // late: something changed that is not drawn yet

export function init() {}
export async function onShow() {
  if (!loaded) restore();
  try { await load(); loaded = true; S.said = S.bad ? "" : S.said; S.bad = false; } catch (e) { tell(e.message, true); return; }
  await resume();
  await check();
}

export async function load() {
  const d = await api("/api/pieces");
  S.facts = d; S.tools = d.tools;
  S.cards = Object.fromEntries(d.pieces.map((c) => [c.name, c]));
}
function restore() {                                  // a draft survives a restart of the app
  try {
    const d = JSON.parse(localStorage.getItem(KEY) || "null");
    if (d && Array.isArray(d.rows)) { S.flow = { ...blankFlow(), ...d }; S.spot = end(); }
  } catch { /* no draft */ }
}
function keepDraft() {
  try { if (S.flow.dirty) localStorage.setItem(KEY, JSON.stringify(S.flow)); else localStorage.removeItem(KEY); } catch { /* no room */ }
}
/** What is open now: a single piece, or else the workflow (it stays as it is while a piece is open). */
export const now = () => S.edit || S.flow;

/** The card as it would be saved now. */
export function current() {
  if (S.edit) return L.prune(S.edit.card);
  const card = L.flowCard(S.flow, S.cards);
  return { ...card, about: card.about || L.aboutOf(S.flow.rows) };       // nobody has to write it
}
export const editing = () => (S.edit ? "" : S.flow.saved);

/** Asks the app what fits; draws. Typing waits a moment and draws only when the answer is another one. */
export async function check() {
  const mine = ++checking;
  late = true;
  clearTimeout(timer);
  try {
    const got = await api("/api/pieces/check", { card: current() });
    if (mine !== checking) return;
    S.seen = got;
  } catch (e) { S.said = e.message; S.bad = true; }
  draw();
}
export function typed() {
  now().dirty = true;
  S.tryOut = null;
  keepDraft();
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const mine = ++checking, before = JSON.stringify(S.seen);
    try { const got = await api("/api/pieces/check", { card: current() }); if (mine !== checking) return; S.seen = got; } catch (e) { S.said = e.message; S.bad = true; }
    if (late || JSON.stringify(S.seen) !== before || S.bad) draw(true);
  }, 350);
}
export function changed(say = "") { now().dirty = true; S.tryOut = null; S.said = ""; S.howTo = ""; S.asking = false; S.bad = false; keepDraft(); if (say) $("pzLive").textContent = say; return check(); }
export function tell(text, bad = false) { S.said = text; S.bad = bad; draw(); }

/** New rows; what lost its source is said once. */
export function setRows({ rows, lost }, say = "") {
  S.flow.rows = rows;
  const list = L.listAt(rows, S.spot.list);
  S.spot = Array.isArray(list) ? { list: S.spot.list, at: Math.min(S.spot.at, list.length) } : end();
  const at = [...new Set((lost || []).map((x) => L.numberOf(rows, x.path)))];
  return changed(say).then(() => { if (at.length) tell(`Step ${at.join(", ")} now uses the result of another step above it.`); });
}
/** name: a piece, or a box ("box:passed", "box:yes", "box:each"). */
export function add(name, { list, at } = S.spot) {
  if (S.edit) return tell("Close this piece first, then add it to the workflow.", true);
  const box = L.BOXES[name], card = S.cards[name], rows = S.flow.rows, fit = box ? L.fitBox(name, rows, list, at, S.cards, S.facts) : L.fitAt(card, rows, list, at, S.cards, S.facts, S.flow.given, editing());
  if (fit.never) return tell(fit.why, true);
  S.undo = null;
  const inEach = list.includes("each"), part = inEach ? "{item}" : "{what}";
  if (name === "box:each" && !fit.ok) {               // it goes through a list: the piece that makes one comes along
    S.flow.rows = L.insert(rows, list, at, L.newRow("list_parts", part), S.facts.outside).rows;
    return add(name, { list, at: at + 1 });
  }
  const row = box ? box.make() : L.rowFor(card, rows, list, at, S.cards, S.facts, S.flow.given);
  if (!box) row.what = firstWords(card, inEach);
  const got = L.insert(rows, list, at, row, S.facts.outside);
  // the next click after a new box goes into it, the one after that below it: else "Tell me" lands in the box unnoticed
  const out = !box && list.length && S.fresh === list.join(".") ? list.slice(0, -1) : null;
  S.spot = box ? { list: [...got.at, L.boxKind(L.listAt(got.rows, got.at))], at: 0 } : out ? { list: out.slice(0, -1), at: out.at(-1) + 1 } : { list, at: at + 1 };
  S.fresh = box ? S.spot.list.join(".") : "";
  setRows(got, `${box ? box.label : card.label} added at place ${L.numberOf(got.rows, got.at)}`).then(() => document.querySelector(`[data-row="${got.at.join(".")}"]`)?.scrollIntoView({ block: "nearest" }));
}
export function useTemplate(i) {
  const t = TEMPLATES[i];
  S.flow = { ...blankFlow(), name: S.cards[t.name] ? "" : t.name, about: t.about, rows: t.rows.map(L.toRow) };
  S.spot = end();
  S.undo = null;
  changed("The example is on the page. Change what you like.");
}

const sure = (...open) => !open.some((x) => x?.dirty) || confirm("What is open now is not saved. Go on without it?");
function fresh() { S.tryOut = null; S.versions = null; S.showAll = false; S.said = ""; S.howTo = ""; S.asking = false; S.undo = null; S.bad = false; }
export async function newFlow() {
  if (!sure(S.flow, S.edit)) return;
  fresh(); S.edit = null; S.flow = blankFlow(); S.spot = end(); keepDraft();
  await check();
  document.querySelector('[data-k="wish"]')?.focus();
}
export async function open(name) {
  const card = structuredClone(S.cards[name]), flow = "chain" in card.do;
  if (!sure(S.edit, flow ? S.flow : null)) return;
  fresh();
  if (flow) {
    S.edit = null;
    S.flow = { ...blankFlow(), name, about: card.about, words: (card.words || []).join(", "), given: card.in, saved: name,
      rows: card.do.chain.map(L.toRow) };
    S.spot = end();
    keepDraft();
  } else S.edit = { card: strip(card), saved: name, replace: card.replaces, dirty: false };
  await versions(name);
  await check();
}
const strip = (card) => Object.fromEntries(Object.entries(card).filter(([k]) => ["name", "about", "in", "out", "do", "fail", "careful", "words", "out_ext"].includes(k)));
export async function versions(name) { try { S.versions = await api("/api/pieces/card?name=" + encodeURIComponent(name)); } catch { S.versions = null; } }

export async function newPiece(kind) {
  if (!sure(S.edit)) return;
  fresh();
  const base = { name: "", about: "", in: {}, fail: "ask" };
  S.edit = { saved: "", dirty: false, card: kind === "tool" ? { ...base, out: "output", do: { tool: [{ tool: "run_command", args: {}, ok: {} }] } }
    : { ...base, in: { what: { type: "text", about: "what exactly, in words" } }, fail: "next", out: "text", do: { step: "understand", title: "Work out: {what}" } } };
  await check();
  document.querySelector('[data-k="name"]')?.focus();
}
export async function copy(name) {
  if (!sure(S.edit)) return;
  try { const d = await api("/api/pieces/copy", { name }); fresh(); S.edit = { card: d.card, saved: "", of: d.from, dirty: true }; check(); } catch (e) { tell(e.message, true); }
}
/** Back to the workflow, which is as it was left. */
export async function closeEditor() {
  if (!sure(S.edit)) return;
  fresh(); S.edit = null;
  if (S.flow.saved) await versions(S.flow.saved);
  check();
}

export async function save() {
  const it = now(), card = current();
  S.showAll = true;
  if (!card.name) { tell("Give it a name first, for example: Weekly report.", true); document.querySelector('[data-k="name"]')?.focus(); return false; }
  try {
    const d = await api("/api/pieces/save", { card, new: card.name !== it.saved, replace: !!it.replace });
    it.dirty = false; it.saved = d.card.name; S.showAll = false;
    keepDraft();
    await load(); await versions(d.card.name);
    S.said = S.edit ? d.said : ""; S.bad = false; S.undo = null;
    if (!S.edit) S.howTo = "Saved.";
    await check();
    return true;
  } catch (err) { tell(err.message, true); return false; }
}
export async function roll(name, version) {
  if (!sure(now())) return;
  try { const d = await api("/api/pieces/back", { name, version }); now().dirty = false; await load(); await open(name); tell(d.said); } catch (e) { tell(e.message, true); }
}
export async function drop(name) {
  if (!confirm(`Take "${L.labelOf(name)}" out of your pieces?`)) return;
  try {
    const d = await api("/api/pieces/remove", { name });
    await load();
    if (S.edit?.saved === name) { fresh(); S.edit = null; }
    if (S.flow.saved === name) { fresh(); S.flow = blankFlow(); S.spot = end(); keepDraft(); }
    S.said = d.said; S.bad = false;
    check();
  } catch (e) { tell(e.message, true); }
}
/** Running needs a saved workflow: one without a name gets one. */
export function nameIt() {
  if (now().name || S.edit) return;
  let name = "my_workflow";
  for (let n = 2; S.cards[name]; n++) name = `my_workflow_${n}`;
  S.flow.name = name; S.flow.shown = undefined; S.flow.dirty = true;
}
/** For real: saved first when it changed, then a new chat with the message that starts it. */
export async function runIt(message) {
  if ((now().dirty || !now().saved) && !(await save())) return;
  try { const d = await api("/api/pieces/run", { name: now().saved, message }); chat.start(d.message); } catch (e) { tell(e.message, true); }
}

// ---------- drawing: what had the focus keeps it (data-k), and the scroll place stays ----------
/** typing true: what stands in the field now is newer than the state's tidied copy (a line break at the end). */
export function draw(typing = false) {
  late = false;
  const at = document.activeElement, key = at?.dataset?.k, sel = key && "selectionStart" in at ? safe(() => [at.selectionStart, at.selectionEnd]) : null;
  const main = $("pzMain"), raw = at?.value, top = main.scrollTop;
  if (!S.facts) { main.replaceChildren(h("p", { class: S.bad ? "warn" : "muted" }, S.said || "Loading…")); return; }
  drawList($("pzList"));
  const note = h("p", { class: (S.bad ? "warn" : "note") + " pz-said" + (S.said ? "" : " hidden"), role: S.bad ? "alert" : "status" }, S.said);
  main.replaceChildren(...[S.edit ? drawEditor(note) : drawFlow(note)].flat(Infinity).filter(Boolean));
  main.scrollTop = top;
  if (!key) return;
  const el = document.querySelector(`[data-k="${CSS.escape(key)}"]`);
  if (!el) return;
  if ((typing || el.dataset.late) && raw != null && el.value !== raw && el.tagName !== "SELECT") {
    el.value = raw;
    if (el.dataset.late) el.addEventListener("blur", () => el.dispatchEvent(new Event("change")), { once: true });     // set by code: the browser would not say "changed"
  }
  el.focus({ preventScroll: true });
  if (sel?.[0] != null) safe(() => el.setSelectionRange(...sel));
}
const safe = (f) => { try { return f(); } catch { return null; } };
/** Puts the focus on the first of these that is there and can be used. */
export const refocus = (...keys) => keys.map((k) => document.querySelector(`[data-k="${CSS.escape(k)}"]:not(:disabled)`)).find(Boolean)?.focus();
