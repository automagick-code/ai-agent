// Memory page: this chat (goal, what was sent, what was cut), the settings, and every saved memory
// grouped by project and goal. Details of a memory open in a separate box (memory_edit.js).
import { api, h, $ } from "./api.js";
import { drawEditor } from "./memory_edit.js";
import { draw as drawGoal } from "./goalpanel.js";
import { chatId } from "./chat.js";

const page = () => document.querySelector("#view-memory .page");
let query = "";
const opened = new Set(["project:null"]);      // branches the user has unfolded stay unfolded across redraws
const when = (t) => new Date(t).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
let fullText = false;
try { fullText = localStorage.getItem("mem-full") === "1"; } catch { /* private window */ }
const short = (n) => (n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : String(n));

function branch(key, title, count, ...children) {
  const box = h("details", { class: "tree", "data-key": key }, h("summary", {}, title, h("span", { class: "muted" }, ` (${count})`)),
    h("div", { class: "tree-in" }, ...children));
  box.open = opened.has(key);
  box.ontoggle = () => { if (!query) box.open ? opened.add(key) : opened.delete(key); };
  return box;
}

function filter() {
  // "#32" = exactly that number. "32" = that number, or the digits in a text. Several words: all of them, in any order.
  const exact = /^#\d+$/.test(query.trim()) ? query.trim().slice(1) : "";
  const words = query.trim().split(/\s+/).filter(Boolean);
  const fits = (el) => (exact ? el.dataset.id === exact : words.every((w) => el.dataset.text.includes(w)));
  for (const el of page().querySelectorAll("#memTree [data-text]")) el.style.display = fits(el) ? "" : "none";
  const found = page().querySelector("#memFound");
  if (found) {
    const n = [...page().querySelectorAll("#memTree .mem-short")].filter((el) => el.style.display !== "none").length;
    found.textContent = query.trim() ? `${n} found` : "";
  }
  for (const box of [...page().querySelectorAll("#memTree details.tree")].reverse()) {
    const hit = [...box.querySelectorAll("[data-text]")].some((el) => el.style.display !== "none");
    box.open = query ? hit : opened.has(box.dataset.key);
    box.style.display = query && !hit ? "none" : "";
  }
}

// What the model got last, in a box.
async function showSent() {
  let box = document.getElementById("sentDialog");
  if (!box) { box = h("dialog", { id: "sentDialog", class: "seen" }); document.body.append(box); box.onclick = (e) => { if (e.target === box) box.close(); }; }
  let text = "";
  try { text = (await api("/api/lastsent")).text; } catch (e) { text = e.message; }
  box.replaceChildren(h("div", { class: "row", style: "justify-content:space-between" }, h("b", {}, "The last request sent to the model (any chat)"),
    h("button", { class: "link", type: "button", onclick: () => box.close() }, "Close ✕")), h("pre", {}, text));
  box.showModal();
}

async function drawCuts(el) {
  const id = chatId();
  let cuts = [];
  if (id) { try { cuts = (await api("/api/memory/cuts?chat=" + encodeURIComponent(id))).cuts; } catch { /* none */ } }
  el.replaceChildren(h("b", {}, "What was cut"),
    h("div", { class: "muted small" }, "Each time the context got too full, the oldest part of this chat was removed. Newest first."),
    ...(cuts.length ? cuts.map((c) => h("details", { class: "cut-row" },
      h("summary", {}, `${when(c.time)} — about ${short(c.before)} → ${short(c.after)} tokens, ${c.removed.length} messages removed`),
      ...c.removed.map((m) => h("div", { class: "cut-msg" }, h("span", { class: "muted" }, `${m.role} · ${m.chars.toLocaleString()} chars: `), m.text + (m.chars > m.text.length ? "…" : "")))))
      : [h("div", { class: "muted small" }, "Nothing has been cut in this chat.")]));
}

function thisChat() {
  const goal = h("div", {}), cuts = h("div", {});
  const again = () => drawGoal(goal, chatId(), again);
  again();
  drawCuts(cuts);
  return h("div", { class: "card-box" }, h("b", {}, "This chat"), goal,
    h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: showSent }, "What the model got last")), cuts);
}

