// Everything he can say (core/said_help.py): as a window, by "voice commands help" or from the menu of the voice button, and as a part of the page Voice, with a search.
import { api, h } from "./api.js";

const WHERE = { agent: "only in Symphony", cursor: "only in other programs" };
let dialog = null;

function table(d) {
  return d.groups.map((g) => h("div", { class: "vc-group" }, h("b", {}, g.name), h("table", { class: "small" }, h("tbody", {}, g.rows.map((r) => h("tr", {}, h("td", {}, r.say.flatMap((s, n) => [n ? h("span", { class: "muted" }, " or ") : "", h("span", { class: "vc-say" }, `\u201c${s}\u201d`)])), h("td", {}, r.what, r.where ? h("span", { class: "muted" }, ` (${WHERE[r.where]})`) : "")))))));
}

/** The list with a search box above it. of: the word it begins with. */
export function list(of = "") {
  const box = h("div", {}), note = h("p", { class: "muted small", role: "status" });
  let mine = 0;
  const load = async () => {
    const turn = ++mine;
    try {
      const d = await api("/api/voice/commands?of=" + encodeURIComponent(find.value.trim()));
      if (turn !== mine) return;
      note.textContent = d.none ? `Nothing about \u201c${d.none}\u201d, so here is all of it.` : `Say it by itself, with a short pause before and after. ${d.wake === "hey agent" ? "" : `Your wake words: \u201c${d.wake}\u201d.`}`;
      box.replaceChildren(...table(d));
    } catch (e) { note.textContent = e.message; }
  };
  const find = h("input", { type: "search", class: "act-find", value: of, placeholder: "Search: delete, cursor, read \u2026", "aria-label": "Search the voice commands", oninput: load });
  load();
  return h("div", { class: "voice-commands" }, find, note, box);
}

export function hide() { dialog?.close(); }
export function show(of = "") {
  hide();
  const box = h("dialog", { class: "dialog storage-window beside", "aria-label": "Voice commands", onkeydown: (e) => { if (e.key === "Escape") box.close(); } }, h("div", { class: "row window-head" }, h("h1", {}, "Voice commands"), h("button", { type: "button", class: "btn small", onclick: () => box.close() }, "Close")), h("div", { class: "scroll" }, h("div", { class: "page" }, list(of))));
  box.addEventListener("close", () => { box.remove(); if (dialog === box) dialog = null; });
  document.body.append(box);
  box.show();
  dialog = box;
}
