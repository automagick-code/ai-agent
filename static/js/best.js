// How well each model did the tests for a kind of work (core/model_roles.py). The table fills by itself while the workshop tests; no model is changed for it.
import { api, h } from "./api.js";
import { head, settingRow, st } from "./opts.js";
import { shortTab } from "./short.js";

function model(r, m, n) {
  const all = r.tests.length, enough = m.done * 2 >= all;
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, m.label), n === 0 && r.models.length > 1 && enough && !m.out && (!r.short.length || r.models.slice(1).every((x) => m.over.includes(x.key))) ? h("span", { class: "muted small" }, "  best here") : "",
    h("div", { class: "muted small" }, m.out ? "Out: it gave a wrong yes. " : "", m.weak.length ? `Weak at: ${m.weak.join(", ")}. ` : "", m.left.length ? `${m.left.length} of ${all} tests not done yet.` : "")),
  h("span", { class: "answer-wrap" }, h("div", { class: "meter", style: "width:120px" }, h("i", { style: `width:${m.right}%` })), h("b", { style: "min-width:3em;text-align:right" }, `${m.right}%`), h("span", { class: "muted small", style: "min-width:5em;text-align:right" }, `${m.minutes} min`)));
}

export const results = (r) => (r.models.length ? r.models.map((m, n) => model(r, m, n)) : h("div", { class: "muted small" }, "No results yet."));

const shortBox = h("div", {});
let paint = () => {};
/** The switch in it was changed. */
export const paintGood = () => paint();
/** Models, Model management, at the bottom: the results alone, and who fills them in. */
export async function showGood(where) {
  let got;
  try { got = await api("/api/best"); } catch (e) { return where.replaceChildren(h("p", { class: "warn" }, e.message)); }
  const HOW = "Each model gets the same short questions, each with one right answer that the app checks itself. Which one is taken you choose under Chat, Roles. A kind of work is a small text file; your own go into " + got.folder + ", built like those in catalog\\model_roles. Your own ones may name long tests; those are compared by the tests both models did, closer than 5 points counts as equal, then the faster one wins.";
  const when = got.workshop ? "This is the workshop: it runs these tests by itself, day and night, with the model that is loaded (Bench, Keep testing)." : "The workshop runs them by itself while \"Keep testing\" is on there, with the model that is loaded. Else this copy can do it while you are away:";
  paint = () => {
    const idle = st.data.groups.flatMap((g) => g.items).find((x) => x.id === "models.idle");
    where.replaceChildren(shortBox, head("Who runs these tests, and when", "", HOW), h("div", { class: "perm-card" }, h("div", { class: "pad-y" }, when), got.workshop ? "" : settingRow(idle), got.idle ? h("div", { class: "muted small pad-y" }, got.idle) : ""),
      ...got.roles.filter((r) => !r.short.length).flatMap((r) => [head(r.name, got.workshop ? h("button", { type: "button", class: "link", onclick: async () => { got = await api("/api/best", { first: r.id }); paint(); } }, got.first === r.id ? "Is tested first" : "Test this first") : "", `${r.about} ${r.tests.length} tests. What counts: ${r.counts}.`),
        h("div", { class: "perm-card" }, results(r))]));
  };
  paint();
  shortTab(shortBox);
}
