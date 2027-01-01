// Page Models, Tests (web/api_tests.py): what runs now and next, every kind of work with its questions, what each model answered, switches, and his own tests. The app grades, never he.
import { api, h, link } from "./api.js";
import { ask } from "./dialog.js";
import { groups, head, settingRow, st, toggle } from "./opts.js";
import { kindForm, testForm } from "./tests_own.js";

let d = null, said = "", on = false, timer = 0;
const box = h("div", { class: "tests-page" }), open = new Set(), got = new Map();      // what he unfolded stays open: the page is drawn anew while a test runs; got: questions that were fetched
export function forgetTests() { on = false; d = null; said = ""; got.clear(); clearTimeout(timer); }
const pct = (x) => Math.round(100 * x);
const span = (s) => (s < 90 ? "1 minute" : s < 5400 ? `${Math.round(s / 60)} minutes` : `${Math.round(s / 360) / 10} hours`);
const button = (label, onclick, disabled = false) => h("button", { type: "button", class: "btn small", onclick, disabled }, label);
const fold = (key, cls, title, inside) => h("details", { class: cls, open: open.has(key), ontoggle: (e) => { if (e.target.open === open.has(key)) return; if (e.target.open) open.add(key); else open.delete(key); draw(); } }, title, open.has(key) ? inside() : "");

export async function send(body) {
  try { d = await api("/api/tests", body); said = ""; } catch (e) { said = e.message; }
  if (body.test || body.drop || body.kind) got.clear();
  draw();
  return said ? "" : "ok";
}
async function load() {
  if (!on || !box.isConnected || !box.offsetParent) return;      // the page was left: stop asking
  try { d = await api("/api/tests"); } catch (e) { said = e.message; }
  draw();
}

function now() {
  const left = d.kinds.reduce((n, k) => n + k.left, 0), run = d.now.text, can = d.model && !run;
  return [head("Now", "", "While you chat, a test waits. Stop it at any time: what is answered is kept."), h("div", { class: "perm-card" },
    h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, run ? d.now.model || "A test is running" : d.model || "No model is loaded"),
      h("div", { class: "muted small" }, run ? (d.now.stopping ? "Stopping\u2026" : `${run}${d.now.total ? ` \u00b7 ${d.now.done} of ${d.now.total} done` : ""}`) : !d.model ? "Load one to start a test by hand." : left ? `About ${span(left)} of tests are missing.` : "It has done all of them.")),
    run ? button("Stop", () => send({ stop: true }), d.now.stopping) : button("Run now", () => send({ run: [] }), !can || !left)),
    said || d.error ? h("p", { class: "warn" }, said || d.error) : "")];
}

function next() {
  const more = d.next.find((r) => r.more)?.more || 0, rows = d.next.filter((r) => !r.more), by = Map.groupBy ? Map.groupBy(rows, (r) => r.model) : rows.reduce((m, r) => m.set(r.model, [...(m.get(r.model) || []), r]), new Map());
  const idle = st.data.groups.flatMap((g) => g.items).find((x) => x.id === "models.idle");
  return [head("Next, by itself", "", "Every model on this PC gets the same questions, one model after the other, while you are away. Your own model is loaded again when you come back."), h("div", { class: "perm-card" },
    d.workshop || !idle ? "" : settingRow(idle),
    d.waits && d.waits !== "off" ? h("div", { class: "muted small pad-y" }, d.waits) : "",
    rows.length ? [...by].map(([model, list]) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, model), h("div", { class: "muted small" }, list.map((r) => r.what + (r.left ? ` (${r.left})` : "")).join(", "))))) : h("div", { class: "muted small pad-y" }, "Nothing is missing."),
    more ? h("div", { class: "muted small pad-y" }, `and ${more} more.`) : "")];
}

const bar = (m) => h("div", { class: "perm-row tests-model" }, h("div", { class: "perm-text" }, h("b", {}, m.label), h("span", { class: "muted small" }, m.whole ? `  ${Math.max(1, Math.round(m.seconds))} s each` : `  ${m.done} of ${m.of} done`)),
  h("span", { class: "answer-wrap" }, h("div", { class: "meter short-meter", title: `By chance it can lie between ${pct(m.low)}% and ${pct(m.high)}%.` }, h("i", { style: `width:${pct(m.right)}%` })), h("b", { class: "short-num" }, `${pct(m.right)}%`), h("span", { class: "muted small short-give" }, `\u00b1 ${Math.max(1, Math.round((pct(m.high) - pct(m.low)) / 2))}`)));

