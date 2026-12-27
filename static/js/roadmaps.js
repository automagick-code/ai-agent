// Page Jobs, "Planning": the roadmaps of all projects, big things for later (core/roadmap.py, web/api_roadmap.py). The same list stands beside a chat of that project (roadmap.js).
import { api, h } from "./api.js";
import { head } from "./opts.js";
import { SIGN, SAYS } from "./roadmap.js";

let d = null, open = "";
const fresh = {};
export const forgetRoadmaps = () => { d = null; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

export function roadmapsTab(redraw, tell) {
  if (!d) { api("/api/roadmaps").then((got) => { d = got.projects; open ||= String(d.find((p) => p.items.length)?.id ?? d[0]?.id ?? ""); redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026")]; }
  const send = async (project, body) => { try { const got = (await api("/api/roadmap", { project, ...body })).roadmap; d = d.map((p) => (p.id === project ? { ...p, items: got.items } : p)); tell(""); } catch (e) { tell(e.message, true); } redraw(); };
  const p = d.find((x) => String(x.id) === open);
  const one = (i, n) => h("div", { class: "perm-row" + (i.state === "dropped" || i.state === "done" ? " off" : "") }, h("div", { class: "perm-text" }, h("b", {}, `${SIGN[i.state]} ${i.name}`), h("div", { class: "muted small clamp" }, i.words[0] && i.words[0] !== i.name ? i.words[0] : "")),
    h("span", { class: "answer-wrap" }, h("select", { "aria-label": `How it stands: ${i.name}`, onchange: (e) => send(p.id, { do: "state", item: i.id, state: e.target.value }) }, Object.keys(SAYS).map((s) => h("option", { value: s, selected: s === i.state }, SAYS[s]))),
      h("button", { type: "button", class: "btn small", disabled: !n, "aria-label": "Up", onclick: () => send(p.id, { do: "up", item: i.id }) }, "\u2191"), h("button", { type: "button", class: "btn small", disabled: n === p.items.length - 1, "aria-label": "Down", onclick: () => send(p.id, { do: "down", item: i.id }) }, "\u2193")));
  const text = h("input", { value: fresh.text || "", placeholder: "Something big for later", "aria-label": "New item", style: "flex:1", oninput: (e) => { fresh.text = e.target.value; } });
  return [head("Roadmap", d.length ? h("select", { "aria-label": "Project", onchange: (e) => { open = e.target.value; redraw(); } }, d.map((x) => h("option", { value: String(x.id), selected: x === p }, `${x.name}${x.items.length ? ` (${x.items.length})` : ""}`))) : "", "Big things for later, one list for each project. To begin with one, say it in a chat of that project; it then gets a plan of its own."),
    h("div", { class: "perm-card" }, !p ? h("div", { class: "muted small pad-y" }, "There is no project yet. Say \"new project called \u2026\" in a chat.") : [...(p.items.length ? p.items.map(one) : [ h("div", { class: "muted small pad-y" }, "Nothing on it yet.")]), h("div", { class: "row pad-y" }, text, button("Add", () => { const t = (fresh.text || "").trim(); if (t) { fresh.text = ""; send(p.id, { do: "add", text: t }); } }, "primary"))])];
}
