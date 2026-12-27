// Page "General": updates, starting with Windows, messages.
import { api, h, $ } from "./api.js";
import { showUpdates, hideUpdates } from "./updates.js";
import { st, load, onDraw, groups, row, pills } from "./opts.js";

export function onHide() { hideUpdates(); }

export async function onShow() {
  showUpdates($("updatesBox"));
  await load();
  let begin = await api("/api/autostart").catch(() => null);
  const draw = () => {
    if (!st.data || $("view-settings").classList.contains("hidden")) return;
    const set = async (on) => { try { begin = await api("/api/autostart", { on }); } catch (e) { begin = { ...begin, said: e.message }; } draw(); };
    $("generalBox").replaceChildren(h("h1", {}, "Windows"), h("div", { class: "perm-card" },
      row("Start with Windows", begin?.said || "Without a window. Timed jobs then go on after the PC was restarted.", begin?.can ? pills([[true, "On"], [false, "Off"]], begin.on, set) : h("span", { class: "muted small" }, "Only on Windows"))),
      ...groups(["app", "notice"]));
  };
  onDraw(draw);
  draw();
}
