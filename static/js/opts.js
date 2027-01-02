// The settings that come from the server (core/options.py): loading, saving, and how one looks. Used by every page of the settings, so a new setting there shows up by itself on the page its group belongs to (nav.js, GROUPS).
import { api, h } from "./api.js";
import { tip } from "./on_screen.js";
import { titleOf, textsOf } from "./tool_texts.js";

export const st = { data: null, old: null, said: "", bad: false };
let drawn = () => {};
export const onDraw = (fn) => { drawn = fn; };
export const redraw = () => drawn();
export const tell = (text, wrong = false) => { st.said = text; st.bad = wrong; redraw(); };
export async function load() {
  try { [st.data, st.old] = await Promise.all([api("/api/tools"), api("/api/agent/options")]); st.said = ""; st.bad = false; } catch (e) { st.said = e.message; st.bad = true; }
}
/** One save after the other: the answers then come back in the order of the clicks, and the page never shows an older one. */
let line = Promise.resolve();
const inTurn = (work) => (line = line.then(work, work));
export const save = (set) => inTurn(async () => {
  try { st.data = await api("/api/tools", { set }); st.said = ""; st.bad = false; } catch (e) { st.said = e.message; st.bad = true; }
  redraw();
});
export const saveOld = (body) => inTurn(async () => {
  try { st.old = await api("/api/agent/options", body); st.data = await api("/api/tools"); st.said = ""; st.bad = false; } catch (e) { st.said = e.message; st.bad = true; }
  redraw();
});

/** A small i beside a name: the explanation shows when he rests on it, a click holds it open. */
export function info(text) {
  const pop = h("span", { class: "info-pop", role: "tooltip" }, text), wrap = h("span", { class: "info-wrap" }), said = typeof text === "string" ? text : "What is this?";
  let show = null;
  const button = h("button", { type: "button", class: "info", "aria-label": said, onclick: (e) => { e.preventDefault(); e.stopPropagation(); const on = wrap.classList.contains("held"); letGo(); wrap.classList.toggle("held", !on); if (!on) show.on(); } }, "i");
  wrap.append(button, pop);
  show = tip(wrap, button, pop);
  return wrap;
}
const letGo = () => document.querySelectorAll(".info-wrap.held").forEach((x) => { x.classList.remove("held"); const p = x.querySelector(".info-pop:popover-open"); if (p && !x.matches(":hover")) p.hidePopover(); });
document.addEventListener("click", (e) => { if (!e.target.closest(".info-pop")) letGo(); });
const SHORT = 64;                                      // a line this short may stand under the name; everything longer goes behind the i

// ---------- one look for everything that is switched (his word 12-27 07:18): on is right and green, off is left and grey; with more steps the least stands left and the one that counts is green ----------
const RANK = { off: 0, never: 0, no: 0, false: 0, none: 0, reject: 1, named: 1, ask: 2, later: 1, words: 3, think: 3, auto: 4, make: 5, on: 5, allow: 5, yes: 5, true: 5, all: 5 };
export function toggle(on, pick, label = "") {
  return h("input", { type: "checkbox", class: "switch", role: "switch", checked: Boolean(on), "aria-label": label, title: on ? "On" : "Off", onchange: (e) => { e.target.title = e.target.checked ? "On" : "Off"; pick(e.target.checked); } });
}
export function pills(options, value, pick, label = "") {
  const said = options.map((o) => o[1]).join("/");
  if (options.length === 2 && /^(On\/Off|Off\/On|Yes\/No|No\/Yes)$/.test(said)) { const on = options.find((o) => /On|Yes/.test(o[1]))[0], off = options.find((o) => o[0] !== on)[0]; return toggle(value === on, (v) => pick(v ? on : off), label); }
  const ranked = options.every(([id]) => String(id) in RANK), list = ranked ? [...options].sort((a, b) => RANK[a[0]] - RANK[b[0]]) : options;
  return h("div", { class: "steps", role: "group" }, list.map(([id, text]) => h("button", { type: "button", class: "step" + (id === value ? " selected" : ""), "aria-pressed": String(id === value), onclick: (e) => {
    for (const b of e.currentTarget.parentElement.children) { b.className = "step" + (b === e.currentTarget ? " selected" : ""); b.setAttribute("aria-pressed", String(b === e.currentTarget)); }     // lights up at once; the answer draws the real state
    pick(id);
  } }, text)));
}

