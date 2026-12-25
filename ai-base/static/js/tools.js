// Tools page: every switch of the tool system, the tools and their cards, your list, the trash, the project sheets.
// The switches come from the server (core/options.py), so a new one there shows up here by itself.
import { api, h } from "./api.js";
import { openCard, addForm } from "./tools_card.js";
import { learnedRows, programList } from "./tools_learned.js";
import { listTab, trashTab, projectTab } from "./tools_lists.js";
import { benchTab } from "./tools_bench.js";
import { mcpTab, forgetMcp } from "./tools_mcp.js";

const TABS = [["rules", "Permissions"], ["tools", "Tools"], ["mcp", "MCP"], ["settings", "Settings"], ["list", "My list"], ["trash", "Trash"], ["projects", "Project sheets"], ["bench", "Bench"]];
const GROUPS = [["read", "Reading and searching"], ["change", "Changing files"], ["delete", "Deleting"], ["run", "Commands and programs"], ["web", "Web"]];
const MODES = [["allow", "On"], ["ask", "Ask"], ["off", "Off"]];
let tab = "rules", data = null, old = null, said = "", bad = false, cmds = null;

export function init() {}

export async function onShow() {
  forgetMcp();
  cmds = null;
  if (!data) said = "Loading…";
  draw();                                             // what was there last time stands there at once
  try { [data, old] = await Promise.all([api("/api/tools"), api("/api/agent/options")]); said = ""; bad = false; } catch (e) { said = e.message; bad = true; }
  draw();
}

const page = () => document.querySelector("#view-tools .page");
export const tell = (text, wrong = false) => { said = text; bad = wrong; draw(); };
/** One save after the other: the answers then come back in the order of the clicks, and the page never shows an older one. */
let line = Promise.resolve();
const inTurn = (work) => (line = line.then(work, work));
const save = (set) => inTurn(async () => {
  try { data = await api("/api/tools", { set }); said = ""; bad = false; } catch (e) { said = e.message; bad = true; }
  draw();
});
const saveOld = (body) => inTurn(async () => {
  try { old = await api("/api/agent/options", body); data = await api("/api/tools"); said = ""; bad = false; } catch (e) { said = e.message; bad = true; }
  draw();
});

export function pills(options, value, pick) {
  return h("div", { class: "pill-group" }, options.map(([id, label]) => h("button", {
    type: "button", class: "pill" + (id === value ? " selected" : ""), "aria-pressed": String(id === value), onclick: (e) => {
      for (const b of e.currentTarget.parentElement.children) { b.classList.toggle("selected", b === e.currentTarget); b.setAttribute("aria-pressed", String(b === e.currentTarget)); }     // lights up at once; the answer draws the real state
      pick(id);
    } }, label)));
}

const row = (title, help, control) => h("div", { class: "perm-row" },
  h("div", { class: "perm-text" }, h("b", {}, title), h("div", { class: "muted small" }, help)), control);

function answer(cell, label = "") {
  const box = h("select", { class: "answer a-" + cell.value, "aria-label": label, title: cell.value === cell.default ? "This is the default" : "Changed. Default: " + name(cell.default) });
  box.append(...data.answers.map(([id, text]) => h("option", { value: id, selected: id === cell.value }, text)));
  box.onchange = () => save({ [cell.id]: box.value });
  return h("span", { class: "answer-wrap" }, box, cell.value !== cell.default ? reset(cell.id) : "");
}
const name = (id) => (data.answers.find((a) => a[0] === id) || [id, id])[1];
const reset = (id) => h("button", { type: "button", class: "link undo-dot", title: "Back to the default", "aria-label": "Back to the default", onclick: () => save({ [id]: null }) }, "↺");

function setAll(ids) {
  const box = h("select", { class: "answer set-all", "aria-label": "Set all in this table" }, h("option", { value: "" }, "Set all to…"),
    data.answers.map(([id, text]) => h("option", { value: id }, text)), h("option", { value: "default" }, "Defaults"));
  box.onchange = () => box.value && save(Object.fromEntries(ids.map((id) => [id, box.value === "default" ? null : box.value])));
  return box;
}

