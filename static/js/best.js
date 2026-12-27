// Models, "Which for what": the roles and how well each model did their tests (core/model_roles.py). The table fills by itself while the workshop tests; no model is changed for it.
import { api, h } from "./api.js";
import { head, load, onDraw, groups, st } from "./opts.js";

let page = null, d = null, said = "";
export async function showBest(where) {
  page = where; said = "";
  onDraw(draw);
  try { d = await api("/api/best"); await load(); } catch (e) { said = e.message; }
  draw();
}
const choose = async (role, key) => { try { d = await api("/api/best", { role, key }); said = ""; } catch (e) { said = e.message; } draw(); };
const first = async (id) => { try { d = await api("/api/best", { first: id }); said = "Its tests come next, with the model that is loaded."; } catch (e) { said = e.message; } draw(); };

function model(r, m, n) {
  const all = r.tests.length, enough = m.done * 2 >= all;
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, m.label), n === 0 && r.models.length > 1 && enough && !m.out ? h("span", { class: "muted small" }, "  best here") : "",
    h("div", { class: "muted small" }, m.out ? "Out: it gave a wrong yes. " : "", m.weak.length ? `Weak at: ${m.weak.join(", ")}. ` : "", m.left.length ? `${m.left.length} of ${all} tests not done yet.` : "")),
  h("span", { class: "answer-wrap" }, h("div", { class: "meter", style: "width:120px" }, h("i", { style: `width:${m.right}%` })), h("b", { style: "min-width:3em;text-align:right" }, `${m.right}%`), h("span", { class: "muted small", style: "min-width:5em;text-align:right" }, `${m.minutes} min`)));
}

function draw() {
  if (!page) return;
  if (!d) return page.replaceChildren(h("p", { class: "warn" }, said));
  page.replaceChildren(h("p", { class: "note" + (said ? "" : " hidden"), role: "status" }, said),
    h("p", { class: "muted small" }, "How much each model gets right, for each kind of work. The workshop's tests fill this in by themselves, with whatever model is loaded. Two models are only compared by tests both have done; closer than 5 points counts as equal, then the faster one wins. Here you also choose which one is taken."),
    ...(st.data ? groups(["models"]) : []),
    ...d.roles.flatMap((r) => [head(r.name, d.workshop ? h("button", { type: "button", class: "link", onclick: () => first(r.id) }, d.first === r.id ? "Is tested first" : "Test this first") : ""),
      h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("div", { class: "small" }, r.about), h("div", { class: "muted small" }, `${r.tests.length} tests. What counts: ${r.counts}.`)),
        h("label", { class: "voice-model" }, h("span", { class: "small" }, "Take for this"), h("select", { "aria-label": `Model for ${r.name}`, onchange: (e) => choose(r.id, e.target.value) }, [["", "the best of the tests"], ["stay", "whatever is loaded"], ...d.here.map((m) => [m.key, m.label])].map(([v, t]) => h("option", { value: v, selected: v === (d.chosen[r.id] || "") }, t))))),
        r.models.length ? r.models.map((m, n) => model(r, m, n)) : h("div", { class: "muted small" }, "No results yet."))]),
    h("p", { class: "muted small" }, "A role is a small text file. Your own go into ", h("code", {}, d.folder), ", built like those in catalog\\model_roles."));
}
