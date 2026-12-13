// Memory page: everything the agent is told to remember, how old messages are handled, and the plan.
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

function list(title, help, kind, m) {
  const items = m[kind];
  return h("div", { class: "card-box" }, h("b", {}, `${title} (${items.length})`), h("div", { class: "muted small" }, help),
    items.length ? items.map((text, index) => row(kind, text, index, m)) : h("div", { class: "muted small" }, "Nothing yet."));
}

function filter() {
  for (const el of page().querySelectorAll("[data-text]")) el.style.display = el.dataset.text.includes(query) ? "" : "none";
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
  const plan = h("textarea", { class: "prompt-box", rows: "5" });
  plan.value = m.plan;
  const slider = h("input", { type: "range", min: "30", max: "95", value: String(m.trim_at) });
  const shown = h("b", {}, m.trim_at + "%");
  slider.oninput = () => { shown.textContent = slider.value + "%"; };
  slider.onchange = () => save({ trim_at: Number(slider.value) });
  const mode = (id, label, help) => h("button", { type: "button", class: "pill" + (m.trim_mode === id ? " selected" : ""),
    title: help, onclick: () => save({ trim_mode: id }) }, label);
  page().replaceChildren(h("h1", {}, "Memory"), error ? h("p", { class: "warn" }, error) : "",
    h("p", { class: "muted small" }, "This is everything the model is told beyond your role text. Nothing is hidden: use Preview on the Roles page to see the exact result."),
    h("div", { class: "card-box" }, h("b", {}, "Memory type"),
      h("div", { class: "pill-group" }, h("button", { type: "button", class: "pill selected" }, "Standard"),
        h("button", { type: "button", class: "pill", disabled: true, title: "Needs the memory system connected" }, "Advanced (not connected yet)"))),
    h("div", { class: "card-box" }, h("b", {}, "When the conversation gets long"),
      h("div", { class: "muted small" }, "When the context is this full, older messages are handled automatically. Your first request in a task is always kept."),
      h("div", { class: "row" }, "Act at ", slider, shown, " full"),
      h("div", { class: "pill-group" }, mode("drop", "Drop the oldest", "Just throw away the oldest messages"),
        mode("summarize", "Summarize the oldest", "Ask the model to write short notes first (uses the Compressor role; one extra model call)"))),
    tools(m),
    list("Notes and rules", "Facts you or the agent asked it to remember. Always sent. Tell it \"remember that…\" in the chat.", "notes", m),
    h("div", { class: "card-box" }, note, h("button", { class: "btn small", type: "button", onclick: () => note.value.trim() && save({ add_note: note.value }) }, "Add note")),
    list("Lessons", "Learned automatically when a command failed and a similar one then worked. Sent when they match the job.", "lessons", m),
    list("Findings", "Results of finished tasks. Sent when they match the job.", "findings", m),
    h("div", { class: "card-box" }, h("b", {}, "Current plan"), h("div", { class: "muted small" }, "The agent's own task list for a multi-step job. Edit or clear it."),
      plan, h("button", { class: "btn small", type: "button", onclick: () => save({ plan: plan.value }) }, "Save plan")));
  filter();
}

export function init() {}
export async function onShow() { try { draw(await api("/api/memory")); } catch (e) { draw(null, e.message); } }