/** Looked for only when it is opened: that takes seconds. */
function importantList() {
  const list = h("div", { class: "muted small" }, "Looking...");
  const box = h("details", {}, h("summary", {}, "Found by the app. Set how under Settings."), list);
  box.ontoggle = async () => {
    if (!box.open) return;
    try {
      const { important } = await api("/api/tools/important");
      list.replaceChildren(...(important.length ? important.map((x) => h("div", { class: "mem-row small" }, h("span", {}, x.path), h("span", { class: "muted" }, x.why))) : ["None found."]));
    } catch (e) { list.textContent = e.message; }
  };
  return box;
}

// ---------- Permissions ----------
function rulesTab() {
  const legend = h("p", { class: "muted small" }, h("b", {}, "Yes"), ": runs, copies are kept. ", h("b", {}, "Think twice"), ": it is told why this is special and must give a reason; nobody has to click. ",
    h("b", {}, "Ask me"), ": a card in the chat. ", h("b", {}, "Put on my list"), ": it carries on with other work, you decide later. ", h("b", {}, "No"), ": refused, with the reason.");
  const cells = data.places.flatMap((p) => p.cells.map((c) => c.id));
  const table = h("div", { class: "place-table" },
    h("div", { class: "muted small" }, ""), ["Read", "Change", "Delete"].map((x) => h("div", { class: "muted small" }, x)),
    data.places.map((p) => [h("div", { class: "perm-text" }, h("b", {}, p.label), h("div", { class: "muted small" }, p.help)),
      ...p.cells.map((c, i) => h("div", {}, answer(c, `${p.label}: ${["read", "change", "delete"][i]}`)))]).flat());
  const mix = h("p", { class: "muted small" }, h("b", {}, "When several rules fit, the strictest one wins"), ", also between this page and a tool's own switch. A folder you opened counts as \"Your opened folders\", even inside AppData or Program Files. "
    + "Important files, keys and Windows' own files keep their own row there. Opening a folder does not switch on an action that is set to No.");
  return [legend, mix, tryBox(),
    head("Whole groups", ""), h("div", { class: "perm-card" }, GROUPS.map(([id, title]) => row(title, "", pills(MODES, old.permissions[id], (v) => saveOld({ permissions: { [id]: v } }))))),
    head("What it may do", setAll(data.acts.map((a) => a.id))), h("div", { class: "perm-card" }, data.acts.map((a) => row(a.label, a.help, answer(a, a.label)))),
    head("Files, by where they are", setAll(cells)), h("div", { class: "perm-card" }, table),
    h("p", { class: "muted small" }, "The app reads commands and the scripts they start to see what they do. That catches mistakes, not every trick."),
    head("Your opened folders", ""), folders(),
    head("Important files", ""), h("div", { class: "perm-card" }, importantList())];
}
function tryBox() {
  const text = h("input", { class: "try-text", placeholder: "Try it: type a command or a full path. Nothing is run.", "aria-label": "Try a command or path" }), out = h("div", { class: "small" });
  const go = async () => {
    try {
      const r = await api("/api/tools/try", { text: text.value });
      out.replaceChildren(h("b", {}, r.answer || r.kind), r.ways ? `  read: ${r.ways.read} · change: ${r.ways.change} · delete: ${r.ways.delete}` : `  (would run in ${r.shell})`,
        ...r.why.map((w) => h("div", { class: "muted" }, w)), ...(r.lines || []).map((l) => h("div", { class: "muted" }, "↳ " + l)));
    } catch (e) { out.replaceChildren(e.message); }
  };
  text.onkeydown = (e) => { if (e.key === "Enter") go(); };
  return h("div", { class: "perm-card" }, h("div", { class: "row" }, text, h("button", { type: "button", class: "btn small", onclick: go }, "What would happen?")), out);
}
const head = (title, extra) => h("div", { class: "page-head tools-head" }, h("h1", {}, title), extra);

