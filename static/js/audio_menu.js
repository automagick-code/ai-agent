// One button for the voice beside the message box (his word 12-27 21:22: five buttons took up half of the row and pushed the model name to the left).
// The button is the way he used last: headphones (talk without the mouse) or microphone (click, speak, click). Resting on it, or a right click, shows the rest: the other way, and where his words go.
import { h, $ } from "./api.js";
import { fit } from "./on_screen.js";
import * as commands from "./voice_help.js";

const svg = (inner) => { const s = document.createElement("span"); s.className = "au-icon"; s.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`; return s; };
const ICON = { talk: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>', mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1 .9-1 1.7M12 17v.01"/>', agent: '<path d="M4 5h16v11H9l-5 4z"/>', cursor: '<path d="M9 4h6M9 20h6M12 4v16"/>', pin: '<path d="M9 3h6l-1 7 4 4H6l4-4zM12 14v7"/>' };
let shown = "";                                        // what the menu shows now: drawn anew only when that changes
let way = "talk", now = { state: "off", place: "agent", pinned: "" }, does = null, timer = null, menu = null;
try { way = localStorage.getItem("audioWay") === "mic" ? "mic" : "talk"; } catch { /* usual */ }

/** what: { on(), start(), stop(), place(id), pin(yes) }, all of talk.js. */
export function init(what) {
  does = what;
  const box = $("audio");
  menu = h("div", { class: "au-menu hidden", role: "menu", "aria-label": "Voice" });
  box.append(menu);
  const show = (yes, wait) => { clearTimeout(timer); timer = setTimeout(() => { if (yes) draw(); menu.classList.toggle("hidden", !yes); if (yes) fit(menu); }, wait); };
  box.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") show(true, 250); });
  box.addEventListener("pointerleave", () => show(false, 350));
  box.addEventListener("contextmenu", (e) => { e.preventDefault(); show(menu.classList.contains("hidden"), 0); });
  box.addEventListener("keydown", (e) => { if (e.key === "ArrowUp") { e.preventDefault(); show(true, 0); setTimeout(() => menu.querySelector("button")?.focus(), 30); } else if (e.key === "Escape") show(false, 0); });
  document.addEventListener("pointerdown", (e) => { if (!box.contains(e.target)) show(false, 0); });
  sit();
}

function sit() { $("audio").dataset.way = way; for (const [id, w] of [["talkBtn", "talk"], ["micBtn", "mic"]]) $(id).classList.toggle("away", w !== way); }

/** The other way. A click on the button then begins it. */
export function choose(to) {
  if (to !== way) {
    if (does.on()) does.stop();
    if (way === "mic" && $("micBtn").classList.contains("on")) $("micBtn").click();
    way = to;
    try { localStorage.setItem("audioWay", to); } catch { /* not kept */ }
  }
  sit(); draw();
}

export function paint(d) {
  now = d;
  if (d.state !== "off" && way !== "talk") { way = "talk"; sit(); }
  $("audio").dataset.to = d.state === "off" ? "" : d.pinned ? "pin" : d.place;
  if (menu && !menu.classList.contains("hidden")) draw();
}

/** While it listens, paint() comes about eleven times a second with the loudness. Drawn anew each time, the button went away between pressing and letting go of the mouse, and no click ever arrived (12-29 21:06: "it just won't let go"). */
function draw() {
  const key = JSON.stringify([now, way]);
  if (key === shown) return;
  shown = key;
  const line = (id, text, more, lit, onclick) => h("button", { type: "button", role: "menuitemradio", class: `au-line${lit ? " lit" : ""}`, "aria-checked": String(lit), "data-au": id, onclick: (e) => { e.currentTarget.blur(); onclick(); draw(); } }, svg(ICON[id]), h("span", {}, text, h("small", {}, more)));
  const state = { off: "Click the button to begin", awake: "Listening. Click to end", asleep: `Asleep. Say "${now.wake}"` }[now.state];
  menu.replaceChildren(
    line("talk", "Headphones", way === "talk" ? state : "Talk without the mouse", way === "talk", () => choose("talk")),
    line("mic", "Microphone", "Click, speak, click", way === "mic", () => choose("mic")),
    ...(way === "talk" ? [h("div", { class: "au-head" }, "Your words go"),
      line("agent", "To the agent", "", now.place === "agent", () => does.place("agent")),
      line("cursor", "Where my cursor is", "", now.place === "cursor" && !now.pinned, () => { if (now.pinned) does.pin(false); does.place("cursor"); }),
      line("pin", now.pinned ? `Always to ${now.pinned}` : "Always to the last window", now.pinned ? "Click to let it go" : "While you click elsewhere", Boolean(now.pinned), () => does.pin(!now.pinned)),
      now.before && !now.pinned ? line("pin", `Again to ${now.before}`, "The window from before", false, () => does.pin(true, true)) : ""] : []),
    line("help", "Voice commands", "Everything you can say", false, () => commands.show("")));
}
