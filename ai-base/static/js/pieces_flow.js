// Pieces page, right: the workflow as a plan to read. Every step is one sentence; a click opens it: change its words, see what really happens.
import { h } from "./api.js";
import * as L from "./pieces_logic.js";
import { S, changed, draw, newFlow, refocus, typed } from "./pieces.js";
import { insides } from "./pieces_list.js";
import { tab } from "./pieces_icons.js";
import { askBox, undo } from "./pieces_ask.js";
import { runBar } from "./pieces_run.js";
import { textField, withChips } from "./pieces_text.js";

export function drawFlow(note) {
  const f = S.flow, all = (S.seen?.problems || []).filter((p) => !p.path);
  return [h("div", { class: "page-head" }, h("h1", {}, f.saved ? S.titleOf(f.saved) : "Make a workflow"), f.rows.length ? h("button", { type: "button", class: "btn small", "data-k": "new", onclick: newFlow }, "Start a new one") : ""),
    f.rows.length ? "" : h("p", { class: "muted" }, "A workflow is a list of steps that the app does one after the other. Make it once, then start it from the chat whenever you like."),
    askBox(), S.undo ? h("div", { class: "row" }, note, h("button", { type: "button", class: "btn small", "data-k": "undo", onclick: undo }, "Undo")) : note,
    f.rows.length ? [L.usesSubject(f.rows) ? h("p", { class: "muted small pz-subjectline" }, h("span", { class: "pz-sub" }, "the subject"), " stands for what you type when you start it. Example: \"quiet hard drives\".") : "", h("div", { class: "pz-flow", role: "list", "aria-label": "The steps" }, listOf([])),
      h("p", { class: "muted small pz-last" }, "At the end the app tells you the result in the chat. No step is needed for that."), all.map(problem), runBar((S.seen?.problems || []).length)]
      : h("p", { class: "muted small" }, "Or put it together yourself: press ", h("b", {}, "Add"), " on the steps you want, on the left.")];
}
const problem = (p) => h("div", { class: "pz-bad small", role: "note" }, p.text);
const viewOf = (path) => S.seen?.steps?.[path.join(".")] || { title: "…", known: true, lines: [], uses: "" };
const listOf = (list) => { const rows = L.listAt(S.flow.rows, list); return rows.flatMap((r, i) => [gap(list, i), oneStep(r, [...list, i])]).concat(gap(list, rows.length)); };

/** The place where the next added step goes. */
function gap(list, at) {
  const here = S.spot.at === at && S.spot.list.join(".") === list.join("."), empty = !L.listAt(S.flow.rows, list).length, last = at === L.listAt(S.flow.rows, list).length;
  return h("button", { type: "button", class: "pz-gap" + (here ? " here" : "") + (empty ? " empty" : ""), "data-k": "gap" + [...list, at].join("."), "aria-pressed": String(here), title: "The next step you add goes here", onclick: () => { S.spot = { list, at }; S.fresh = ""; draw(); } },
    h("span", {}, here ? (empty ? "Press Add on the left: what should it do again and again?" : last && !list.length ? "The next step goes here: press Add on the left" : "The next step goes here") : empty ? "Nothing in here yet" : "+ step here"));
}

