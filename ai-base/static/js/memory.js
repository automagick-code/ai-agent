// Memory page: everything the agent is told to remember, and how old messages are handled.
import { api, h, $ } from "./api.js";

const page = () => document.querySelector("#view-memory .page");

let query = "";

function row(kind, text, index, m) {
  const pinned = m.pins.includes(text), off = m.off.includes(text);
  const line = h("span", { class: off ? "muted" : "" }, text);
  const edit = () => {
    const box = h("input", { class: "role-new", value: text });
    box.onkeydown = (e) => { if (e.key === "Enter") save({ edit: { kind, index, text: box.value } }); if (e.key === "Escape") box.replaceWith(line); };
    line.replaceWith(box);
    box.focus();
  };
  const link = (label, title, onclick) => h("button", { class: "link", type: "button", title, onclick }, label);
  return h("div", { class: "mem-row", "data-text": text.toLowerCase() },
    h("input", { type: "checkbox", title: "Send this to the model", checked: !off, onchange: (e) => save({ toggle: { text, on: e.target.checked } }) }),
    line,
    link(pinned ? "Unpin" : "Pin", "Pinned entries are always sent and never cleaned up", () => save({ pin: { text, on: !pinned } })),
    link("Edit", "Change the wording (Enter saves, Esc cancels)", edit),
    link("✕", "Forget this", () => save({ delete: { kind, index } })));
}

const opened = new Set();      // branches the user has unfolded stay unfolded across redraws

function branch(key, title, count, ...children) {
  const box = h("details", { class: "tree", "data-key": key }, h("summary", {}, title, h("span", { class: "muted" }, ` (${count})`)),
    h("div", { class: "tree-in" }, ...children));
  box.open = opened.has(key);
  box.ontoggle = () => { if (!query) box.open ? opened.add(key) : opened.delete(key); };
  return box;
}

function list(title, help, kind, m) {
  const items = m[kind];
  return branch(kind, title, items.length, h("div", { class: "muted small" }, help),
    items.length ? items.map((text, index) => row(kind, text, index, m)) : h("div", { class: "muted small" }, "Nothing yet."));
}

function toolTree(m) {
  const groups = {};
  m.tools.forEach((text, index) => (groups[text.split(":")[0]] ||= []).push(row("tools", text, index, m)));
  return branch("tools", "How to use tools", m.tools.length, h("div", { class: "muted small" }, "Sent only together with that tool."),
    Object.entries(groups).map(([name, rows]) => branch("tool:" + name, name, rows.length, rows)));
}

function oldTree(m) {
  return branch("old", "Old and replaced", m.old.length, h("div", { class: "muted small" }, "Kept, never sent to the model."),
    m.old.map((e) => h("div", { class: "mem-row", "data-text": e.value.toLowerCase() }, h("span", { class: "muted" }, e.value),
      h("span", { class: "muted small" }, e.status === "superseded" ? "replaced" : "removed"),
      h("button", { class: "link", type: "button", onclick: () => save({ restore: e.id }) }, "Restore"))));
}

const MARK = { done: "✓", active: "▶" };

// One goal: tasks nested under their parents.
function goalTree(goal) {
  const under = (parent) => goal.tasks.filter((t) => t.parent === parent).map((t) => {
    const kids = under(t.id);
    const label = `${MARK[t.status] || "○"} ${t.num}. ${t.title}`;
    const line = h("div", { class: "goal-task gt-" + t.status, "data-text": (label + " " + t.finding).toLowerCase(), title: t.finding }, label);
    return kids.length ? h("div", {}, line, h("div", { class: "tree-in" }, kids)) : line;
  });
  return branch("goal:" + goal.id, goal.title.slice(0, 90), goal.open ? goal.open + " open" : "finished", under(null));
}

async function loadGoals() {
  const spot = page().querySelector("#goalTrees");
  const { goals } = await api("/api/goals");
  spot.replaceChildren(branch("goals", "Goals and tasks", goals.length, goals.map(goalTree)));
  filter();
}

function filter() {
  for (const el of page().querySelectorAll("[data-text]")) el.style.display = el.dataset.text.includes(query) ? "" : "none";
  for (const box of [...page().querySelectorAll("details.tree")].reverse()) {
    const hit = [...box.querySelectorAll("[data-text]")].some((el) => el.style.display !== "none");
    box.open = query ? hit : opened.has(box.dataset.key);
    box.style.display = query && !hit ? "none" : "";
  }
}

