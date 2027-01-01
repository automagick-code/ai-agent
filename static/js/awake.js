// Page Voice, "Keep the headphones awake" (core/stay_awake.py): what it does right now, because it can not be heard, and a try that can.
import { api, h } from "./api.js";

const SAY = { plays: "Right now: it plays, too quiet to hear.", rests: "Right now: it rests, because mouse and keyboard were not used.", off: "Right now: off.", none: "Windows has no sound output right now." };
let clock = 0;
/** One row, made once for the page. */
export function awakeRow(tell) {
  const now = h("div", { class: "muted small", role: "status" });
  const look = async () => { try { now.textContent = SAY[(await api("/api/awake")).state] || ""; } catch { /* the next look */ } };
  clearInterval(clock);
  clock = setInterval(() => { if (now.offsetParent) look(); }, 3000);
  look();
  return h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Does it reach the right headphones?"), now),
    h("button", { type: "button", class: "btn small", onclick: async () => { try { await api("/api/awake", { try: true }); tell("You should hear a hiss for three seconds."); } catch (e) { tell(e.message, true); } } }, "Let me hear it")));
}
