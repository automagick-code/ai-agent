// THINKING AND TOOL STEPS OPEN BY THEMSELVES (his word 12-30 23:27, anew 01-01 13:47: he likes to read the thinking, so it stays open as long as it is on the screen; tools matter less). What he opened or shut himself stays as he put it.
// Nothing may jump: what shuts above the place where he reads takes its height off the scroll position in the same moment (steady).
const KEY = "thinkOpen", TOOLS = "toolsOpen";
export const CHOICES = [["closed", "Closed"], ["while", "While it thinks"], ["seen", "Until off screen"], ["always", "Always"]];
const get = (key, usual) => { try { return localStorage.getItem(key) || usual; } catch { return usual; } };
const put = (key, v) => { try { localStorage.setItem(key, v); } catch { /* only for now */ } };
export const choice = () => { const v = get(KEY, get("liveOpen", "") === "closed" ? "closed" : "seen"); return CHOICES.some(([id]) => id === v) ? v : "seen"; };      // liveOpen: the one choice of before, for both
export const choose = (v) => put(KEY, v);
export const tools = () => get(TOOLS, "off") === "on";
export const chooseTools = (on) => put(TOOLS, on ? "on" : "off");
/** An old chat that is opened again: only "Always" has its thinking open. */
export const atFirst = (kind) => kind === "think" && choice() === "always";

const room = () => document.getElementById("messages");
/** Changes something in the chat while what he looks at stays where it is. */
export function steady(change) {
  const box = room(), top = box?.getBoundingClientRect().top ?? 0, marks = [];
  for (const el of box?.querySelectorAll(".parts > *, .msg") || []) { const r = el.getBoundingClientRect(); if (r.height && r.top < top + box.clientHeight && r.bottom > top) { marks.push([el, r.top]); if (marks.length > 30) break; } else if (r.top >= top + box.clientHeight) break; }      // what is on the screen
  const first = marks.filter(([, was]) => was >= top), order = [...first, ...marks.filter(([, was]) => was < top).reverse()];      // best the first thing that begins there, else what reaches into it
  change();
  const left = order.find(([el]) => el.isConnected && el.getBoundingClientRect().height);
  if (left) box.scrollTop += left[0].getBoundingClientRect().top - left[1];
  return Boolean(left);                                // false: nothing of it is there any more
}

/** Shuts it once it lies a whole screen above what he sees. */
function whenGone(el, his) {
  const box = room();
  if (!box) return;
  const look = () => {
    if (!el.isConnected && !el.parentNode || his() || !el.open) return box.removeEventListener("scroll", look);
    if (!el.isConnected) return;                       // another chat is on the screen just now
    if (el.getBoundingClientRect().bottom < box.getBoundingClientRect().top - box.clientHeight) { box.removeEventListener("scroll", look); steady(() => { el.open = false; }); }
  };
  box.addEventListener("scroll", look, { passive: true });
}

/** el: the <details> of a part; kind: think or tool. Returns { grown, shut }: call grown after its text grew, shut when the next part begins. */
export function live(el, kind) {
  const how = kind === "tool" ? (tools() ? "while" : "closed") : choice(), box = el.querySelector(".think-text");
  if (how === "closed") return { grown() {}, shut() {} };
  let his = false, over = false, at = 0;
  el.open = true;
  if (how === "while") el.classList.add("live");       // low, at its end; one that stays open is never low, or it would jump to its full height
  el.querySelector("summary").addEventListener("click", () => { his = true; });
  return {
    grown() { if (how === "while" && box.scrollTop >= at - 4) { if (kind === "think") box.scrollTop = box.scrollHeight; at = box.scrollTop; } },      // he scrolled up in it: it stays where he reads
    shut() {
      if (over) return;
      over = true;
      if (how === "seen") return whenGone(el, () => his);
      if (how === "while") steady(() => { el.classList.remove("live"); if (!his) el.open = false; });
    },
  };
}
