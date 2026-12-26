// The steps in the Plan panel (core/stack_view.py): a tree with numbers. Finished ones fold to a count, long lists of waiting ones too.
import { h } from "./api.js";
import { beside, draggable } from "./plan_drag.js";
import { untilForm } from "./plan_until.js";

const MARK = { done: "✓", "not done": "✕", "not needed": "–", waiting: "○", open: "▿" };
const LAST = 2, NEXT = 8;            // so many finished ones stay to be seen before the place, so many waiting ones after it
const KIND = { get_ready: "install", research: "research", choose: "choice", coding: "coding", write: "writing", run: "doing", workflow: "workflow", use: "workflow", timer: "timer", look: "look", later: "left open until then" };
const LEFT = ["waiting", "open"];
let unfolded = new Set();
export const forget = () => { unfolded = new Set(); };

export function list(plan, hands) {
  const under = new Map();
  for (const i of plan.items) under.set(i.parent, [...(under.get(i.parent) || []), i]);
  return level(null);

  function level(up) {
    const kids = under.get(up) || [];
    const old = kids.filter((i) => (i.stands === "done" || i.stands === "not needed") && !i.pending && hands.picked() !== i.id);
    const later = kids.filter((i) => i.stands === "waiting" && !i.pending && hands.picked() !== i.id);
    const hide = new Map();
    const put = (rows, key, text) => { if (rows.length > 2) rows.forEach((i) => hide.set(i.id, { key: key + up, first: rows[0].id, text: text(rows) })); };
    put(old.slice(0, -LAST), "old", (r) => `${r.length} finished`);
    put(later.slice(NEXT), "later", (r) => `${r.length} more to come`);
    return kids.flatMap((i) => {
      const f = hide.get(i.id), isOpen = f && unfolded.has(f.key);
      const line = f && f.first === i.id ? [h("button", { type: "button", class: "plan-link plan-fold", "data-k": f.key, style: `--level:${Math.min(i.level, 4)}`, "aria-expanded": String(isOpen),
        onclick: () => { isOpen ? unfolded.delete(f.key) : unfolded.add(f.key); hands.again(); } }, `${isOpen ? "▾" : "▸"} ${f.text}`)] : [];
      if (f && !isOpen) return line;
      const inside = LEFT.includes(i.stands) || hands.picked() === i.id || (under.get(i.id) || []).some((k) => k.pending || k.id === hands.picked());
      return [...line, row(i), ...(inside ? level(i.id) : [])];
    });
  }

  function row(i) {
    const isOpen = hands.picked() === i.id, inside = (under.get(i.id) || []).length;
    const look = i.now ? "now" : { done: "done", "not needed": "dropped", "not done": "half", open: "path" }[i.stands] || "open";
    const said = [i.now ? "now" : i.stands === "not done" ? "not done" : i.stands === "not needed" && !i.pending ? "not needed" : "", KIND[i.kind] || "", i.by === "app" ? "put in by the app" : i.by === "him" ? "yours" : "", i.by === "check" ? "added by the app: a check found something to mend" : "", i.until ? `waits until ${i.until.says}` : "", i.pending].filter(Boolean).join(" · ");
    const light = LEFT.includes(i.stands) && !i.small && i.kind !== "goal" && !String(i.id).startsWith("new-")
      ? h("button", { type: "button", class: "plan-light" + (i.hold ? " red" : ""), role: "switch", "aria-checked": String(!i.hold), "data-k": "l" + i.id, onclick: () => hands.send({ do: i.hold ? "free" : "hold", item: i.id }),
        title: i.hold ? "Red: it stops before this step and waits for you. Click for green." : "Green: it goes on by itself. Click for red: it stops before this step and waits for you.", "aria-label": `Step ${i.number}: ${i.hold ? "waits for you" : "goes on by itself"}` }) : "";
    return draggable(h("div", { class: `plan-row ${look}${isOpen ? " picked" : ""}${i.kind === "goal" || i.kind === "later" ? " goal" : ""}`, style: `--level:${Math.min(i.level, 4)}` }, light,
      h("button", { type: "button", class: "plan-step", "data-k": "s" + i.id, "aria-expanded": String(isOpen), "aria-current": i.now ? "step" : null, onclick: () => hands.pick(isOpen ? null : i.id) },
        h("span", { class: "plan-mark", "aria-hidden": "true" }, i.now ? "▶" : MARK[i.stands]),
        h("span", { class: "plan-text" }, h("span", { class: "plan-what" }, h("span", { class: "plan-no" }, i.number), " ", isOpen ? i.what : i.short),
          said ? h("span", { class: "plan-word" }, said) : "", !isOpen && i.result && !i.pending ? h("span", { class: "plan-word plan-result" }, i.result) : "")),
      isOpen ? details(i, inside) : ""), i, hands.send);
  }

  function details(i, inside) {
    if (hands.writing()?.id === "under" + i.id) return h("div", { class: "plan-more" }, hands.editor("Add", (what) => hands.send({ do: "add", item: i.id, what })));
    if (hands.writing()?.id === "until" + i.id) return h("div", { class: "plan-more" }, untilForm(hands.chat(), i, hands.until));
    const button = (text, act, k) => h("button", { type: "button", class: "btn small", "data-k": k, onclick: act }, text);
    const left = LEFT.includes(i.stands), fresh = String(i.id).startsWith("new-");
    const next = beside(plan, i), move = (to, where) => () => hands.send({ do: "move", item: i.id, to: to.id, where });
    return h("div", { class: "plan-more" },
      i.until?.last ? h("div", { class: "plan-quiet" }, `Last look: ${i.until.last}`) : "",
      i.result ? h("div", {}, h("span", { class: "plan-label" }, "Result:"), " ", i.result) : "",
      i.said.map((x) => h("div", {}, h("span", { class: "plan-label" }, "You said here:"), " ", x)),
      inside ? h("div", { class: "plan-quiet" }, `${inside} ${inside === 1 ? "step" : "steps"} under it`) : "",
      fresh ? "" : h("div", { class: "plan-buttons" },
        i.now ? "" : button(left ? "Go here now" : "Do it again", () => hands.send({ do: "go", item: i.id }), "go"),
        left ? [button("Add a step under it", () => hands.write("under" + i.id, ""), "under"), button("Take it out", () => hands.send({ do: "drop", item: i.id }), "drop"),
          i.small ? "" : button("Stop here until…", () => hands.write("until" + i.id, " "), "until"), i.now ? "" : button("Skip to here", () => hands.send({ do: "skip", item: i.id }), "skip")] : "",
        !i.small && next.up ? button("Move up", move(next.up, "before"), "up") : "", !i.small && next.down ? button("Move down", move(next.down, "after"), "down") : ""));
  }
}
