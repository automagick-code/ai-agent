// The search over the chat list: what he or the model said, in every chat ever, also those that left the list (core/old_chats.py).
import { api, h, $ } from "./api.js";

/** open(hit): goes to that chat, fetches it back first when it is an old one. */
export function chatSearch(open) {
  const box = $("chatFind"), out = $("chatHits");
  let timer = null, last = "";
  const close = () => { box.value = last = ""; out.classList.add("hidden"); out.replaceChildren(); };
  const look = async () => {
    const q = last = box.value.trim();
    if (q.length < 2) { out.classList.add("hidden"); return; }
    let hits = [];
    try { hits = (await api(`/api/chats/find?q=${encodeURIComponent(q)}`)).hits; } catch { return; }
    if (q !== last) return;                                    // he typed on
    out.classList.remove("hidden");
    out.replaceChildren(...(hits.length ? hits.map((x) => h("button", { type: "button", class: "chat-hit", title: x.text, onclick: async () => { try { await open(x); close(); } catch (e) { out.prepend(h("div", { class: "warn small" }, e.message)); } } },
      h("b", {}, x.title || "a chat"), h("span", { class: "muted" }, ` ${x.at ? new Date(x.at).toLocaleDateString([], { month: "short", day: "numeric" }) : ""}`), h("div", { class: "muted" }, `${x.who === "user" ? "You" : "Model"}: ${x.text}`))) : [h("div", { class: "muted small" }, "Nothing like that was said.")]));
  };
  box.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(look, 250); });
  box.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
}
