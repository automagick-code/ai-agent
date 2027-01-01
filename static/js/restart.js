// Restarting on purpose: a quiet panel instead of the red line "The app has stopped", and the page comes back by itself (12-27).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { told } from "./working.js";

export const now = { on: false };                       // app.js looks here: a restart he wanted is no fault
const mine = document.querySelector('meta[name="token"]')?.content || "";

/** why: what stands on the panel. True = it goes on; false = he said no, because a chat is at work. */
export async function restart(why = "Restarting", sure = false) {
  const got = await api("/api/restart", { ask: !sure }).catch((e) => ({ wrong: e.message }));
  if (got.busy) return await ask(`Restart now? This is still going on and would be stopped. A timed job starts again after the restart:\n${got.who.map((r) => `\u2022 ${r.name} (${told(r)})`).join("\n")}`, "Restart") ? restart(why, true) : false;
  now.on = true;
  const text = h("div", { class: "muted small" }, "One moment"), panel = h("div", { class: "restart-panel", role: "status" }, h("div", {}, h("div", { class: "restart-ring" }), h("b", {}, why), text));
  document.body.append(panel);
  const began = Date.now(), wait = () => new Promise((done) => setTimeout(done, 700));
  for (;;) {
    await wait();
    const s = Math.round((Date.now() - began) / 1000);
    text.textContent = s < 90 ? `This page comes back by itself. ${s} s` : "This takes longer than usual. If nothing happens, start Symphony again from its icon.";
    try {
      const page = await (await fetch("/", { cache: "no-store" })).text(), token = page.match(/name="token" content="([^"]*)"/)?.[1];
      if (token && token !== mine) return location.reload();      // the new one answers, not the old one that is still closing
    } catch { /* not up yet */ }
  }
}
