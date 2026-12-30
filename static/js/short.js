// Models, Model management, "What each model is good at": the short tests (core/short), a line for each model with how sure it is, and who is better (web/api_short.py).
import { api, h } from "./api.js";
import { head } from "./opts.js";

const open = new Set();                               // lists of questions put aside that are open: drawn anew every few seconds while a test runs
let d = null, where = null, timer = null, said = "";
const pct = (x) => Math.round(100 * x);
const span = (s) => (s < 90 ? "about a minute" : s < 5400 ? `about ${Math.round(s / 60)} minutes` : `about ${Math.round(s / 360) / 10} hours`);
const button = (label, onclick, disabled = false, more = "") => h("button", { type: "button", class: "btn small " + more, onclick, disabled }, label);

async function send(body) {
  try { d = await api("/api/short", body); said = ""; } catch (e) { said = e.message; }
  draw();
}

function line(m) {
  const wide = Math.max(1, Math.round((pct(m.high) - pct(m.low)) / 2));
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, m.label),
    h("div", { class: "muted small" }, m.whole ? "" : `${m.done} of ${m.of} questions done, too few to compare. `, `${m.runs} answers, ${Math.max(1, Math.round(m.seconds))} seconds each.`, m.made_up ? ` Made up a cause ${m.made_up} time${m.made_up > 1 ? "s" : ""}, that costs half a point each.` : "")),
  h("span", { class: "answer-wrap" }, h("div", { class: "meter short-meter", title: `With other questions of this kind it would mostly lie between ${pct(m.low)}% and ${pct(m.high)}%.` }, h("i", { style: `width:${pct(m.right)}%` }), h("u", { style: `left:${pct(m.low)}%;width:${pct(m.high) - pct(m.low)}%` })),
    h("b", { class: "short-num" }, `${pct(m.right)}%`), h("span", { class: "muted small short-give" }, `\u00b1 ${wide}`)));
}

function aside(k) {
  if (!k.aside.length) return "";
  return h("details", { class: "pad-y small", open: open.has(k.id), ontoggle: (e) => (e.target.open ? open.add(k.id) : open.delete(k.id)) }, h("summary", {}, `${k.aside.length} question${k.aside.length > 1 ? "s" : ""} put aside`),
    h("div", { class: "muted" }, "They tell nothing about which model is better, so they don't count. A new model still gets each of them once. If one answers differently, the question comes back by itself."),
    k.aside.map((c) => h("div", { class: "row pad-y" }, h("span", { class: "grow" }, h("b", {}, c.name), `: ${c.why}.`), button("Use it anyway", () => send({ back: c.id })))));
}

function kind(k, run) {
  return [head(k.name, run, k.about), h("div", { class: "perm-card" }, h("div", { class: "pad-y" }, k.say), k.models.map(line), k.aside ? aside(k) : "")];
}

function draw() {
  if (!where || !d) return where && where.replaceChildren(h("p", { class: said ? "warn" : "muted small" }, said || "Loading\u2026"));
  const left = Object.values(d.left).reduce((a, b) => a + b, 0), can = d.model && !d.running && !d.busy;
  const todo = (id) => (can && d.left[id] ? h("button", { type: "button", class: "link", onclick: () => send({ run: [id] }) }, `Run these now (${span(d.left[id])})`) : "");
  const top = d.running ? h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, `Running with ${d.model || "the loaded model"}`), h("div", { class: "muted small" }, d.stopping ? "Stopping\u2026" : d.now)), button("Stop", () => send({ stop: true }), d.stopping))
    : h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, d.model || "No model is loaded"), h("div", { class: "muted small" }, !d.model ? "Load a model first; the tests never change the model by themselves." : d.busy ? "Another test is running." : left ? `Not done yet: ${span(left)}. You can stop at any time, what is answered is kept. While you chat it waits.` : "It has done all of them.")), button("Run the short tests now", () => send({ run: [] }), !can || !left, "primary"));
  where.replaceChildren(head("The short tests", "", `Short questions with one right answer, checked by the app, the same ones for every model, ${d.seeds} times each with other names and numbers. \u00b1 says how far a result can be off by chance. One model is called better only when chance is ruled out as far as possible (wrong at most one time in twenty); when it is close, both get ${d.most - d.seeds} more rounds, then it stops.`),
    h("div", { class: "perm-card" }, top, said ? h("p", { class: "warn" }, said) : d.error ? h("p", { class: "warn" }, d.error) : ""),
    ...kind(d.together, ""), ...d.kinds.flatMap((k) => kind(k, todo(k.id))));
  clearTimeout(timer);
  if (d.running) timer = setTimeout(load, 3000);
}

async function load() {
  if (!where || !where.isConnected || !where.offsetParent) return;      // the page was left: stop asking
  try { d = await api("/api/short"); } catch (e) { said = e.message; }
  draw();
}

export function shortTab(box) { where = box; draw(); load(); }
