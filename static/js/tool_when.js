// His own words for a tool, as many lines as he likes, each with its own "when" (core/tool_words.py). Part of a tool's page (tool_open.js).
import { api, h } from "./api.js";

const WHEN = [["always", "Always"], ["project", "Only in one project"], ["role", "Only for one role"], ["words", "When my message has these words"]];
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

/** got: what /api/tool-words says. */
export function toolLines(name, got, tell) {
  const box = h("div", {}), blank = () => ({ text: "", when: "always", of: "" });
  let rows = structuredClone(got.words[name] || [blank()]);
  const choice = (list, r, first) => h("select", { "aria-label": first, onchange: (e) => { r.of = e.target.value; } }, h("option", { value: "" }, first), list.map((x) => h("option", { value: String(x.id), selected: String(x.id) === r.of }, x.name)), r.of && !list.some((x) => String(x.id) === r.of) ? h("option", { value: r.of, selected: true }, "(is gone)") : "");
  const one = (r, n) => {
    const t = h("textarea", { rows: 3, "aria-label": "Your own words for this tool", style: "width:100%", placeholder: "For example: search in German first. Never open more than three pages.", oninput: (e) => { r.text = e.target.value; } });
    t.value = r.text;
    return h("div", { class: "pad-y" }, t, h("div", { class: "row wrap" }, h("span", { class: "small" }, "When"), h("select", { "aria-label": "When it counts", onchange: (e) => { r.when = e.target.value; r.of = ""; draw(); } }, WHEN.map(([v, s]) => h("option", { value: v, selected: v === r.when }, s))),
      r.when === "project" ? choice(got.projects, r, "Choose the project") : r.when === "role" ? choice(got.roles, r, "Choose the role") : r.when === "words" ? h("input", { value: r.of, "aria-label": "Words", placeholder: "recipe, cake", oninput: (e) => { r.of = e.target.value; } }) : "",
      rows.length > 1 ? button("Remove", () => { rows.splice(n, 1); draw(); }) : ""));
  };
  const keep = async () => { try { got = await api("/api/tool-words", { name, lines: rows }); rows = structuredClone(got.words[name] || [blank()]); draw(); tell("Kept. New chats read it."); } catch (e) { tell(e.message); } };
  const draw = () => box.replaceChildren(...rows.map(one), h("div", { class: "row wrap" }, button("Keep", keep, "primary"), button("Another line", () => { rows.push(blank()); draw(); })));
  draw();
  return box;
}
