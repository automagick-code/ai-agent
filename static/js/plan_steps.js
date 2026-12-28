// The rows of the plan (core/stack_view.py): one thin line for each step, like the list of chats. Green text = it goes, red = it does not (plan_go.js).
// What stands under a step is open until he folds it (plan_folds.js). By themselves only the outermost steps fold to a count: many finished ones, and long lists of waiting ones.
import { h } from "./api.js";
import { draggable } from "./plan_drag.js";
import { fold, folded } from "./plan_folds.js";
import { goes, number, single, switches, title } from "./plan_go.js";

const MARK = { done: "✓", "not done": "✕", "not needed": "–", waiting: "○", open: "●" };
export const KIND = { get_ready: "Install", research: "Research", choose: "Choice", coding: "Coding", write: "Writing", run: "Doing", workflow: "Make a workflow", use: "Use a workflow", timer: "Timer", look: "Look", other: "Other" };
export const LEFT = ["waiting", "open"];
const LAST = 3, NEXT = 12;           // so many finished ones stay to be seen before the place, so many waiting ones after it
let unfolded = new Set();
export const forget = () => { unfolded = new Set(); };

export function list(plan, hands) {
  const under = new Map(), only = single(plan);
  for (const i of plan.items) under.set(i.parent, [...(under.get(i.parent) || []), i]);
  return level(only ? only.id : null);

  function level(up) {
    const kids = under.get(up) || [], hide = new Map(), outer = up === (only ? only.id : null);
    const old = kids.filter((i) => (i.stands === "done" || i.stands === "not needed") && !i.pending && hands.picked() !== i.id);
    const later = kids.filter((i) => i.stands === "waiting" && !i.pending && hands.picked() !== i.id);
    const put = (rows, key, text) => { if (outer && rows.length > 2) rows.forEach((i) => hide.set(i.id, { key: key + up, first: rows[0].id, text: text(rows) })); };
    put(old.slice(0, -LAST), "old", (r) => `${r.length} finished`);
    put(later.slice(NEXT), "later", (r) => `${r.length} more`);
    return kids.flatMap((i) => {
      const f = hide.get(i.id), isOpen = f && unfolded.has(f.key);
      const line = f && f.first === i.id ? [h("button", { type: "button", class: "plan-link", "data-k": f.key, style: `--level:${deep(i)}`, "aria-expanded": String(isOpen),
        onclick: () => { isOpen ? unfolded.delete(f.key) : unfolded.add(f.key); hands.again(); } }, `${isOpen ? "▾" : "▸"} ${f.text}`)] : [];
      if (f && !isOpen) return line;
      return [...line, row(i), ...(folded(hands.chat(), i.id) ? [] : level(i.id))];
    });
  }
  function deep(i) { return Math.min(i.level - (only ? 1 : 0), 4); }

  function all(i) { return (under.get(i.id) || []).flatMap((k) => [k, ...all(k)]); }

  function row(i) {
    const below = all(i), shut = below.length > 0 && folded(hands.chat(), i.id), now = i.now || shut && below.some((k) => k.now);      // folded: the row shows that the work is in it
    const { go, why } = goes(plan, i), color = go === null ? "" : go ? " goes" : " stops", no = number(plan, i) || i.number;
    const look = now ? "now" : { done: "done", "not needed": "dropped", "not done": "half", open: "path" }[i.stands] || "wait";
    const asks = i.now && hands.asks?.(), about = [i.text || i.what, asks && "It waits for your answer.", why, i.done_when && `Complete when: ${i.done_when}`, i.pending, i.result && `Result: ${i.result}`].filter(Boolean).join("\n");
    const mark = now ? (plan.held || asks ? "‖" : "▶") : i.hold && LEFT.includes(i.stands) ? "‖" : MARK[i.stands];
    const tree = below.length ? h("button", { type: "button", class: "plan-fold", "data-k": "f" + i.id, "aria-expanded": String(!shut), title: shut ? `Show the ${below.length} under it` : "Fold what is under it", "aria-label": `What is under step ${no}`,
      onclick: () => { fold(hands.chat(), i.id, !shut); hands.again(); } }, shut ? `▸${below.length}` : "▾") : "";
    const sign = h("span", { class: "plan-mark", "aria-hidden": "true" }, mark), flips = !now && switches(plan, i);
    const turn = flips ? h("button", { type: "button", class: "plan-sign", role: "switch", "aria-checked": String(!i.hold), "aria-label": `${title(i)}: goes by itself`, "data-k": "g" + i.id,
      title: i.hold ? "Click: green, it goes by itself." : "Click: red, the work stops before this step.", onclick: () => hands.send({ do: i.hold ? "free" : "hold", item: i.id }) }, sign) : "";
    return draggable(h("div", { class: `plan-row ${look}${color}${hands.picked() === i.id ? " picked" : ""}${i.kind === "goal" || i.kind === "later" ? " goal" : ""}${i.pending ? " changed" : ""}`, style: `--level:${deep(i)}` },
      turn, h("button", { type: "button", class: "plan-step", "data-k": "s" + i.id, title: about, "aria-current": i.now ? "step" : null, onclick: () => hands.pick(i.id) },
        flips ? "" : sign, h("span", { class: "plan-what" }, title(i)), i.until ? h("span", { class: "plan-clock", "aria-hidden": "true" }, "◷") : ""),
      tree), i, hands.send);
  }
}
