// The rows of the plan (core/stack_view.py): one thin line for each step, like the list of chats. Finished ones fold to a count, long lists of waiting ones too.
import { h } from "./api.js";
import { draggable } from "./plan_drag.js";

const MARK = { done: "✓", "not done": "✕", "not needed": "–", waiting: "○", open: "▿" };
export const KIND = { get_ready: "Install", research: "Research", choose: "Choice", coding: "Coding", write: "Writing", run: "Doing", workflow: "Make a workflow", use: "Use a workflow", timer: "Timer", look: "Look", other: "Other" };
export const LEFT = ["waiting", "open"];
const LAST = 3, NEXT = 12;           // so many finished ones stay to be seen before the place, so many waiting ones after it
let unfolded = new Set();
export const forget = () => { unfolded = new Set(); };
/** The step in a few words. */
export const title = (i) => (i.text || i.what).split(/(?<=[a-z0-9)"'])[.:;](?:\s|$)/i)[0];
/** One goal only: it says the same as his wish, so it is left out, and the numbers get shorter. */
export const single = (plan) => { const top = plan.items.filter((i) => i.parent === null); return top.length === 1 && top[0].kind === "goal" ? top[0] : null; };
export const number = (plan, i) => (single(plan) ? i.number.split(".").slice(1).join(".") : i.number);

export function list(plan, hands) {
  const under = new Map(), only = single(plan);
  for (const i of plan.items) under.set(i.parent, [...(under.get(i.parent) || []), i]);
  return level(only ? only.id : null);

  function level(up) {
    const kids = under.get(up) || [], hide = new Map();
    const old = kids.filter((i) => (i.stands === "done" || i.stands === "not needed") && !i.pending && hands.picked() !== i.id);
    const later = kids.filter((i) => i.stands === "waiting" && !i.pending && hands.picked() !== i.id);
    const put = (rows, key, text) => { if (rows.length > 2) rows.forEach((i) => hide.set(i.id, { key: key + up, first: rows[0].id, text: text(rows) })); };
    put(old.slice(0, -LAST), "old", (r) => `${r.length} finished`);
    put(later.slice(NEXT), "later", (r) => `${r.length} more`);
    return kids.flatMap((i) => {
      const f = hide.get(i.id), isOpen = f && unfolded.has(f.key);
      const line = f && f.first === i.id ? [h("button", { type: "button", class: "plan-link", "data-k": f.key, style: `--level:${deep(i)}`, "aria-expanded": String(isOpen),
        onclick: () => { isOpen ? unfolded.delete(f.key) : unfolded.add(f.key); hands.again(); } }, `${isOpen ? "▾" : "▸"} ${f.text}`)] : [];
      if (f && !isOpen) return line;
      const inside = LEFT.includes(i.stands) || hands.picked() === i.id || (under.get(i.id) || []).some((k) => k.pending || k.id === hands.picked());
      return [...line, row(i), ...(inside ? level(i.id) : [])];
    });
  }
  function deep(i) { return Math.min(i.level - (only ? 1 : 0), 4); }

  function row(i) {
    const look = i.now ? "now" : { done: "done", "not needed": "dropped", "not done": "half", open: "path" }[i.stands] || "wait";
    const about = [i.text || i.what, i.done_when && `Complete when: ${i.done_when}`, i.until && `Waits until ${i.until.says}`, i.pending, i.result && `Result: ${i.result}`].filter(Boolean).join("\n");
    const light = LEFT.includes(i.stands) && !i.small && i.kind !== "goal" && !String(i.id).startsWith("new-")
      ? h("button", { type: "button", class: "plan-light" + (i.hold ? " red" : ""), role: "switch", "aria-checked": String(!i.hold), "data-k": "l" + i.id, onclick: () => hands.send({ do: i.hold ? "free" : "hold", item: i.id }),
        title: i.hold ? "Red: it stops before this step. Click for green." : "Green: it goes on by itself. Click for red.", "aria-label": `Step ${i.number}: ${i.hold ? "stops here" : "goes on by itself"}` }) : "";
    return draggable(h("div", { class: `plan-row ${look}${hands.picked() === i.id ? " picked" : ""}${i.kind === "goal" || i.kind === "later" ? " goal" : ""}${i.pending ? " changed" : ""}`, style: `--level:${deep(i)}` },
      h("button", { type: "button", class: "plan-step", "data-k": "s" + i.id, title: about, "aria-current": i.now ? "step" : null, onclick: () => hands.pick(i.id) },
        h("span", { class: "plan-mark", "aria-hidden": "true" }, i.now ? "▶" : MARK[i.stands]), h("span", { class: "plan-what" }, title(i)), i.until ? h("span", { class: "plan-clock", "aria-hidden": "true" }, "◷") : ""),
      light), i, hands.send);
  }
}
