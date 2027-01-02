// The roadmap of a project, on the page Projects: big things for later (core/roadmap.py, web/api_roadmap.py). The same list stands beside a chat of that project (roadmap.js).
import { api, h } from "./api.js";
import { info } from "./opts.js";
import { SIGN, SAYS } from "./roadmap.js";

const unfolded = new Set();
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

export function projectRoadmap(project, tell) {
  const box = h("div", {}), fresh = {};
  let p = null;
  const send = async (id, body) => { try { p = { ...p, items: (await api("/api/roadmap", { project: id, ...body })).roadmap.items }; } catch (e) { tell(e.message, true); } draw(); };
  const one = (i, n) => h("div", { class: "perm-row" + (i.state === "dropped" || i.state === "done" ? " off" : "") }, h("div", { class: "perm-text" }, h("b", {}, `${SIGN[i.state]} ${i.name}`), h("div", { class: "muted small clamp" }, i.words[0] && i.words[0] !== i.name ? i.words[0] : "")),
    h("span", { class: "answer-wrap" }, h("select", { "aria-label": `How it stands: ${i.name}`, onchange: (e) => send(p.id, { do: "state", item: i.id, state: e.target.value }) }, Object.keys(SAYS).map((s) => h("option", { value: s, selected: s === i.state }, SAYS[s]))),
      h("button", { type: "button", class: "btn small", disabled: !n, "aria-label": "Up", onclick: () => send(p.id, { do: "up", item: i.id }) }, "\u2191"), h("button", { type: "button", class: "btn small", disabled: n === p.items.length - 1, "aria-label": "Down", onclick: () => send(p.id, { do: "down", item: i.id }) }, "\u2193")));
  function draw() {
  const text = h("input", { value: fresh.text || "", placeholder: "Something big for later", "aria-label": "New item", style: "flex:1", oninput: (e) => { fresh.text = e.target.value; } });
  box.replaceChildren(h("details", { class: "perm-card", open: unfolded.has(project.id), ontoggle: (e) => { if (e.target !== e.currentTarget) return; if (e.target.open) unfolded.add(project.id); else unfolded.delete(project.id); } },
    h("summary", {}, `Roadmap (${p.items.length})`, info("Big things for later. Nothing of it is done before you say so. To begin with one, say it in a chat of this project; it then gets a plan of its own.")), [...(p.items.length ? p.items.map(one) : [ h("div", { class: "muted small pad-y" }, "Nothing on it yet.")]), h("div", { class: "row pad-y" }, text, button("Add", () => { const t = (fresh.text || "").trim(); if (t) { fresh.text = ""; send(p.id, { do: "add", text: t }); } }, "primary"))]));
  }
  api(`/api/roadmaps?project=${project.id}`).then((got) => { p = got.projects[0]; if (p) draw(); }).catch((e) => tell(e.message, true));
  return box;
}