/** A name and, behind its i, what it does (his word 01-01 23:43: every setting has one). Only at a row without anything to set does a short line stay in sight: it says how things stand. An element as help always stays in sight. */
const sets = (control) => [control].flat().some((c) => c?.matches?.("input, select, textarea, .steps") || c?.querySelector?.("input, select, textarea, .steps"));
export const row = (title, help, control) => { const hide = typeof help === "string" && help && (help.length > SHORT || sets(control)); return h("div", { class: "perm-row" },
  h("div", { class: "perm-text" }, h("b", {}, title), hide ? info(help) : "", help && !hide ? h("div", { class: "muted small" }, help) : ""), control); };

/** Every permission is a switch (his word 01-01 13:25): on = it does it, off = it has to ask him (core/asking.py). What was an answer of several before counts as off, but yes and "think twice". */
export const isOn = (v) => ["yes", "think", "allow", "read", "limit", "login", "use"].includes(v);
export const answer = (cell, label = "") => toggle(isOn(cell.value), (on) => save({ [cell.id]: on === isOn(cell.default) ? null : on ? "yes" : cell.choices?.some((c) => c[0] === "ask") ? "ask" : "no" }), label);
export const reset = (...ids) => h("button", { type: "button", class: "link undo-dot", title: "Back to the default", "aria-label": "Back to the default", onclick: () => save(Object.fromEntries(ids.map((id) => [id, null]))) }, "\u21ba");
/** A choice that only says whether it may: yes beside never or ask. */
export const mayBe = (choices) => { const ids = choices.map((c) => c[0]); return ids.includes("yes") && (ids.includes("never") || ids.includes("ask")); };

/** The name of a group; help: the explanation behind its i. */
export const head = (title, extra = "", help = "") => h("div", { class: "page-head tools-head" }, h("h1", {}, title, help ? info(help) : ""), extra);

export function control(s) {
  if (s.type === "switch") return pills([[true, "On"], [false, "Off"]], s.value, (v) => save({ [s.id]: v }));
  if (s.type === "choice" && mayBe(s.choices)) return answer(s, s.label);
  if (s.type === "choice") return pills(s.choices, s.value, (v) => save({ [s.id]: v }));
  const box = s.type === "lines" ? h("textarea", { rows: Math.min(Math.max(String(s.value).split("\n").length, 2), 10), "aria-label": s.label })
    : h("input", { type: s.type === "number" ? "number" : s.secret ? "password" : "text", autocomplete: "off", min: s.min, max: s.max, step: "any", "aria-label": s.label });
  box.value = s.value;
  box.onchange = () => save({ [s.id]: box.value });
  const pick = (what) => h("button", { type: "button", class: "btn small", onclick: async () => {
    try { const { path } = await api(`/api/pick-${what}`, {}); if (path) save({ [s.id]: [box.value.trim(), path].filter(Boolean).join("\n") }); } catch (e) { if (!/cancelled/.test(e.message)) tell(e.message, true); }
  } }, `＋ ${what === "file" ? "File" : "Folder"}…`);
  return h("span", { class: "answer-wrap" + (s.type === "lines" ? " wide" : "") }, box, ...(s.pick || []).map(pick), s.unit ? h("span", { class: "muted small" }, s.unit) : "");
}
export const settingRow = (s, title = s.label) => row(typeof title === "number" ? s.label : title, s.help, h("span", { class: "answer-wrap" }, s.value !== s.default && s.type !== "switch" && !(s.type === "choice" && mayBe(s.choices)) ? reset(s.id) : "", control(s)));      // a number: it was called by map

