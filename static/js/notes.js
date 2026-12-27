// Notes page: the short texts that go along with every new chat. Add, change, switch on or off, delete.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";

const page = () => document.querySelector("#notesBox");
const FROM = { model: "written down by the model", "old memory": "from the old memory" };
let data = null;
let editing = {};                              // id -> changed text of a note that is open for editing; survives a redraw too
let marks = {};                                // id -> what the model said about it
async function check() {
  say("The model reads your notes. This takes up to a minute\u2026");
  try { const got = (await api("/api/notes/check", {})).notes; marks = Object.fromEntries(got.map((x) => [x.id, x])); draw(`${got.filter((x) => x.say !== "keep").length} of ${got.length} may be out of date.`); } catch (e) { say(e.message); }
}
let typed = { text: "", project: null };       // a half-written new note survives a redraw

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
    where(note.project, (project) => send({ change: { id: note.id, project } })), edit,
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
    typed = { text: "", project: typed.project };
    if (!await send({ add: { text: area.value, project: kept.project } })) typed = kept;
  };
  return h("div", { class: "card-box" }, h("b", {}, "New note"), area,
    h("div", { class: "row" }, where(typed.project, (project) => { typed.project = project; }),
      h("button", { class: "btn small primary", type: "button", onclick: add }, "Add note")));
}

function draw(said = "") {
  const on = data.notes.filter((n) => n.on).length;
  page().replaceChildren(h("p", { class: "muted small" }, "Short texts the model gets at the start of every new chat. A chat that is already open may keep the notes it started with. "
      + "Nothing is added on its own: only what you type here, or what you ask the model to remember."),
    data.broken.length ? h("p", { class: "warn" }, `The notes file could not be read. It was kept as config\\${data.broken.join(", config\\")}, and a new list was started.`) : "",
    h("p", { class: "warn" + (said ? "" : " hidden"), id: "noteSaid" }, said || ""),
    addBox(),
    h("div", { class: "row wrap" }, h("button", { class: "btn small", type: "button", onclick: check }, "Which ones are out of date? Ask the model"), h("span", { class: "muted small" }, "It only marks them. Nothing is changed.")),
    h("div", { class: "card-box" }, h("b", {}, "Your notes"), h("span", { class: "muted small" }, ` ${data.notes.length} in all, ${on} on`),
      ...(data.notes.length ? [...data.notes].reverse().map(row) : [h("div", { class: "muted small" }, "No notes yet.")])));
}

export function init() {}
export async function onShow() {
  try { data = await api("/api/notes"); draw(); } catch (e) { page().replaceChildren(h("h1", {}, "Notes"), h("p", { class: "warn" }, e.message)); }
}