function tools(m) {
  const search = h("input", { class: "role-new", style: "min-width:300px", placeholder: "Search: words, or a number like #32", value: query });
  search.oninput = () => { query = search.value.toLowerCase(); filter(); };
  const full = h("input", { type: "checkbox", checked: fullText, onchange: (e) => {
    fullText = e.target.checked;
    try { localStorage.setItem("mem-full", fullText ? "1" : "0"); } catch { /* private window */ }
    page().querySelector("#memTree").classList.toggle("full", fullText);
  } });
  const button = (label, body) => h("button", { class: "btn small", type: "button", onclick: () => save(body) }, label);
  const note = h("input", { class: "role-new", placeholder: 'Add a note, e.g. "my notes live in D:\\Notes"' });
  const preview = !m.preview ? "" : m.preview.length
    ? h("div", {}, h("div", { class: "small" }, `${m.preview.length} of your memories. The reason stands behind each. Removed ones stay under the archived items and can be put back:`),
      h("ul", { class: "small" }, m.preview.map((t) => h("li", {}, t))), button("Clean these up", { cleanup: "apply" }), button("Keep all", {}))
    : h("div", { class: "muted small" }, "Checked all of them: nothing to clean up.");
  return h("div", { class: "card-box" }, h("div", { class: "row" }, search, h("span", { id: "memFound", class: "muted small" }),
      h("label", { class: "small", title: "Show every memory in full, so you can read the list without opening each one" }, full, " Full text"),
      button("Clean up…", { cleanup: "preview" })), preview,
    m.said ? h("div", { class: "muted small" }, m.said) : "",
    h("div", { class: "row" }, note, h("button", { class: "btn small", type: "button", onclick: () => note.value.trim() && save({ add_note: note.value }) }, "Add note")));
}

async function save(body) {
  try { draw(await api("/api/memory", body)); } catch (e) { draw(null, e.message); }
}

function draw(m, error = "") {
  if (!m) return page().replaceChildren(h("p", { class: "warn" }, error));
  const slider = h("input", { type: "range", min: "30", max: "95", value: String(m.trim_at) });
  const shown = h("b", {}, m.trim_at + "%");
  slider.oninput = () => { shown.textContent = slider.value + "%"; };
  slider.onchange = () => save({ trim_at: Number(slider.value) });
  const cut = h("input", { type: "range", min: "5", max: "60", value: String(m.trim_keep || 15) });
  const cutShown = h("b", {}, (m.trim_keep || 15) + "%");
  cut.oninput = () => { cutShown.textContent = cut.value + "%"; };
  cut.onchange = () => save({ trim_keep: Number(cut.value) });
  const mode = (id, label, help) => h("button", { type: "button", class: "pill" + (m.trim_mode === id ? " selected" : ""),
    title: help, onclick: () => save({ trim_mode: id }) }, label);
  const type = (on, label, help) => h("button", { type: "button", class: "pill" + (m.advanced === on ? " selected" : ""),
    title: help, onclick: () => save({ advanced: on }) }, label);
  page().replaceChildren(h("h1", {}, "Memory"), error ? h("p", { class: "warn" }, error) : "",
    thisChat(),
    h("div", { class: "card-box" }, h("b", {}, "Memory type"),
      h("div", { class: "pill-group" }, type(false, "Standard", "Plain chat history"),
        type(true, "Advanced", "Task list, memory search, and a fresh prompt for every step")),
      h("div", { class: "muted small" }, "Advanced needs at least one tool switched on.")),
    h("div", { class: "card-box" }, h("b", {}, "When the conversation gets long"),
      h("div", { class: "muted small" }, "When the context is this full, older messages are handled automatically. Your first request in a task is always kept."),
      h("div", { class: "row" }, "Act at ", slider, shown, " full"),
      h("div", { class: "row", title: "One big cut down to this much, so the model re-reads its prompt only once per cut" },
        "Cut down to ", cut, cutShown, " full"),
      h("div", { class: "pill-group" }, mode("drop", "Drop the oldest", "Just throw away the oldest messages"),
        mode("summarize", "Summarize the oldest", "Ask the model to write short notes first (uses the Compressor role; one extra model call)"))),
    tools(m),
    h("div", { class: "card-box" + (fullText ? " full" : ""), id: "memTree" }));
  drawEditor(page().querySelector("#memTree"), branch, filter);
}

export function init() {}
export async function onShow() { try { draw(await api("/api/memory")); } catch (e) { draw(null, e.message); } }