async function fetchOne(id, seed) { try { got.set(id, await api(`/api/tests?case=${encodeURIComponent(id)}&seed=${seed}`)); } catch (e) { got.set(id, { error: e.message }); } draw(); }
function question(k, c) {
  const q = got.get(c.id);
  if (!q) { fetchOne(c.id, 1); return h("p", { class: "muted small" }, "Loading\u2026"); }
  if (q.error) return h("p", { class: "warn" }, q.error);
  const block = (title, text, cls = "") => h("div", { class: "tests-block" }, h("div", { class: "muted small" }, title), h("pre", { class: cls }, text));
  return h("div", { class: "tests-q" },
    q.seeds > 1 ? h("div", { class: "row small" }, h("span", { class: "muted" }, "Round"), Array.from({ length: q.seeds }, (_, n) => h("button", { type: "button", class: "link" + (q.seed === n + 1 ? " lit" : ""), onclick: () => fetchOne(c.id, n + 1) }, String(n + 1)))) : "",
    q.picture ? h("img", { src: link(`/api/tests/picture?name=${q.picture}`), alt: "The picture that belongs to this question", loading: "lazy" }) : "",
    q.system ? block("What it is told before", q.system) : "", q.before.length ? block("What was said before", q.before.join("\n")) : "", q.text ? block("Question", q.text) : "", q.tools.length ? block("Tools it can use", q.tools.join(", ")) : "", block("Right answer", q.right, "tests-right"),
    q.answers.length ? q.answers.map((a) => block(`${a.points === 1 ? "\u2713" : "\u2717"} ${a.model}, ${Math.round(a.seconds)} s${a.why ? `: ${a.why}` : ""}`, a.said, a.points === 1 ? "tests-right" : "tests-wrong")) : h("p", { class: "muted small" }, "No model has answered this one yet."),
    c.own ? h("div", { class: "row" }, button("Change", () => testForm(d, q.own)), button("Delete", async () => await ask(`Delete the test ${c.name}?`) && send({ drop: c.id }))) : "");
}

const LEVEL = { 1: "easy", 2: "middle", 3: "hard" };
function line(k, c) {
  const marks = c.by.map((m) => h("span", { class: "tests-mark " + (m.right === m.of ? "all" : m.right ? "some" : "none"), title: `${m.model}: ${m.right} of ${m.of} right` }, `${m.model.split(" ")[0]} ${m.right}/${m.of}`));
  return h("div", { class: "perm-row tests-line" + (c.on && k.on ? "" : " off") }, fold(c.id, "tests-one", h("summary", {}, h("span", {}, c.name), h("span", { class: "muted small" }, c.own ? "yours" : LEVEL[c.level]), h("span", { class: "tests-marks" }, marks), c.aside ? h("span", { class: "muted small" }, `Does not count: ${c.aside}. `, h("button", { type: "button", class: "link", onclick: (e) => { e.preventDefault(); send({ on: c.id }); } }, "Count it")) : ""), () => question(k, c)),
    toggle(c.on, (v) => send({ [v ? "on" : "off"]: c.id }), c.name));
}

function kind(k) {
  const top = k.models.find((m) => m.whole);
  return h("div", { class: "perm-card tests-kind" + (k.on ? "" : " off") }, h("div", { class: "tests-head" }, fold(k.id, "tests-fold", h("summary", {}, h("b", {}, k.name), h("span", { class: "muted small" }, `${k.cases.length} question${k.cases.length === 1 ? "" : "s"}`), top ? h("span", { class: "small tests-top" }, `Best: ${top.label} ${pct(top.right)}%`) : ""),
    () => h("div", {}, h("p", { class: "muted small" }, k.about), k.models.map(bar), k.say ? h("p", { class: "small" }, k.say) : "",
      h("div", { class: "row" }, button(k.left ? `Run these (${span(k.left)})` : "Run these", () => send({ run: [k.id] }), !k.left || Boolean(d.now.text)), k.eyes ? "" : button("Add a test", () => testForm(d, { kind: k.id })), k.own ? button("Change", () => kindForm(k)) : "", k.own ? button("Delete", async () => await ask(`Delete ${k.name} with its ${k.cases.length} tests?`) && send({ drop: k.id })) : ""),
      k.cases.map((c) => line(k, c)))), toggle(k.on, (v) => send({ [v ? "on" : "off"]: k.id }), k.name)));
}

function draw() {
  clearTimeout(timer);
  if (!on) return;
  if (!d) return box.replaceChildren(h("p", { class: said ? "warn" : "muted small" }, said || "Loading\u2026"));
  const all = d.together.models;
  box.replaceChildren(...now(), ...next(),
    head("Kinds of work", h("span", { class: "row tests-add" }, button("New kind of work", () => kindForm(null)), button("New test", () => testForm(d, {}))), `Each question has one right answer that the app checks itself. Every model gets the same ones, ${d.seeds} rounds with other names and numbers. When two models are close, both get ${d.most - d.seeds} more rounds. The switch takes a question or a whole kind out.`),
    all.length ? h("div", { class: "perm-card" }, h("h2", {}, "Everything together"), all.map(bar), h("p", { class: "small" }, d.together.say)) : "", ...d.kinds.map(kind));
  timer = setTimeout(load, d.now.text ? 3000 : 20000);
}

export function testsTab() {
  if (!on) { on = true; setTimeout(load); }
  draw();
  return [box, ...groups(["idle"])];
}