function folders() {
  const add = async () => {
    try {
      const { path } = await api("/api/pick-folder", {});
      if (path) saveOld({ folders: [...old.folders, path] });
    } catch (e) {
      if (e.message.startsWith("Folder selection was cancelled")) return;
      const typed = prompt("Folder (full path)");     // only used when the picker is not available
      if (typed) saveOld({ folders: [...old.folders, typed] });
    }
  };
  return h("div", { class: "perm-card" }, old.folders.map((f, i) => h("div", { class: "mem-row" }, h("span", {}, f, i === 0 ? " (starts here)" : ""),
    old.folders.length > 1 ? h("button", { class: "link", type: "button", title: "Remove", onclick: () => saveOld({ folders: old.folders.filter((x) => x !== f) }) }, "✕") : "")),
    h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: add }, "＋ Add folder…")));
}

// ---------- Project commands: what the app runs itself, by name (tests, reset, ...) ----------
function projectCommands() {
  const intro = h("div", { class: "muted small" }, "Commands the app runs itself, by name, so the model never has to type them. The app finds the test command "
    + "and a reset_project.py by itself; add your own (a name and the exact command, run in the project folder).");
  if (!cmds) {                                         // the app looks through every project's folder for this, so only when it is opened
    const wait = h("span", { class: "muted small" });
    return [intro, h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: async () => {
      wait.textContent = "Looking through the project folders…";
      try { cmds = (await api("/api/project-commands")).projects; draw(); } catch (e) { wait.textContent = e.message; }
    } }, "Show them"), wait)];
  }
  const setCmd = async (folder, name, command) => {
    try { cmds = (await api("/api/project-commands", { folder, name, command })).projects; said = ""; bad = false; } catch (e) { said = e.message; bad = true; }
    draw();
  };
  return [intro, ...cmds.map((p) => {
    const name = h("input", { type: "text", placeholder: "name, e.g. build", class: "small" });
    const command = h("input", { type: "text", placeholder: "the exact command", class: "small", style: "flex:1" });
    return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, p.project), h("div", { class: "muted small" }, p.folder),
      ...p.commands.map((c) => h("div", { class: "small" }, h("b", {}, c.name + ": "), h("code", {}, c.command), h("span", { class: "muted" }, "  " + c.from),
        c.from === "set by the user" ? h("button", { class: "link", type: "button", title: "Remove", onclick: () => setCmd(p.folder, c.name, "") }, " ✕") : "")),
      h("div", { class: "row" }, name, command, h("button", { class: "btn small", type: "button", onclick: () => setCmd(p.folder, name.value, command.value) }, "Add"))));
  })];
}

// ---------- Tools ----------
function toolsTab() {
  const state = [["on", "On"], ["ask", "Ask"], ["off", "Off"]];
  const one = (t) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, t.name), h("span", { class: "muted small" }, t.calls ? `  works ${t.works}% of the last ${t.calls}` : "", t.name === "code" ? "  part of Coding help above" + (old.coding_help === "off" ? ": off now" : "") : ""),
    h("div", { class: "muted small clamp", title: t.about }, t.about),
    t.cards.length ? h("div", { class: "row card-links" }, t.cards.map((c) => h("button", { type: "button", class: "btn small", onclick: () => openCard(c.id, onShow) },
      `Card v${c.version} · ${c.where}` + (c.status === "trial" ? ` · on trial ${c.good}/${c.good + c.bad}` : "")))) : ""),
  pills(state, t.state, (v) => save({ ["tool." + t.name]: v })));
  const own = data.tools.filter((t) => t.kind !== "built in");
  return [h("p", { class: "muted small" }, "Off = not in the prompt at all. A card holds what is known about a tool: rules, corrections, settings. Open it to see every version and go back to an older one."),
    head("Extra help", ""), h("div", { class: "perm-card" },
      row("Coding help", "Instructions for code work, plus the tool called code (below). Auto: the tool is there, the instructions only come along when the work is code. Off: both are off.", pills([["auto", "Auto"], ["on", "Always"], ["off", "Off"]], old.coding_help, (v) => saveOld({ coding_help: v }))),
      row("Run the tests after changes", "Only where a project already has Python tests: runs them before and after the model changes code, and what it broke it has to fix. It makes no tests itself.", pills([[true, "On"], [false, "Off"]], old.check_edits, (v) => saveOld({ check_edits: v })))),
    head("Project commands", ""), h("div", { class: "perm-card" }, projectCommands()),
    head(`What it learned (${data.learned.length})`, ""), h("div", { class: "perm-card" }, learnedRows(data.learned, draw, onShow, tell), data.programs.length ? programList(data.programs, onShow) : ""),
    head(`Made by the agent (${own.length})`, ""), h("div", { class: "perm-card" }, own.length ? own.map(one) : h("div", { class: "muted small" }, "No recipes or scripts yet.")),
    head("Built in", ""), h("div", { class: "perm-card" }, data.tools.filter((t) => t.kind === "built in").map(one)),
    head("Add to a card yourself", ""), h("div", { class: "perm-card" }, addForm(data.tools, async (body) => {
      try { const out = await api("/api/tools/add", body); data = await api("/api/tools"); tell(out.said); } catch (e) { tell(e.message, true); }
    }))];
}

