// Pieces page: the shared state, talking to the app, saving. pieces_list.js draws the left side, pieces_ask.js the box on top, pieces_flow.js the
// workflow, pieces_run.js Run / Save under it, pieces_edit.js the technical editor of one tool; pieces_logic.js holds the thinking.
import { api, h, $ } from "./api.js";
import * as chat from "./chat.js";
import * as L from "./pieces_logic.js";
import { drawList } from "./pieces_list.js";
import { drawFlow } from "./pieces_flow.js";
import { drawEditor } from "./pieces_edit.js";
import { resume } from "./pieces_ask.js";

const KEY = "pieces-draft-v2";
const blankFlow = () => ({ name: "", about: "", words: "", wish: "", rows: [], saved: "", dirty: false });

/** facts: what the app sent (big: the short list, mine: own and imported ones); byName: those by name; cards: the full cards of own pieces (editor).
 *  flow = the workflow being made; edit = a tool in the technical editor, or null; spot = where the next added step goes ({list: the box it is in, at}). */
export const S = { cards: {}, byName: {}, facts: null, tools: [], flow: blankFlow(), edit: null, spot: { list: [], at: 0 }, seen: null, said: "", bad: false, tryOut: null, versions: null, showAll: false, undo: null, howTo: "",
  asking: false, fresh: "", openCard: "", openStep: "", packs: new Set(), titleOf: (name) => S.byName[name]?.title || L.labelOf(name) };
/** The place after the last step. */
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
  S.byName = Object.fromEntries([...d.big.flatMap((g) => g.cards), ...d.mine].map((c) => [c.name, c]));
}
function restore() {                                  // a draft survives a restart of the app
  try {
    localStorage.removeItem("pieces-draft-v1");       // the page before 12-22 kept other rows
    const d = JSON.parse(localStorage.getItem(KEY) || "null");
    if (d && Array.isArray(d.rows)) { S.flow = { ...blankFlow(), ...d }; S.spot = end(); }
  } catch { /* no draft */ }
}
function keepDraft() {
  try { if (S.flow.dirty) localStorage.setItem(KEY, JSON.stringify(S.flow)); else localStorage.removeItem(KEY); } catch { /* no room */ }
}
/** What is open now: a tool in the editor, or else the workflow (it stays as it is meanwhile). */
export const now = () => S.edit || S.flow;
/** The tool in the editor as it would be saved now. */
export const current = () => L.prune(S.edit.card);
const ask = () => (S.edit ? api("/api/pieces/check", { card: current() }) : api("/api/pieces/plan", { plan: S.flow.rows, name: S.flow.saved }));

/** Asks the app what fits; draws. Typing waits a moment and draws only when the answer is another one. */
export async function check() {
  const mine = ++checking;
  late = true;
  clearTimeout(timer);
  try {
    const got = await ask();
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
    try { const got = await ask(); if (mine !== checking) return; S.seen = got; } catch (e) { S.said = e.message; S.bad = true; }
    if (late || JSON.stringify(S.seen) !== before || S.bad) draw(true);
  }, 350);
}
export function changed(say = "") { now().dirty = true; S.tryOut = null; S.said = ""; S.howTo = ""; S.asking = false; S.bad = false; keepDraft(); if (say) $("pzLive").textContent = say; return check(); }
export function tell(text, bad = false) { S.said = text; S.bad = bad; draw(); }

/** A card from the left goes in at the marked place. */
export function add(name) {
  const card = S.byName[name], { list, at } = S.spot, row = L.newRow(card);
  if (L.boxKind(row) && list.length > 3) return tell("That is deep enough. Put it below instead.", true);
  S.undo = null;
  S.flow.rows = L.insert(S.flow.rows, list, at, row);
  // the next step after a new box goes into it, the one after that below it: else it lands in the box unnoticed
  const path = [...list, at], out = !L.boxKind(row) && list.length && S.fresh === list.join(".") ? list.slice(0, -1) : null;
  S.spot = L.boxKind(row) ? { list: [...path, L.boxKind(row)], at: 0 } : out ? { list: out.slice(0, -1), at: out.at(-1) + 1 } : { list, at: at + 1 };
  S.fresh = L.boxKind(row) ? S.spot.list.join(".") : "";
  S.openStep = "";
  S.openCard = "";
  changed(`${card.title} added as step ${L.numberOf(path)}`).then(() => document.querySelector(`[data-row="${path.join(".")}"]`)?.scrollIntoView({ block: "nearest" }));
}

