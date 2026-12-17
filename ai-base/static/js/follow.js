// Keeps the chat at its end while text comes in, but only as long as you are there.
// Any move up by you (wheel, finger, keys, scroll bar) lets go at once. Going back to the end takes hold again.
export function follow(box) {
  let on = true, seen = 0, due = false;
  const end = () => box.scrollHeight - box.clientHeight;
  box.addEventListener("wheel", (e) => { if (e.deltaY < 0 && end() > 0) on = false; }, { passive: true });
  box.addEventListener("keydown", (e) => { if (["ArrowUp", "PageUp", "Home"].includes(e.key)) on = false; });
  box.addEventListener("scroll", () => {
    const top = box.scrollTop;
    if (top < seen - 1) on = false;                          // it went up, and we never do that
    if (end() - top < 8 && top >= seen) on = true;           // back at the end
    seen = top;
  }, { passive: true });
  return {
    get on() { return on; },
    // After something was added. Once per frame, so it does not shake.
    added() {
      if (!on || due) return;
      due = true;
      requestAnimationFrame(() => { due = false; if (on) { box.scrollTop = end(); seen = box.scrollTop; } });
    },
    // Your own message, or another chat: go to the end whatever was before.
    jump() { on = true; box.scrollTop = end(); seen = box.scrollTop; },
  };
}