// ---------- Settings ----------
function control(s) {
  if (s.type === "switch") return pills([[true, "On"], [false, "Off"]], s.value, (v) => save({ [s.id]: v }));
  if (s.type === "choice") return pills(s.choices, s.value, (v) => save({ [s.id]: v }));
  const box = s.type === "lines" ? h("textarea", { rows: Math.min(Math.max(String(s.value).split("\n").length, 2), 10), "aria-label": s.label })
    : h("input", { type: s.type === "number" ? "number" : s.secret ? "password" : "text", autocomplete: "off", min: s.min, max: s.max, step: "any", "aria-label": s.label });
  box.value = s.value;
  box.onchange = () => save({ [s.id]: box.value });
  const pick = (what) => h("button", { type: "button", class: "btn small", onclick: async () => {
    try { const { path } = await api(`/api/pick-${what}`, {}); if (path) save({ [s.id]: [box.value.trim(), path].filter(Boolean).join("\n") }); } catch (e) { if (!/cancelled/.test(e.message)) tell(e.message, true); }
  } }, `＋ ${what === "file" ? "File" : "Folder"}…`);
  return h("span", { class: "answer-wrap" + (s.type === "lines" ? " wide" : "") }, box, ...(s.pick || []).map(pick), s.unit ? h("span", { class: "muted small" }, s.unit) : "");
}
function settingsTab() {
  return data.groups.map((g) => [head(g.title, h("button", { type: "button", class: "link", onclick: () => save(Object.fromEntries(g.items.map((s) => [s.id, null]))) }, "Defaults")),
    h("div", { class: "perm-card" }, g.items.map((s) => row(s.label, s.help, h("span", { class: "answer-wrap" }, control(s), s.value !== s.default ? reset(s.id) : ""))))]).flat();
}

// ---------- the page ----------
function draw() {
  const box = document.querySelector("#view-tools"), top = box?.scrollTop || 0;
  const note = h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden") }, said);
  if (!data || !old) return page().replaceChildren(note);
  const open = data.held.items.filter((x) => x.state === "open").length;
  const tabs = h("div", { class: "pill-group tools-tabs" }, TABS.map(([id, label]) => h("button", { type: "button", class: "pill" + (id === tab ? " selected" : ""),
    onclick: () => { const changed = tab !== id; tab = id; said = ""; draw(); if (changed) box.scrollTop = 0; } }, id === "list" && open ? `${label} (${open})` : label)));
  const body = { rules: rulesTab, tools: toolsTab, settings: settingsTab, list: () => listTab(data.held, (held) => { data.held = held; draw(); }, tell),
    trash: () => trashTab(tell), projects: () => projectTab(tell), bench: () => benchTab(draw, tell), mcp: () => mcpTab(draw, tell, pills) }[tab]();
  page().replaceChildren(tabs, note, ...[body].flat());
  box.scrollTop = top;
}
