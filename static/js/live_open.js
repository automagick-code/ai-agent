// THINKING AND STEPS OPEN WHILE THEY RUN (his word 12-30 23:27: "they used to"; until 12-17 the thinking did). The part that runs is open, low and at its end, and shuts when the next one begins. What he opened or shut himself stays as he put it.
const KEY = "liveOpen";
export const CHOICES = [["closed", "Closed"], ["think", "Thinking"], ["both", "Thinking and steps"]];
export function choice() { try { const v = localStorage.getItem(KEY); return CHOICES.some(([id]) => id === v) ? v : "both"; } catch { return "both"; } }
export function choose(v) { try { localStorage.setItem(KEY, v); } catch { /* only for now */ } }

/** el: the <details> of a part; kind: think or tool. Returns { grown, shut }: call grown after its text grew, shut when the next part begins. */
export function live(el, kind) {
  const how = choice(), box = el.querySelector(".think-text");
  if (how === "closed" || (kind === "tool" && how !== "both")) return { grown() {}, shut() {} };
  let his = false;
  el.open = true;
  el.classList.add("live");
  el.querySelector("summary").addEventListener("click", () => { his = true; });
  const end = () => { if (kind === "think") box.scrollTop = box.scrollHeight; };
  let at = 0;
  return {
    grown() { if (box.scrollTop >= at - 4) { end(); at = box.scrollTop; } },      // he scrolled up in it: it stays where he reads
    shut() { el.classList.remove("live"); if (!his) el.open = false; },
  };
}
