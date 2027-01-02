// Keeps the chat at its end while text comes in, but only as long as you are there.
// Any move up by you (wheel, finger, keys, scroll bar) lets go at once. Going back to the end takes hold again.
export function follow(box) {
  let on = true, seen = 0, due = false, held = false;
  const end = () => box.scrollHeight - box.clientHeight;
  box.addEventListener("wheel", (e) => { if (e.deltaY < 0 && end() > 0) on = false; }, { passive: true });
  box.addEventListener("keydown", (e) => { if (["ArrowUp", "PageUp", "Home"].includes(e.key)) on = false; });
  // While the mouse button is down the page stands still: 12-30 only 1 of 14 clicks on a step worked while text came in, the page moved away under it.
  box.addEventListener("pointerdown", () => { held = true; });
  for (const up of ["pointerup", "pointercancel", "blur"]) window.addEventListener(up, () => { if (held) { held = false; setTimeout(added, 60); } });
  window.addEventListener("pointermove", (e) => { if (held && !e.buttons) { held = false; added(); } }, { passive: true });      // the scroll bar was let go: the browser does not always tell
  // He opens or shuts something: the line he pressed stays where it is, and the page does not run to its end with the next word (his word 01-01 13:47)
  box.addEventListener("click", (e) => { if (e.target.closest?.("summary")) setTimeout(() => { on = end() - box.scrollTop < 8; note(); }); });
  let high = 0, room = 0;                                    // how much there was, and how much of it could be seen, the last time
  const note = () => { seen = box.scrollTop; high = box.scrollHeight; room = box.clientHeight; };
  const added = () => {
    if (!on || due || held) return;
    due = true;
    requestAnimationFrame(() => { due = false; if (on && !held) { box.scrollTop = end(); note(); } });
  };
  box.addEventListener("scroll", () => {
    const top = box.scrollTop, less = box.scrollHeight < high || box.clientHeight !== room;
    if (top < seen - 1 && !less) on = false;                 // you went up. When a card went away or the window changed, the browser moved it: that is no wish of yours
    if (end() - top < 8 && top >= seen) on = true;           // back at the end
    const again = on && less && end() - top > 2;
    note();
    if (again) added();
  }, { passive: true });
  new ResizeObserver(added).observe(box);                    // the box below grew, a panel came, the window got smaller: the end stays in sight
  return {
    get on() { return on; },
    // After something was added. Once per frame, so it does not shake.
    added,
    // Your own message, or another chat: go to the end whatever was before.
    jump() { on = true; box.scrollTop = end(); note(); },
  };
}