const sure = (...open) => !open.some((x) => x?.dirty) || confirm("What is open now is not saved. Go on without it?");
function fresh() { S.tryOut = null; S.versions = null; S.showAll = false; S.said = ""; S.howTo = ""; S.asking = false; S.undo = null; S.bad = false; S.openStep = ""; S.fresh = ""; }
export async function newFlow() {
  if (!sure(S.flow, S.edit)) return;
  fresh(); S.edit = null; S.flow = blankFlow(); S.spot = end(); keepDraft();
  await check();
  document.querySelector('[data-k="wish"]')?.focus();
}
export async function open(name) {
  if (!sure(S.edit, S.flow)) return;
  let d;
  try { d = await api("/api/pieces/card?name=" + encodeURIComponent(name)); } catch (e) { return tell(e.message, true); }
  fresh(); S.edit = null; S.versions = d;
  S.flow = { ...blankFlow(), name, about: d.card.about, words: (d.card.words || []).join(", "), rows: d.plan, saved: name };
  S.spot = end();
  keepDraft();
  await check();
}
/** The technical editor, for a tool of one's own. */
export async function openTool(name) {
  if (!sure(S.edit)) return;
  const card = structuredClone(S.cards[name]);
  fresh();
  S.edit = { card: strip(card), saved: name, replace: card.replaces, dirty: false };
  await versions(name);
  await check();
}
const strip = (card) => Object.fromEntries(Object.entries(card).filter(([k]) => ["name", "about", "in", "out", "do", "fail", "careful", "words", "out_ext"].includes(k)));
export async function versions(name) { try { S.versions = await api("/api/pieces/card?name=" + encodeURIComponent(name)); } catch { S.versions = null; } }

export async function newTool() {
  if (!sure(S.edit)) return;
  fresh();
  S.edit = { saved: "", dirty: false, card: { name: "", about: "", in: {}, fail: "ask", out: "output", do: { tool: [{ tool: "run_command", args: {}, ok: {} }] } } };
  await check();
  document.querySelector('[data-k="name"]')?.focus();
}
/** Back to the workflow, which is as it was left. */
export async function closeEditor() {
  if (!sure(S.edit)) return;
  fresh(); S.edit = null;
  if (S.flow.saved) await versions(S.flow.saved);
  check();
}

export async function save() {
  const it = now(), name = S.edit ? S.edit.card.name : it.name;
  S.showAll = true;
  if (!name) { tell("Give it a name first, for example: Weekly report.", true); document.querySelector('[data-k="name"]')?.focus(); return false; }
  try {
    const d = await api("/api/pieces/save", { ...(S.edit ? { card: current() } : { plan: it.rows, name, about: it.about, words: L.wordList(it.words), old: it.saved }), new: name !== it.saved, replace: !!it.replace });
    it.dirty = false; it.saved = d.card.name; S.showAll = false;
    keepDraft();
    await load(); await versions(d.card.name);
    if (!S.edit) it.about = d.card.about;
    S.said = S.edit ? d.said : ""; S.bad = false; S.undo = null;
    if (!S.edit) S.howTo = "Saved.";
    await check();
    return true;
  } catch (err) { tell(err.message, true); return false; }
}
export async function roll(name, version) {
  if (!sure(now())) return;
  try { const d = await api("/api/pieces/back", { name, version }); now().dirty = false; await load(); await (S.edit ? openTool(name) : open(name)); tell(d.said); } catch (e) { tell(e.message, true); }
}
export async function drop(name) {
  if (!confirm(`Delete "${S.titleOf(name)}"?`)) return;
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
  for (let n = 2; S.byName[name]; n++) name = `my_workflow_${n}`;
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
