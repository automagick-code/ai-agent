// The two bars beside the chat: dragged wider or narrower, and folded to a thin strip that is still there to be clicked. Sizes are kept in this browser.
import { $ } from "./api.js";

const read = (key, usual) => { try { const v = JSON.parse(localStorage.getItem(key)); return v ?? usual; } catch { return usual; } };
const keep = (key, v) => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* not remembered */ } };

/** side: "left" or "right". least: smaller than that folds it. */
export function bar({ el, grip, key, side, usual, least, most, name }) {
  let { width, shut } = { width: usual, shut: false, ...read(key, {}) };
  const zoom = () => Number(getComputedStyle(document.body).zoom) || 1;
  const paint = () => {
    el.style.setProperty("--w", `${width}px`);
    if (side === "right") $("chatWrap").style.setProperty("--beside", `${shut ? 11 : width + 5}px`);
    el.classList.toggle("shut", shut);
    grip.classList.toggle("shut", shut);
    grip.title = shut ? `Show ${name}` : `Drag to change the width, click to fold ${name}`;
    grip.setAttribute("aria-label", grip.title);
    grip.setAttribute("aria-expanded", String(!shut));
    grip.firstElementChild.textContent = (side === "left") === shut ? "›" : "‹";
    keep(key, { width, shut });
    window.dispatchEvent(new Event("resize"));
  };
  const set = (w) => { shut = w < least * 0.6; if (!shut) width = Math.round(Math.max(least, Math.min(most(), w))); };
  let from = null;
  grip.addEventListener("pointerdown", (e) => { from = { x: e.clientX, moved: false }; grip.setPointerCapture(e.pointerId); e.preventDefault(); });
  grip.addEventListener("pointermove", (e) => {
    if (!from) return;
    if (!from.moved && Math.abs(e.clientX - from.x) < 4) return;
    from.moved = true;
    const box = el.parentElement.getBoundingClientRect(), own = el.getBoundingClientRect();
    set((side === "left" ? e.clientX - (shut ? box.left : own.left) : (shut ? box.right : own.right) - e.clientX) / zoom());
    paint();
  });
  grip.addEventListener("pointerup", () => { const click = from && !from.moved; from = null; if (click) { shut = !shut; paint(); } });
  grip.addEventListener("pointercancel", () => { from = null; });
  grip.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { shut = !shut; paint(); e.preventDefault(); }
    const step = { ArrowLeft: -10, ArrowRight: 10 }[e.key];
    if (step && !shut) { set(width + (side === "left" ? step : -step)); paint(); e.preventDefault(); }
  });
  paint();
  return { open: () => { if (shut) { shut = false; paint(); } } };
}

export function init() {
  bar({ el: $("sidebar"), grip: $("sideGrip"), key: "bar-left", side: "left", usual: 132, least: 46, most: () => 300, name: "the chats" });
  bar({ el: $("rightBar"), grip: $("planGrip"), key: "bar-right", side: "right", usual: 176, least: 110, most: () => 420, name: "the plan" });
  // little room: the plan is one line above the chat
  const wrap = $("chatWrap");
  new ResizeObserver(() => {
    const zoom = Number(getComputedStyle(document.body).zoom) || 1;
    const slim = wrap.getBoundingClientRect().width / zoom < 560;
    if (slim !== wrap.classList.contains("slim")) { wrap.classList.toggle("slim", slim); if (!slim) wrap.classList.remove("down"); }
  }).observe(wrap);
  $("planLine").onclick = () => wrap.classList.toggle("down");
  document.addEventListener("pointerdown", (e) => { if (wrap.classList.contains("down") && !e.target.closest("#rightBar, #planCard, dialog")) wrap.classList.remove("down"); });
}
