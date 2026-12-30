// Nothing that pops up may leave the window (his word 12-30 00:47: "tooltips that pop up end up going off the screen"). tip(): an explanation beside a button, drawn above everything, so that no card or scroll box cuts it off. fit(): pushes a menu back in.
const EDGE = 8;
const size = () => Number(getComputedStyle(document.body).zoom) || 1;      // the size of the app: what is measured is bigger than what is set

/** pop stands below its button, or above when there is more room; never past an edge. Too long for the window: it scrolls. */
export function place(pop, button) {
  const z = size(), a = button.getBoundingClientRect(), below = innerHeight - a.bottom - EDGE * 2, above = a.top - EDGE * 2;
  Object.assign(pop.style, { left: "0", top: "0", maxHeight: "" });
  let r = pop.getBoundingClientRect();
  const up = r.height > below && above > below, room = Math.max(60, up ? above : below);
  if (r.height > room) { pop.style.maxHeight = `${room / z}px`; r = pop.getBoundingClientRect(); }
  pop.style.left = `${Math.max(EDGE, Math.min(a.left, innerWidth - r.width - EDGE)) / z}px`;
  pop.style.top = `${(up ? a.top - r.height - EDGE : a.bottom + EDGE) / z}px`;
}

/** Shows pop while the mouse rests on wrap, the button has the focus, or a click holds it (class held). */
export function tip(wrap, button, pop) {
  let timer = 0;
  pop.popover = "manual";
  const on = () => { clearTimeout(timer); if (!pop.isConnected || pop.matches(":popover-open")) return; pop.showPopover(); place(pop, button); };
  const off = () => { clearTimeout(timer); timer = setTimeout(() => { if (pop.isConnected && pop.matches(":popover-open") && !wrap.classList.contains("held")) pop.hidePopover(); }, 160); };      // time to go over with the mouse and mark something
  wrap.addEventListener("pointerenter", on); wrap.addEventListener("pointerleave", off);
  button.addEventListener("focus", () => { if (button.matches(":focus-visible")) on(); }); button.addEventListener("blur", off);
  wrap.addEventListener("keydown", (e) => { if (e.key === "Escape" && pop.matches(":popover-open")) { e.stopPropagation(); wrap.classList.remove("held"); pop.hidePopover(); } });
  return { on, off };
}
/** The page is scrolled: it goes along with its button while the mouse is on it or a click holds it, else it goes. */
addEventListener("scroll", (e) => {
  if (e.target.closest?.(".info-pop")) return;
  for (const p of document.querySelectorAll(".info-pop:popover-open")) {
    const wrap = p.parentElement, button = wrap.querySelector("button"), r = button.getBoundingClientRect();
    if ((wrap.matches(":hover") || wrap.classList.contains("held")) && r.bottom > 0 && r.top < innerHeight) place(p, button); else { wrap.classList.remove("held"); p.hidePopover(); }
  }
}, { capture: true, passive: true });

/** A menu that stands where the page put it: moved just as far as needed, and made to scroll when it is higher than the window. */
export function fit(el) {
  if (!el) return;
  const z = size();
  Object.assign(el.style, { translate: "", maxHeight: "" });
  let r = el.getBoundingClientRect();
  if (!r.width) return;
  if (r.height > innerHeight - EDGE * 2) { Object.assign(el.style, { maxHeight: `${(innerHeight - EDGE * 2) / z}px`, overflowY: "auto" }); r = el.getBoundingClientRect(); }
  const push = (from, to, most) => (from < EDGE ? EDGE - from : to > most - EDGE ? Math.max(most - EDGE - to, EDGE - from) : 0);
  const x = push(r.left, r.right, innerWidth), y = push(r.top, r.bottom, innerHeight);
  if (x || y) el.style.translate = `${x / z}px ${y / z}px`;
}
