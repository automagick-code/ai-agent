// Memory page: everything the agent is told to remember, how old messages are handled, and the plan.
import { api, h, $ } from "./api.js";

const page = () => document.querySelector("#view-memory .page");

function list(title, help, kind, items, off) {
  return h("div", { class: "card-box" }, h("b", {}, title), h("div", { class: "muted small" }, help),
    items.length ? items.map((text, index) => h("div", { class: "mem-row" },
      h("input", { type: "checkbox", title: "Send this to the model", checked: !off.includes(text),
        onchange: (e) => save({ toggle: { text, on: e.target.checked } }) }),
      h("span", { class: off.includes(text) ? "muted" : "" }, text),
      h("button", { class: "link", type: "button", title: "Forget this", onclick: () => save({ delete: { kind, index } }) }, "✕")))
      : h("div", { class: "muted small" }, "Nothing yet."));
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
    list("Notes", "Facts you or the agent asked it to remember. Tell it \"remember that…\" in the chat.", "notes", m.notes, m.off),
    h("div", { class: "card-box" }, note, h("button", { class: "btn small", type: "button", onclick: () => note.value.trim() && save({ add_note: note.value }) }, "Add note")),
    list("Lessons", "Learned automatically when a command failed and a similar one then worked.", "lessons", m.lessons, m.off),
    h("div", { class: "card-box" }, h("b", {}, "Current plan"), h("div", { class: "muted small" }, "The agent's own task list for a multi-step job. Edit or clear it."),
      plan, h("button", { class: "btn small", type: "button", onclick: () => save({ plan: plan.value }) }, "Save plan")));
}

export function init() {}
export async function onShow() { try { draw(await api("/api/memory")); } catch (e) { draw(null, e.message); } }
