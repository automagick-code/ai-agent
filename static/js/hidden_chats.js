// "Hidden chats" under the chat list (his word 12-31 22:21: "I'm probably going to keep a lot of chats open"): those he hid, and those that left the list because it was full. A click brings one back (core/old_chats.py).
import { api, h, $ } from "./api.js";
import { ask } from "./dialog.js";

let rows = [], find = "", open = () => {}, many = 40;
/** back(id): into the list again, and shown. */
export function start(back) { open = back; look(); $("hiddenChats").ontoggle = () => { if ($("hiddenChats").open) look(); }; }
export async function look() {
  try { rows = (await api("/api/chats/old")).chats; } catch { return; }
  draw();
}

const day = (ms) => new Date(ms).toLocaleDateString([], { month: "short", day: "numeric" });
function draw() {
  const box = $("hiddenChats"), list = h("div", { class: "hidden-list" });
  box.classList.toggle("hidden", !rows.length);
  const fill = () => {
    const hit = rows.filter((r) => r.title.toLowerCase().includes(find));
    list.replaceChildren(...hit.slice(0, many).map((r) => h("div", { class: "chat-item" }, h("button", { class: "title", title: `${r.title}\n${r.n} messages. Click: back into the list`, onclick: () => open(r.id).catch((e) => list.prepend(h("div", { class: "warn small" }, e.message))) }, r.title), h("span", { class: "muted small" }, day(r.at)),
      h("button", { class: "del", title: "Delete for good", "aria-label": `Delete ${r.title}`, onclick: async () => { if (await ask(`Delete the hidden chat "${r.title}" for good?`, "Delete")) { await api("/api/chats/old", { forget: r.id }).catch(() => {}); look(); } } }, "\u2715"))),
      hit.length > many ? h("button", { type: "button", class: "link small", onclick: () => { many += 100; fill(); } }, `Show ${hit.length - many} more`) : "");
  };
  box.replaceChildren(h("summary", {}, `Hidden chats (${rows.length})`), rows.length > 8 ? h("input", { type: "search", class: "chat-find", placeholder: "Find by name", "aria-label": "Find a hidden chat", value: find, oninput: (e) => { find = e.target.value.toLowerCase(); fill(); } }) : "", list);
  fill();
}