function tools(m) {
  const chars = [...m.notes, ...m.lessons, ...m.findings].join("").length;
  const search = h("input", { class: "role-new", placeholder: "Search memory", value: query });
  search.oninput = () => { query = search.value.toLowerCase(); filter(); };
  const button = (label, body) => h("button", { class: "btn small", type: "button", onclick: () => save(body) }, label);
  const preview = !m.preview ? "" : m.preview.length
    ? h("div", {}, h("div", { class: "small" }, `These ${m.preview.length} would be removed (repeats and old entries):`),
      h("ul", { class: "small" }, m.preview.map((t) => h("li", {}, t))), button("Remove them", { cleanup: "apply" }), button("Keep all", {}))
    : h("div", { class: "muted small" }, "Nothing to clean up.");
  return h("div", { class: "card-box" }, search,
    h("div", { class: "muted small" }, `Size: ${chars} characters (about ${Math.ceil(chars / 4)} tokens) stored. Only part is sent each time.`),
    button("Clean up…", { cleanup: "preview" }), preview);
}

async function save(body) {
  try { draw(await api("/api/memory", body)); } catch (e) { draw(null, e.message); }
}

function draw(m, error = "") {
  if (!m) return page().replaceChildren(h("p", { class: "warn" }, error));
  const note = h("input", { class: "role-new", placeholder: 'Add a note, e.g. "my notes live in D:\\Notes"' });
  const slider = h("input", { type: "range", min: "30", max: "95", value: String(m.trim_at) });
  const shown = h("b", {}, m.trim_at + "%");
  slider.oninput = () => { shown.textContent = slider.value + "%"; };
  slider.onchange = () => save({ trim_at: Number(slider.value) });
  const mode = (id, label, help) => h("button", { type: "button", class: "pill" + (m.trim_mode === id ? " selected" : ""),
    title: help, onclick: () => save({ trim_mode: id }) }, label);
  const type = (on, label, help) => h("button", { type: "button", class: "pill" + (m.advanced === on ? " selected" : ""),
    title: help, onclick: () => save({ advanced: on }) }, label);
  page().replaceChildren(h("h1", {}, "Memory"), error ? h("p", { class: "warn" }, error) : "",
    h("p", { class: "muted small" }, "This is everything the model is told beyond your role text. Nothing is hidden: use Preview on the Roles page to see the exact result."),
    h("div", { class: "card-box" }, h("b", {}, "Memory type"),
      h("div", { class: "pill-group" }, type(false, "Standard", "Plain chat history"),
        type(true, "Advanced", "Task list, memory search, and a fresh prompt for every step")),
      h("div", { class: "muted small" }, "Advanced needs at least one tool switched on.")),
    h("div", { class: "card-box" }, h("b", {}, "When the conversation gets long"),
      h("div", { class: "muted small" }, "When the context is this full, older messages are handled automatically. Your first request in a task is always kept."),
      h("div", { class: "row" }, "Act at ", slider, shown, " full"),
      h("div", { class: "pill-group" }, mode("drop", "Drop the oldest", "Just throw away the oldest messages"),
        mode("summarize", "Summarize the oldest", "Ask the model to write short notes first (uses the Compressor role; one extra model call)"))),
    tools(m),
    h("div", { class: "card-box" },
      list("Your preferences", "Always sent.", "preferences", m),
      list("Rules and notes", "Always sent. Tell it \"remember that…\" in the chat.", "notes", m),
      h("div", { class: "row" }, note, h("button", { class: "btn small", type: "button", onclick: () => note.value.trim() && save({ add_note: note.value }) }, "Add note")),
      toolTree(m),
      list("Project facts", "Sent when they match the job.", "findings", m),
      list("Lessons", "Learned from failures and finished tasks. Sent when they match the job.", "lessons", m),
      list("Working notes", "Saved while working. Sent only while their task is open.", "working", m),
      oldTree(m)),
    h("div", { class: "card-box", id: "goalTrees" }));
  loadGoals().catch(() => {});
  filter();
}

export function init() {}
export async function onShow() { try { draw(await api("/api/memory")); } catch (e) { draw(null, e.message); } }
