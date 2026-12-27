// Tools page, tab "Research": a form that becomes a message. How research is done stands in the settings (core/stack_kinds.py) and is added by the app.
import { api, h } from "./api.js";
import * as chat from "./chat.js";

const ENDS = [
  ["answer", "Answer my question", "At the end: answer the question, and say how sure that is."],
  ["choose", "Compare and recommend one", "At the end: compare what there is, recommend one and say why, and why not the others."],
  ["ideas", "Ideas for my project", "At the end: a list of ideas that fit this project, the most useful first. For each: what it is, who does it already and how well it works there, what it would change in this project, and how big the work is."],
  ["guide", "Instructions to follow", "At the end: instructions step by step for this PC, with exact commands and versions, and how to see that each step worked."],
];
let projects = null, form = { about: "", project: "", end: "answer", more: "" }, written = null;      // written: the message, once he has changed it himself

function message() {
  const p = projects.find((x) => String(x.id) === form.project);
  return [`Do research: ${form.about.trim()}`, p ? `It is for the project ${p.name}${p.folder ? `, in the folder ${p.folder}` : ""}.` : "",
    ENDS.find(([id]) => id === form.end)[2], form.more.trim()].filter(Boolean).join("\n");
}

export function researchTab(redraw, tell, settings) {
  if (!projects) {
    api("/api/research").then((d) => { projects = d.projects; redraw(); }).catch((e) => tell(e.message, true));
    return [h("p", { class: "muted small" }, "Loading…")];
  }
  const out = h("textarea", { rows: 6, class: "note-box", "aria-label": "The message that is sent", oninput: (e) => { written = e.target.value; } }, written ?? message());
  const change = (key) => (e) => { form[key] = e.target.value; written = null; out.value = message(); };
  const go = () => {
    if (!form.about.trim() && written === null) return tell("Say what it should look for first.", true);
    if (!chat.start(out.value)) return;             // no model is ready: the message waits in the box
    form = { ...form, about: "", more: "" };
    written = null;
  };
  return [h("p", { class: "muted small" }, "Fill this in and the app writes the request. You can also just say \"do research on …\" in a chat; add \"a little\", \"in-depth\", \"read 25 pages\" or \"at most 30 minutes\" when you want more or less than usual."),
    h("div", { class: "perm-card" },
      h("label", { class: "small" }, "What should it find out?"), h("textarea", { rows: 2, class: "note-box", placeholder: "For example: what do the best coding helpers do so that a small model makes fewer mistakes", oninput: change("about") }, form.about),
      h("div", { class: "row" }, h("select", { "aria-label": "For which project", onchange: change("project") }, h("option", { value: "" }, "For no project"),
        projects.map((p) => h("option", { value: String(p.id), selected: String(p.id) === form.project }, "For " + p.name))),
      h("select", { "aria-label": "What you want at the end", onchange: change("end") }, ENDS.map(([id, label]) => h("option", { value: id, selected: id === form.end }, label)))),
      h("label", { class: "small" }, "Anything else? (what you know already, what you do not want)"), h("textarea", { rows: 2, class: "note-box", oninput: change("more") }, form.more)),
    h("div", { class: "perm-card" }, h("label", { class: "small" }, "This is sent. Change it as you like."), out,
      h("div", { class: "row" }, h("button", { type: "button", class: "btn primary", onclick: go }, "Start in a new chat"),
        h("button", { type: "button", class: "link", onclick: settings }, "Number of pages, time, and how it is done")))];
}
