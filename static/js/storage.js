// Page "Storage": what takes up how much, and deleting chats (core/storage.py). Nothing is deleted without a second click.
import { api, h } from "./api.js";
import { info } from "./opts.js";
import { reload } from "./chat.js";

let busy = false, filter = "", page = null, d = null, picked = new Set(), sure = "", said = "";
const TEST = /\b(?:test|testing|try|trial|dummy|asdf|hello|hi|hey)\b|^(?:new chat|test\d*)$/i;
const size = (n) => (n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : n > 1e6 ? (n / 1e6).toFixed(0) + " MB" : Math.ceil(n / 1e3) + " KB");
const whole = (c) => c.talk + c.steps + c.thinking + c.plan + (c.pictures || 0);
const day = (s) => (s ? new Date(s * 1000).toLocaleDateString([], { year: "numeric", month: "short", day: "numeric" }) : "no date");

/** In a window of its own over the page. done: what to do when it is closed. */
export function openStorage(done = () => {}) {
  const box = h("div", { class: "page" }), dialog = h("dialog", { class: "dialog storage-window", "aria-label": "Storage" }, h("div", { class: "row window-head" }, h("h1", {}, "Storage"), h("button", { type: "button", class: "btn small", onclick: () => dialog.close() }, "Close")), h("div", { class: "scroll" }, box));
  dialog.addEventListener("close", () => { dialog.remove(); done(); });
  document.body.append(dialog);
  dialog.showModal();
  showStorage(box);
}
export async function storageLine() {
  d = await api("/api/storage");
  if (!d.at || Date.now() / 1000 - d.at > 86400) fresh().catch(() => {});
  const of = (id) => d.kinds.find((k) => k.id === id)?.size || 0, chats = d.chats.reduce((n, c) => n + whole(c), 0);
  return `Models ${size(of("models"))} \u00b7 ${d.chats.length} chats ${size(chats)} \u00b7 the rest ${size(d.kinds.reduce((n, k) => n + (k.id === "models" ? 0 : k.size), 0))}`;
}

export async function showStorage(where) {
  page = where; sure = said = ""; picked = new Set();
  if (!d) page.replaceChildren(h("p", { class: "muted small" }, "Counting\u2026"));
  try { d = await api("/api/storage"); draw(); await fresh(); } catch (e) { said = e.message; }
  draw();
}
/** What was counted last time stands there at once; then it is counted anew behind it. */
async function fresh() { busy = true; draw(); try { d = await api("/api/storage?fresh=1"); } finally { busy = false; } }
const send = async (body, text) => {
  try { d = await api("/api/storage", body); said = text(d.gone); picked = new Set(); await reload(); } catch (e) { said = e.message; }
  sure = "";
  draw();
};

/** The first click asks, the second does it. */
const button = (id, label, act, off = false) => h("button", { type: "button", class: "btn small" + (sure === id ? " danger" : ""), disabled: off, onclick: () => { if (sure === id) act(); else { sure = id; draw(); } } }, sure === id ? "Really? It is gone for good" : label);

function draw() {
  if (!page || !d) return page?.replaceChildren(h("p", { class: "warn" }, said));
  const most = Math.max(1, ...d.kinds.map((k) => k.size)), all = d.chats.reduce((n, c) => n + whole(c), 0), sum = (key) => size(d.chats.reduce((n, c) => n + (c[key] || 0), 0));
  const bar = (k) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, k.name), info(k.about), h("div", { class: "meter" }, h("i", { style: `width:${Math.max(.5, k.size / most * 100)}%` }))), h("span", { class: "answer-wrap" }, h("b", {}, size(k.size)), k.can ? button(k.id, "Clear", () => send({ tidy: k.id }, () => "Cleared.")) : ""));
  const days = h("input", { type: "number", min: 1, value: 30, "aria-label": "Days" });
  const chat = (c) => h("label", { class: "perm-row small" }, h("span", { class: "perm-text" }, h("input", { type: "checkbox", checked: picked.has(c.id), onchange: (e) => { if (e.target.checked) picked.add(c.id); else picked.delete(c.id); sure = ""; draw(); } }), ` ${c.title}`), h("span", { class: "muted" }, `${day(c.at)} \u00b7 ${size(whole(c))}`));
  const shown = d.chats.filter((c) => c.title.toLowerCase().includes(filter.toLowerCase())), rows = h("div", {}, shown.map(chat));
  const find = h("input", { value: filter, placeholder: "Only titles with\u2026", "aria-label": "Filter the chats by title", oninput: (e) => { filter = e.target.value; rows.replaceChildren(...d.chats.filter((c) => c.title.toLowerCase().includes(filter.toLowerCase())).map(chat)); } });
  const top = page.parentElement.scrollTop, n = picked.size, ids = [...picked];
  page.replaceChildren(h("p", { class: "note" + (said ? "" : " hidden"), role: "status" }, said),
    h("div", { class: "row" }, h("h1", {}, "What takes up how much"), h("span", { class: "muted small" }, busy ? "Counting anew\u2026" : d.at ? `Counted ${new Date(d.at * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}` : "")), h("div", { class: "perm-card" }, d.kinds.map(bar)),
    h("h1", {}, `Chats (${d.chats.length}, ${size(all)})`),
    h("div", { class: "perm-card" }, h("div", { class: "muted small pad-y" }, `Kept for each chat: the talk itself (${sum("talk")}), every tool step with its result (${sum("steps")}), what the model thought (${sum("thinking")}), the plan (${sum("plan")}), the pictures you put in (${sum("pictures")}).`),
      h("div", { class: "row wrap pad-y" }, button("chats", n ? `Delete ${n} chat${n > 1 ? "s" : ""}` : "Delete the chosen chats", () => send({ chats: ids }, (g) => `${g} deleted.`), !n), button("think", "Only their thinking", () => send({ chats: ids, only: "thinking" }, () => "The thinking is gone, the talk stays."), !n), button("steps", "Only their tool steps", () => send({ chats: ids, only: "steps" }, () => "The tool steps are gone, the talk stays."), !n),
        h("button", { type: "button", class: "link", onclick: () => { picked = new Set(n === d.chats.length ? [] : d.chats.map((c) => c.id)); draw(); } }, n === d.chats.length ? "None" : "All")),
      h("div", { class: "row wrap pad-y" }, h("span", { class: "small" }, "Older than"), days, h("span", { class: "small" }, "days:"), h("button", { type: "button", class: "btn small", onclick: () => { const t = Date.now() / 1000 - (Number(days.value) || 30) * 86400; picked = new Set(d.chats.filter((c) => c.at < t).map((c) => c.id)); said = `${picked.size} chosen.`; draw(); } }, "Choose them")),
      h("div", { class: "row wrap pad-y" }, find, h("button", { type: "button", class: "btn small", onclick: () => { picked = new Set(d.chats.filter((c) => c.title.toLowerCase().includes(filter.toLowerCase())).map((c) => c.id)); draw(); } }, "Choose these"), h("button", { type: "button", class: "btn small", title: "Chats whose title looks like a test. Look over them before you delete", onclick: () => { picked = new Set(d.chats.filter((c) => TEST.test(c.title)).map((c) => c.id)); said = `${picked.size} look like tests. They are ticked, nothing is deleted yet.`; draw(); } }, "Choose what looks like a test")), rows));
  page.parentElement.scrollTop = top;
}
