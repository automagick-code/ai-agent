// Page "General": updates, starting with Windows, messages.
import { api, h, $ } from "./api.js";
import { showUpdates, hideUpdates } from "./updates.js";
import { openStorage, storageLine } from "./storage.js";
import { st, load, onDraw, row, toggle, settingRow } from "./opts.js";

export function onHide() { hideUpdates(); }

export async function onShow() {
  showUpdates($("updatesBox"));
  await load();
  let begin = await api("/api/autostart").catch(() => null);
  const sizes = h("span", { class: "answer-wrap muted small" }, "Counting\u2026"), storageRow = h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Chats, models, copies and logs"), h("div", { class: "muted small" }, "What takes up how much, and deleting chats.")), sizes, h("button", { type: "button", class: "btn small", onclick: () => openStorage(count) }, "Look and delete\u2026"));
  const count = () => storageLine().then((t) => { sizes.textContent = t; }).catch((e) => { sizes.textContent = e.message; });
  count();
  const draw = () => {
    if (!st.data || $("view-settings").classList.contains("hidden")) return;
    const set = async (on) => { try { begin = await api("/api/autostart", { on }); } catch (e) { begin = { ...begin, said: e.message }; } draw(); };
    const mine = st.data.groups.filter((g) => ["app", "notice"].includes(g.id)).flatMap((g) => g.items);
    $("generalBox").replaceChildren(h("h1", {}, "Running and notifications"), h("div", { class: "perm-card" },
      row("Start with Windows", begin?.said || "Without a window. Timed jobs then go on after the PC was restarted.", begin?.can ? toggle(begin.on, set, "Start with Windows") : h("span", { class: "muted small" }, "Only on Windows")), mine.map(settingRow)),
      h("h1", {}, "Storage"), h("div", { class: "perm-card" }, storageRow));
  };
  onDraw(draw);
  draw();
}
