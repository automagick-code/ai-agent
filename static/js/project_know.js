// Page Jobs, Projects, in a project: what is known about it, notes and lessons in one list (core/know.py). They go with the project when it is deleted.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { info, toggle } from "./opts.js";

export function knows(p) {
  const box = h("div", { class: "proj-know" });
  let typed = "";
  const show = (d) => {
    const line = (x, lesson) => h("div", { class: "perm-row" + (x.on ? "" : " off") }, h("div", { class: "perm-text" }, lesson ? h("b", {}, x.topic) : "", h("span", { class: "muted small" }, lesson ? `${x.waits ? "  Keep this? " : "  "}told when it fits: ${x.when}` : "told in every chat"), h("div", { class: "small" }, x.text)),
      h("span", { class: "answer-wrap" }, h("button", { type: "button", class: "link", title: "It counts in every project then", onclick: () => send({ [lesson ? "lesson" : "note"]: x.id, everywhere: true }) }, "For all projects"),
        h("button", { type: "button", class: "link", onclick: async () => await ask("Delete this?", "Delete") && send({ [lesson ? "lesson" : "note"]: x.id, drop: true }) }, "Delete"), toggle(x.on, (on) => send({ [lesson ? "lesson" : "note"]: x.id, on }), "On")));
    const text = h("input", { value: typed, placeholder: "Something it should always know here", "aria-label": "New note for this project", oninput: (e) => { typed = e.target.value; } });
    box.replaceChildren(h("div", { class: "pad-y" }, h("b", {}, `What it knows about this project (${d.notes.length + d.lessons.length})`), info("Your notes, and what the model learned here from mistakes. Only chats and jobs of this project get them. They go when you delete the project.")),
      ...d.notes.map((x) => line(x, false)), ...d.lessons.map((x) => line(x, true)),
      h("form", { class: "row", onsubmit: (e) => { e.preventDefault(); if (typed.trim()) { const add = typed; typed = ""; send({ add }); } } }, text, h("button", { type: "submit", class: "btn small" }, "Add")), d.error ? h("p", { class: "warn" }, d.error) : "");
  };
  const send = async (body) => { try { show(await api("/api/projects/know", { project: p.id, ...body })); } catch (e) { box.append(h("p", { class: "warn" }, e.message)); } };
  api(`/api/projects/know?project=${p.id}`).then(show).catch((e) => box.replaceChildren(h("p", { class: "warn" }, e.message)));
  return box;
}
