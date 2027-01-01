// Notes, a section of the page Roles: short texts of his, and who gets them (every chat, or chosen roles alone). Add, change, switch on or off, delete (core/notes.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head } from "./opts.js";

export const notesBox = h("div", { id: "notesBox" });      // put into the page by roles.js; it is drawn here also while it is not on the screen
const page = () => notesBox;
const FROM = { model: "written down by the model", "old memory": "from the old memory" };
let data = null;
let editing = {};                              // id -> changed text of a note that is open for editing; survives a redraw too
let marks = {};                                // id -> what the model said about it
async function check() {
  say("The model reads your notes. This takes up to a minute\u2026");
  try { const got = (await api("/api/notes/check", {})).notes; marks = Object.fromEntries(got.map((x) => [x.id, x])); draw(`${got.filter((x) => x.say !== "keep").length} of ${got.length} may be out of date.`); } catch (e) { say(e.message); }
}
let typed = { text: "", project: null, roles: [] };       // a half-written new note survives a redraw

// Runs one change and draws the page again. False = it was refused (the reason is on the page).
async function send(body) {
  try { data = await api("/api/notes", body); draw(data.said); return true; } catch (e) { say(e.message); return false; }
}

function say(text) {
  const line = page().querySelector("#noteSaid");
  if (line) { line.textContent = text || ""; line.classList.toggle("hidden", !text); }
}

// Which chats a note is for.
function where(value, onchange) {
  const known = data.projects.some((p) => p.id === value) || value == null;
  const options = [h("option", { value: "", selected: value == null }, "For all projects"),
    ...data.projects.map((p) => h("option", { value: String(p.id), selected: p.id === value }, "Only for " + p.name))];
  if (!known) options.push(h("option", { value: String(value), selected: true }, "Only for project " + value));
  return h("select", { class: "role-select", "aria-label": "Which projects this note is for",
    onchange: (e) => onchange(e.target.value ? Number(e.target.value) : null) }, options);
}

// Who gets it. None ticked = the usual: it stands at the start of every chat.
let unfolded = false;
let choosing = null;                           // the note whose boxes are open
function who(roles, put, id) {
  const name = (r) => data.roles.find((x) => x.id === r)?.name || "a role that is gone";
  return h("details", { class: "small", open: choosing === id, ontoggle: (e) => { if (e.target.open) choosing = id; else if (choosing === id) choosing = null; } }, h("summary", {}, "Who gets it: " + (roles.length ? roles.map(name).join(", ") : "all roles")),
    data.roles.map((r) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: roles.includes(r.id), onchange: (e) => { choosing = id; put(e.target.checked ? [...roles, r.id] : roles.filter((x) => x !== r.id)); } }), h("span", {}, r.name))),
    roles.length ? h("button", { class: "link", type: "button", onclick: () => put([]) }, "All roles again") : "");
}

function textBox(text) {
  return h("textarea", { class: "note-box", rows: "2", "aria-label": "Text of the note" }, text);
}

function row(note) {
  const box = h("div", { class: "one-note" + (note.on ? "" : " off") });
  const text = h("div", { class: "note-text" }, note.text);
  const edit = h("button", { class: "link", type: "button" }, "Edit");
  const open = () => {
    const area = textBox(editing[note.id] ?? note.text);
    const close = () => { delete editing[note.id]; draw(); };
    const save = async () => {
      if (area.value.trim() === note.text) return close();
      if (await send({ change: { id: note.id, text: area.value } })) close();
    };
    editing[note.id] = area.value;
    area.oninput = () => { editing[note.id] = area.value; };
    area.onkeydown = (e) => { if (e.key === "Escape") close(); };
    text.replaceWith(h("div", {}, area, h("div", { class: "row" },
      h("button", { class: "btn small primary", type: "button", onclick: save }, "Save"),
      h("button", { class: "btn small", type: "button", onclick: close }, "Cancel"))));
    edit.remove();
    return area;
  };
  edit.onclick = () => open().focus();
  const mark = marks[note.id], tint = { look: "Have a look: ", drop: "Can go: ", keep: "Still good: " };
  const about = [`Note ${note.id}`, FROM[note.by], note.added].filter(Boolean).join(" · ");
  if (mark) text.append(h("div", { class: mark.say === "keep" ? "muted small" : "warn small" }, tint[mark.say] + mark.why));
  box.append(text, h("div", { class: "row small" },
    h("label", { title: "Off = kept here, but the model does not get it" }, h("input", { type: "checkbox", checked: note.on,
      onchange: async (e) => { if (!await send({ change: { id: note.id, on: e.target.checked } })) e.target.checked = note.on; } }), note.on ? " On" : " Off"),
    where(note.project, (project) => send({ change: { id: note.id, project } })), who(note.roles, (roles) => send({ change: { id: note.id, roles } }), note.id), edit,
    h("button", { class: "link", type: "button", onclick: async () => await ask("Delete this note? It cannot be put back.") && send({ remove: note.id }) }, "Delete"),
    h("span", { class: "muted" }, about)));
  if (note.id in editing) open();
  return box;
}

function addBox() {
  const area = textBox(typed.text);
  area.placeholder = 'For example: "My notes live in D:\\Notes"';
  area.oninput = () => { typed.text = area.value; };
  const add = async () => {
    if (!area.value.trim()) return area.focus();
    const kept = typed;
    typed = { text: "", project: typed.project, roles: typed.roles };
    if (!await send({ add: { text: area.value, project: kept.project, roles: kept.roles } })) typed = kept;
  };
  return h("div", { class: "card-box" }, h("b", {}, "New note"), area,
    h("div", { class: "row" }, where(typed.project, (project) => { typed.project = project; }), who(typed.roles, (roles) => { typed.roles = roles; draw(); }, "new"),
      h("button", { class: "btn small primary", type: "button", onclick: add }, "Add note")));
}

function draw(said = "") {
  const all = data.notes.filter((n) => n.project == null);
  page().replaceChildren(head("Notes", "", "Who gets them: all roles, that is the start of every new chat, so every role that works there has read it (the planner has not). Or tick the roles that get a note: then it goes only with the words of those. A chat that is already open may keep the notes it started with. Nothing is added on its own: only what you type here, or what you ask the model to remember."),
    data.broken.length ? h("p", { class: "warn" }, `The notes file could not be read. It was kept as config\\${data.broken.join(", config\\")}, and a new list was started.`) : "",
    h("p", { class: "warn" + (said ? "" : " hidden"), id: "noteSaid" }, said || ""),
    addBox(),
    h("div", { class: "row wrap" }, h("button", { class: "btn small", type: "button", onclick: check }, "Ask the model which are out of date"), h("span", { class: "muted small" }, "It only marks them.")),
    h("details", { class: "perm-card", open: unfolded, ontoggle: (e) => { unfolded = e.target.open; } }, h("summary", {}, `Notes for every project (${all.length})`), all.length ? [...all].reverse().map(row) : h("div", { class: "muted small pad-y" }, "None.")),
    data.notes.length > all.length ? h("p", { class: "muted small" }, `${data.notes.length - all.length} more belong to one project. They stand there: Jobs, Projects.`) : "");
}

export function init() {}
export async function onShow() {
  try { data = await api("/api/notes"); draw(); } catch (e) { page().replaceChildren(h("h1", {}, "Notes"), h("p", { class: "warn" }, e.message)); }
}
