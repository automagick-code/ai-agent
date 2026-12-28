// Page "General": updates, starting with Windows, messages.
import { api, h, $ } from "./api.js";
import { showUpdates, hideUpdates } from "./updates.js";
import { checkCard } from "./check.js";
import { openStorage, storageLine } from "./storage.js";
import { trashTab } from "./tools_lists.js";
import { drawBackup, hideBackup } from "./backup.js";
import { head, st, load, onDraw, row, toggle, settingRow } from "./opts.js";

export function onHide() { hideUpdates(); hideBackup(); }
const KEPT = ["keep.days", "keep.gb", "keep.free", "keep.copy", "keep.files"];      // the switches of Undo stand under Permissions
export function init() {}

export async function onShow() {
  $("updatesHead").replaceChildren(head("Updates", "", "Auto-update: once a day the newest version is fetched while everything goes on, and the next start uses it. Your settings and the old version stay."));
  showUpdates($("updatesBox"));
  await load();
  let begin = await api("/api/autostart").catch(() => null), menu = await api("/api/startmenu").catch(() => null);
  const sizes = h("span", { class: "answer-wrap muted small" }, "Counting\u2026"), storageRow = h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Chats, models, copies and logs"), h("div", { class: "muted small" }, "")), sizes, h("button", { type: "button", class: "btn small", onclick: () => openStorage(count) }, "Look and delete\u2026"));
  const count = () => storageLine().then((t) => { sizes.textContent = t; }).catch((e) => { sizes.textContent = e.message; });
  count();
  const backup = h("div"), note = h("p", { class: "warn hidden", role: "status" }), trash = trashTab((text, bad) => { note.textContent = text; note.className = (bad ? "warn" : "note") + (text ? "" : " hidden"); });      // made once: a switch above must not ask for the list again
  const checkBox = checkCard();
  const draw = () => {
    if (!st.data || $("view-settings").classList.contains("hidden")) return;
    const set = async (on) => { try { begin = await api("/api/autostart", { on }); } catch (e) { begin = { ...begin, said: e.message }; } draw(); };
    const mine = st.data.groups.filter((g) => ["app", "notice"].includes(g.id)).flatMap((g) => g.items);
    $("generalBox").replaceChildren(h("h1", {}, "Running and notifications"), h("div", { class: "perm-card" },
      row("Start with Windows", begin?.said || "Without a window, so timed jobs go on after a restart.", begin?.can ? toggle(begin.on, set, "Start with Windows") : h("span", { class: "muted small" }, "Only on Windows")),
      menu?.can ? row("In the Start menu", menu.said || (menu.on ? `Search "${menu.name}" there; right click, "Pin to Start" or "Pin to taskbar".` : ""), toggle(menu.on, async (on) => { try { menu = await api("/api/startmenu", { on }); } catch (e) { menu = { ...menu, said: e.message }; } draw(); }, "In the Start menu")) : "", mine.map(settingRow)),
      h("h1", {}, "Storage"), h("div", { class: "perm-card" }, storageRow, KEPT.map((id) => settingRow(st.data.groups.find((g) => g.id === "keep").items.find((s) => s.id === id)))), note, ...trash, backup, checkBox);
    drawBackup(backup);
  };
  onDraw(draw);
  draw();
}