// ---------- sub settings (core/options_needs.py; his word 01-01 09:18): in a drop-down below the one they belong to, and not there at all while they have no effect ----------
const shown = new Set();                               // settings whose drop-down he opened
const idle = (s, all) => Boolean(s?.needs) && !s.needs.some(([id, answers]) => !all.has(id) || answers.includes(all.get(id).value) && !idle(all.get(id), all));
/** A card's settings, one row each. Is the one a setting belongs to on another page, it stands here as its own row. */
export function rows(items) {
  const all = new Map(st.data.groups.flatMap((g) => g.items).map((x) => [x.id, x])), here = new Set(items.map((s) => s.id)), fold = all.get("app.fold")?.value !== false;
  const under = (s) => (fold && here.has(s.below) ? s.below : ""), counts = (s) => !fold || !here.has(s.below) || !idle(s, all);
  const line = (s, depth) => {
    const subs = items.filter((x) => under(x) === s.id && counts(x)), on = shown.has(s.id);
    const title = subs.length ? h("button", { type: "button", class: "link tool-name", "aria-expanded": String(on), title: subs.map((x) => x.label).join(", "), onclick: () => { if (!shown.delete(s.id)) shown.add(s.id); redraw(); } }, `${on ? "\u25be" : "\u25b8"} ${s.label}`) : s.label;
    const el = settingRow(s, title);
    if (depth) { el.classList.add("sub-row"); el.style.paddingLeft = `${depth * 26}px`; }
    return [el, ...(subs.length && on ? subs.flatMap((x) => line(x, depth + 1)) : [])];
  };
  return items.filter((s) => !under(s)).flatMap((s) => line(s, 0));
}
/** Whole groups of settings by their names, but not the ones in leave. */
export function groups(ids, leave = [], titles = true, helps = {}) {
  return st.data.groups.filter((g) => ids.includes(g.id)).map((g) => ({ ...g, items: g.items.filter((s) => !leave.includes(s.id)) })).filter((g) => g.items.length)
    .map((g) => [titles ? head(g.title, h("button", { type: "button", class: "link", onclick: () => save(Object.fromEntries(g.items.map((s) => [s.id, null]))) }, "Defaults"), helps[g.id] || "") : "", h("div", { class: "perm-card" }, rows(g.items))]).flat();
}

/** Every row that has all his words, in its name or in its explanation. */
export function found(find) {
  const words = find.toLowerCase().split(/\s+/).filter(Boolean), has = (...texts) => words.every((w) => texts.join(" ").toLowerCase().includes(w)), out = [];
  const add = (title, rows) => rows.length && out.push(head(title, ""), h("div", { class: "perm-card" }, rows));
  add("Permissions: one by one", st.data.acts.filter((a) => has(a.label, a.help, "permissions")).map((a) => row(a.label, a.help, answer(a, a.label))));
  add("Permissions: files, by where they are", st.data.places.filter((p) => has(p.label, p.help, "permissions")).map((p) => row(p.label, p.help, h("span", { class: "answer-wrap" }, p.cells.map((c, i) => [["Read ", "Change ", "Delete "][i], answer(c, p.label)]).flat()))));
  for (const g of st.data.groups.filter((x) => !["phone", "phone_may"].includes(x.id))) add(      // those stand with each connection: Security, Trusted connections
    g.title, g.items.filter((s) => has(s.label, s.was || "", s.help, g.title)).map((s) => row(s.label, s.help, h("span", { class: "answer-wrap" }, s.value !== s.default && s.type !== "switch" && !(s.type === "choice" && mayBe(s.choices)) ? reset(s.id) : "", control(s)))));
  add("Tools", st.data.tools.filter((x) => has(x.name, titleOf(x.name), x.about, ...textsOf(x))).map((x) => row(titleOf(x.name), textsOf(x)[0], pills(x.kind === "built in" ? [["on", "On"], ["ask", "Ask"], ["off", "Off"]] : [["named", "When I name it"], ["on", "On"], ["ask", "Ask"], ["off", "Off"]], x.state, (v) => save({ ["tool." + x.name]: v })))));
  return out.length ? out : h("p", { class: "muted" }, "Nothing here has these words. Colors and fonts are under Appearance, updates under General, what belongs to one model under Models.");
}

