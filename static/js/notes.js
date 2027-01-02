// THE ONE LIST "NOTES" (core/note_list.py): what he wrote down and what the model learned. Each goes along always, only when it is about something, or only with chosen roles. Page Roles shows those for every project, a project its own (project_know.js).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head, info, toggle } from "./opts.js";

const FROM = { user: "written by you", model: "written by the model", "old memory": "from the old memory" };
const TINT = { look: "Have a look: ", drop: "Can go: ", keep: "Still good: " };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const link = (label, onclick) => h("button", { type: "button", class: "link", onclick }, label);

/** project: a number, or null = the notes for every project. It draws itself. */
export function notesList(project = null) {
  const box = h("div", { class: "notes-list" });
  let data = null, said = "", marks = {}, edit = null;      // edit: the note that is open, {id: "" = a new one, text, way, when, roles, project}; what is half written survives a redraw
  const send = async (body) => { try { data = await api("/api/notes", { ...body, list: project }); said = data.said; draw(); return true; } catch (e) { said = e.message; draw(); return false; } };
  const nameOf = (id) => data.roles.find((r) => r.id === id)?.name || "a role that is gone";

  async function check() {
    said = "The model reads your notes. This takes up to a minute\u2026"; draw();
    try {
      const got = (await api("/api/notes/check", { project })).notes;
      marks = Object.fromEntries(got.map((x) => [x.id, x]));
      said = `${got.filter((x) => x.say !== "keep").length} of ${got.length} may be out of date.`;
    } catch (e) { said = e.message; }
    draw();
  }

  function open(n) {
    edit = n ? { id: n.id, text: n.text, when: n.when, roles: [...n.roles], project: n.project, way: n.when ? "when" : n.roles.length ? "roles" : "always" } : { id: "", text: "", when: "", roles: [], project, way: "always" };
    draw();
    box.querySelector("textarea")?.focus();
  }

  async function keep() {
    const e = edit, { text, project: to } = e, when = e.way === "when" ? e.when.trim() : "", roles = e.way === "roles" ? e.roles : [];
    const wrong = !text.trim() ? "Write something first." : e.way === "when" && !when ? "Say what it is about: a few words." : e.way === "roles" && !roles.length ? "Tick at least one role." : "";
    if (wrong) { said = wrong; return draw(); }
    edit = null;
    if (!await send(e.id ? { change: { id: e.id, text, when, roles, project: to } } : { add: { text, when, roles, project: to } })) { edit = e; draw(); }
  }

  function editor() {
    const e = edit, pick = (label, value, options, onchange) => h("select", { "aria-label": label, onchange: (x) => onchange(x.target.value) }, options.map(([v, t]) => h("option", { value: v, selected: v === value }, t)));
    return h("div", { class: "perm-card pad", onkeydown: (x) => { if (x.key === "Escape") { x.stopPropagation(); edit = null; draw(); } } },
      h("textarea", { class: "note-box", rows: "3", "aria-label": "Text of the note", placeholder: 'For example: "My notes live in D:\\Notes"', oninput: (x) => { e.text = x.target.value; } }, e.text),
      h("div", { class: "row wrap" }, pick("When it goes along", e.way, [["always", "Always"], ["when", "Only when it is about\u2026"], ["roles", "Only for some roles\u2026"]], (v) => { e.way = v; draw(); }),
        pick("Which projects it is for", String(e.project ?? ""), [["", "For all projects"], ...data.projects.map((p) => [String(p.id), "Only for " + p.name])], (v) => { e.project = v ? Number(v) : null; })),
      e.way === "when" ? h("input", { value: e.when, style: "width:100%", "aria-label": "What it is about", placeholder: "Words of such messages, with commas: download a video, yt-dlp", oninput: (x) => { e.when = x.target.value; } }) : "",
      e.way === "roles" ? h("div", { class: "row wrap" }, data.roles.map((r) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: e.roles.includes(r.id), onchange: (x) => { e.roles = x.target.checked ? [...e.roles, r.id] : e.roles.filter((y) => y !== r.id); } }), h("span", {}, r.name)))) : "",
      h("div", { class: "row" }, button("Save", keep, "primary"), button("Cancel", () => { edit = null; draw(); })));
  }

  function row(n) {
    if (edit?.id === n.id) return editor();
    const mark = marks[n.id], about = [FROM[n.by], n.added, n.used ? `went along ${n.used} ${n.used === 1 ? "time" : "times"}` : ""].filter(Boolean).join(", ");
    return h("div", { class: "perm-row" + (n.on || n.waits ? "" : " off") }, h("div", { class: "perm-text" },
      h("div", { class: "note-text" }, n.text), h("div", { class: "muted small" }, n.when ? `Only when it is about: ${n.when}` : n.roles.length ? `Only for: ${n.roles.map(nameOf).join(", ")}` : "Always", info(`Note ${n.id}, ${about}.`)),
      n.old ? h("div", { class: "muted small" }, h("b", {}, "Takes the place of: "), n.old) : "",
      n.weak ? h("div", { class: "warn small" }, `It does not seem to help: in ${n.wrong} of ${n.used} jobs things went wrong all the same.`) : n.idle && !n.waits ? h("div", { class: "muted small" }, "Not used for two months. It can go.") : "",
      mark ? h("div", { class: mark.say === "keep" ? "muted small" : "warn small" }, TINT[mark.say] + mark.why) : ""),
    h("span", { class: "answer-wrap" }, n.waits ? button("Keep", () => send({ change: { id: n.id, keep: true } }), "primary") : "", link("Edit", () => open(n)),
      n.waits ? button("No", () => send({ remove: n.id })) : link("Delete", async () => await ask("Delete this note? It cannot be put back.", "Delete") && send({ remove: n.id })),
      n.waits ? "" : toggle(n.on, (on) => send({ change: { id: n.id, on } }), "On")));
  }

  function draw() {
    const waits = data.notes.filter((n) => n.waits), kept = data.notes.filter((n) => !n.waits), more = edit?.id === "" ? "" : button("New note", () => open(null));
    const help = (project == null ? "These count in every project. " : "Only chats and jobs of this project get them. They go when you delete the project. ") + "Always: at the start of every new chat; a chat that is open may keep the notes it started with. Only when it is about something: below your message, when it has such words. In a chat: \"remember that \u2026\" or \"learn this\".";
    box.replaceChildren(project == null ? head(`Notes (${kept.length})`, more, help) : h("div", { class: "row pad-y" }, h("b", {}, `Notes (${kept.length})`), info(help), more),
      data.broken.length && project == null ? h("p", { class: "warn" }, `The notes file could not be read. It was kept as config\\${data.broken.join(", config\\")}, and a new list was started.`) : "",
      said ? h("p", { class: "warn", role: "status" }, said) : "", edit?.id === "" ? editor() : "",
      waits.length ? h("div", { class: "perm-card" }, h("div", { class: "pad-y" }, h("b", {}, `Shall it keep this? (${waits.length})`)), waits.map(row)) : "",
      h("div", { class: "perm-card" }, kept.length ? kept.map(row) : h("div", { class: "muted small pad-y" }, "None yet.")),
      kept.length > 1 ? h("div", { class: "row wrap pad-y" }, button("Ask the model which are out of date", check), h("span", { class: "muted small" }, "It only marks them.")) : "",
      data.elsewhere ? h("p", { class: "muted small" }, `${data.elsewhere} more belong to one project. They stand there: Jobs, Projects.`) : "");
  }

  api("/api/notes" + (project == null ? "" : `?project=${project}`)).then((got) => { data = got; draw(); }).catch((e) => box.replaceChildren(h("p", { class: "warn" }, e.message)));
  return box;
}