function oneStep(row, path) {
  const key = path.join("."), kind = L.boxKind(row), v = viewOf(path), seen = S.openStep === key, bad = (S.seen?.problems || []).filter((p) => p.path === key);
  const toggle = () => { S.openStep = seen ? "" : key; draw(); if (!seen) refocus(`row${key}:what`); };
  const icon = kind === "loop" ? "loop" : kind === "each" ? "each" : S.byName[row.use]?.icon || "make";
  const head = h("button", { type: "button", class: "pz-line", "data-k": `row${key}`, "aria-expanded": String(seen), title: seen ? "Close it" : "Change it, or see what happens in it", onclick: toggle },
    h("span", { class: "pz-num" }, L.numberOf(path) + (path.length > 1 ? "" : ".")), tab(icon),
    h("span", { class: "pz-sentence" }, h("b", {}, v.title + (kind || row.what?.trim() ? ": " : "")), kind ? "" : L.parts(row.what).map((p) => (p.blank ? h("span", { class: "pz-sub" }, L.blankName(p.blank)) : p)),
      v.uses ? h("span", { class: "pz-uses" }, v.uses) : ""), h("span", { class: "pz-arrow", "aria-hidden": "true" }, seen ? "▴" : "▾"));
  return h("div", { class: "pz-row" + (kind ? " box" : "") + (seen ? " open" : "") + (bad.length ? " bad" : ""), role: "listitem", "data-row": key }, head, bad.map(problem),
    seen ? h("div", { class: "pz-body" }, kind ? boxWords(row, path) : words(row, path), kind ? "" : [h("b", { class: "small" }, "What happens"), insides(v.lines), h("p", { class: "small" }, h("b", {}, "The next steps get: "), v.gives + ".")], buttons(path)) : "",
    kind ? h("div", { class: "pz-in", role: "list" }, listOf([...path, kind]), v.lines.length ? h("div", { class: "pz-then" }, h("span", { class: "muted small" }, "Then:"), insides(v.lines, `${L.numberOf(path)}.`, row[kind].length)) : "", v.again ? h("p", { class: "small pz-again" }, "↻ " + v.again) : "") : "");
}

function words(row, path) {
  const key = path.join("."), set = (what) => { S.flow.rows = L.change(S.flow.rows, path, { what }); }, card = S.byName[row.use];
  if (card && !card.start && !row.what) return "";
  const field = textField(`row${key}:what`, row.what, { label: "What exactly", placeholder: card?.example ? "For example: " + card.example : "Say what exactly", onInput: (v) => { set(v); typed(); } });
  return h("div", { class: "pz-what" }, h("b", { class: "small" }, row.use === "ask_me" ? "What should it ask?" : "What exactly?"), h("div", { class: "row" }, withChips(field, row.use === "ask_me" ? [] : ["what"], (v) => { set(v); changed().then(() => refocus(`row${key}:what`)); })),
    card?.example && row.use !== "ask_me" ? h("span", { class: "muted small" }, "For example: " + card.example) : "");
}
function boxWords(row, path) {
  const key = path.join("."), loop = !!row.loop, set = (part) => { S.flow.rows = L.change(S.flow.rows, path, part); };
  const most = h("input", { type: "number", min: "1", max: loop ? "10" : "30", value: row.max, "data-k": `row${key}:max`, "aria-label": "At most", onchange: (e) => { set({ max: Math.max(1, Math.min(loop ? 10 : 30, Math.round(Number(e.target.value)) || 1)) }); changed(); } });
  const ask = row.until === "yes" ? textField(`row${key}:ask`, row.ask || "Is this right? Yes, or what has to change.", { label: "What it asks you", placeholder: "Is this right?", onInput: (ask) => { set({ ask }); typed(); } }) : "";
  return h("div", { class: "pz-what" }, h("label", { class: "row" }, loop ? "Try at most " : "At most ", most, loop ? " times" : " parts"), ask ? [h("b", { class: "small" }, "What should it ask you each time?"), h("div", { class: "row" }, ask)] : "");
}
function buttons(path) {
  const go = (by) => () => { const got = L.step(S.flow.rows, path, by); if (!got) return; S.flow.rows = got.rows; S.openStep = got.path.join("."); S.fresh = ""; S.spot = { list: [], at: got.rows.length }; changed("Moved").then(() => refocus(`row${S.openStep}`)); };
  const one = (id, text, run, off = false) => h("button", { type: "button", class: "btn small", "data-k": `row${path.join(".")}:${id}`, disabled: off, onclick: run }, text), row = L.listAt(S.flow.rows, path);
  return h("div", { class: "row pz-moves" }, one("up", "↑ Earlier", go(-1), !L.step(S.flow.rows, path, -1)), one("down", "↓ Later", go(1), !L.step(S.flow.rows, path, 1)),
    one("del", "Take it out", () => { if (L.boxKind(row) && row[L.boxKind(row)].length && !confirm("Take it out, with the steps in it?")) return; S.flow.rows = L.remove(S.flow.rows, path); S.openStep = ""; S.fresh = ""; S.spot = { list: path.slice(0, -1), at: path.at(-1) }; changed("Taken out"); }));
}
