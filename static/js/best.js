// Chat, "Roles": the kinds of work and how well each model did their tests (core/model_roles.py). The table fills by itself while the workshop tests; no model is changed for it.
import { api, h } from "./api.js";
import { showHelp } from "./outside.js";
import { flowPick, forgetFlowUse, needFlows } from "./flow_pick.js";
import { head, load, onDraw, groups, settingRow, st } from "./opts.js";

let top = null, page = null, d = null, said = "";
export async function showBest(where) {
  page = where; said = "";
  const help = h("div", {});
  page.replaceChildren(top = h("div", {}), help);
  forgetFlowUse();
  onDraw(draw);
  showHelp(help);
  try { d = await api("/api/best"); await load(); } catch (e) { said = e.message; }
  draw();
}
const choose = async (role, key) => { try { d = await api("/api/best", { role, key }); said = ""; } catch (e) { said = e.message; } draw(); };

function model(r, m, n) {
  const all = r.tests.length, enough = m.done * 2 >= all;
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, m.label), n === 0 && r.models.length > 1 && enough && !m.out ? h("span", { class: "muted small" }, "  best here") : "",
    h("div", { class: "muted small" }, m.out ? "Out: it gave a wrong yes. " : "", m.weak.length ? `Weak at: ${m.weak.join(", ")}. ` : "", m.left.length ? `${m.left.length} of ${all} tests not done yet.` : "")),
  h("span", { class: "answer-wrap" }, h("div", { class: "meter", style: "width:120px" }, h("i", { style: `width:${m.right}%` })), h("b", { style: "min-width:3em;text-align:right" }, `${m.right}%`), h("span", { class: "muted small", style: "min-width:5em;text-align:right" }, `${m.minutes} min`)));
}

const results = (r) => (r.models.length ? r.models.map((m, n) => model(r, m, n)) : h("div", { class: "muted small" }, "No results yet."));

function draw() {
  if (!page) return;
  if (!d) return top.replaceChildren(h("p", { class: "warn" }, said));
  const pickModel = (r) => h("label", { class: "voice-model" }, h("span", { class: "small" }, "Model"), h("select", { "aria-label": `Model for ${r.name}`, onchange: (e) => choose(r.id, e.target.value) }, [["", "the best of the tests"], ["stay", "whatever is loaded"], ...d.here.map((m) => [m.key, m.label])].map(([v, t]) => h("option", { value: v, selected: v === (d.chosen[r.id] || "") }, t))));
  const tell = (text) => { said = text; draw(); }, flows = needFlows(draw)?.roles || [];
  top.replaceChildren(h("p", { class: "note" + (said ? "" : " hidden"), role: "status" }, said),
    ...(st.data ? groups(["models"], ["models.idle"]) : []), head("Kinds of work", "", "The model counts only while \"Switch to the best model for the job\" is not off. The job flow is followed in every step of that kind. The tests are explained under Models, Model settings, at the bottom."),
    h("div", { class: "perm-card" }, d.roles.map((r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), h("div", { class: "muted small" }, r.about), r.models.length ? h("details", {}, h("summary", { class: "small" }, "Results of the tests"), results(r)) : ""),
      h("span", { class: "answer-wrap role-picks" }, pickModel(r), flows.includes(r.id) ? flowPick(`role:${r.id}`, draw, tell) : "")))));
}

/** Models, Model settings, at the bottom: the results alone, and who fills them in. */
export async function showGood(where) {
  let got;
  try { got = await api("/api/best"); await load(); } catch (e) { return where.replaceChildren(h("p", { class: "warn" }, e.message)); }
  const HOW = "How much each model gets right, for each kind of work: real little jobs with a right answer. Two models are only compared by tests both have done; closer than 5 points counts as equal, then the faster one wins. Which one is taken you choose under Chat, Roles. A kind of work is a small text file; your own go into " + got.folder + ", built like those in catalog\\model_roles.";
  const when = got.workshop ? "This is the workshop: it runs these tests by itself, day and night, with the model that is loaded (Bench, Keep testing)." : "The workshop runs them by itself while \"Keep testing\" is on there, with the model that is loaded. Else this copy can do it while you are away:";
  const paint = () => {
    const idle = st.data.groups.flatMap((g) => g.items).find((x) => x.id === "models.idle");
    where.replaceChildren(head("Who runs these tests, and when", "", HOW), h("div", { class: "perm-card" }, h("div", { class: "pad-y" }, when), got.workshop ? "" : settingRow(idle), got.idle ? h("div", { class: "muted small pad-y" }, got.idle) : ""),
      ...got.roles.flatMap((r) => [head(r.name, got.workshop ? h("button", { type: "button", class: "link", onclick: async () => { got = await api("/api/best", { first: r.id }); paint(); } }, got.first === r.id ? "Is tested first" : "Test this first") : "", `${r.about} ${r.tests.length} tests. What counts: ${r.counts}.`),
        h("div", { class: "perm-card" }, results(r))]));
  };
  onDraw(paint);
  paint();
}
