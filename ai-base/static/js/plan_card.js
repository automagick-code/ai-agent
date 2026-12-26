// The card of one step: what stands in it, and everything of it he can change. It lies over the chat beside the plan.
import { h, $ } from "./api.js";
import { addBox } from "./plan_add.js";
import { beside } from "./plan_drag.js";
import { untilForm } from "./plan_until.js";
import { goes, number, single } from "./plan_go.js";
import { KIND, LEFT } from "./plan_steps.js";

let shown = "", draft = null, part = "";      // draft: { id, text, done, kind } while he changes something; part: "until" or "under"
export function close() { shown = ""; draft = null; part = ""; $("planCard").classList.add("hidden"); $("planCard").replaceChildren(); }

export function paint(hands) {
  const plan = hands.plan(), id = hands.picked(), el = $("planCard");
  if (!id || !plan) return close();
  const i = id === "job" ? null : plan.items.find((x) => x.id === id);
  if (id !== "job" && !i) return close();
  if (draft && draft.id !== id) { draft = null; part = ""; }
  const key = JSON.stringify([id, i, i && goes(plan, i), hands.trouble(), part, plan.said, plan.where, hands.busy()]);
  if (el.dataset.id === String(id) && !el.classList.contains("hidden") && (key === shown || el.contains(document.activeElement) && document.activeElement.matches("input, textarea, select"))) return;
  shown = key;
  el.dataset.id = String(id);
  el.classList.remove("hidden");
  el.replaceChildren(...(i ? step(plan, i, hands) : job(plan, hands)).flat(3).filter(Boolean));
}

const head = (text, hands) => h("div", { class: "card-top" }, h("b", {}, text), h("button", { type: "button", class: "icon-btn", "aria-label": "Close", title: "Close (Esc)", onclick: () => hands.pick(hands.picked()) }, "✕"));
const button = (text, act, more = "", title = null) => h("button", { type: "button", class: "btn small" + more, title, onclick: act }, text);
const line = (label, value) => (value ? h("div", { class: "card-line" }, h("span", { class: "muted" }, label), h("div", {}, value)) : "");

function job(plan, hands) {
  return [head("The whole job", hands), line("You asked for", plan.said.map((s) => h("div", { class: "card-said" }, s))), line("Now", plan.where), line("Done", `${plan.done} of ${plan.total} steps`),
    plan.chat?.tokens != null ? line("Memory", `This chat fills ${Math.round(plan.chat.part * 100)}% of the model's memory (${plan.chat.tokens.toLocaleString()} of ${plan.chat.window.toLocaleString()} tokens). At ${Math.round(plan.chat.tidy_at * 100)}% the app clears it; the plan, the results and what you said stay.${plan.clears ? ` Cleared so far: ${plan.clears}.` : ""}`) : "",
    plan.held && !hands.busy() ? h("div", { class: "card-buttons" }, button("Go on", hands.go, " primary")) : ""];
}

function step(plan, i, hands) {
  const left = LEFT.includes(i.stands), fresh = String(i.id).startsWith("new-"), goal = i.kind === "goal" || i.kind === "later", mine = left && !fresh && !i.small && !goal;
  const again = () => { shown = ""; $("planCard").dataset.id = ""; paint(hands); };
  const d = draft || { id: i.id, text: i.text, done: i.done_when, kind: i.kind };
  const save = h("button", { type: "button", class: "btn small primary", disabled: true, onclick: async () => { const { text, done, kind } = draft; if (await hands.send({ do: "edit", item: i.id, what: text, done, kind })) { draft = null; again(); } } }, "Save");
  const typed = (k) => (e) => { draft = { ...(draft || d), [k]: e.target.value }; save.disabled = false; };
  if (draft) save.disabled = false;
  const area = (k, label, rows) => { const x = h("textarea", { rows, "aria-label": label, oninput: typed(k) }); x.value = d[k] || ""; return h("label", { class: "card-field" }, h("span", { class: "muted" }, label), x); };
  const { up, down } = beside(plan, i), move = (to, where) => () => hands.send({ do: "move", item: i.id, to: to.id, where });
  const state = { waiting: "waiting", open: i.now ? "it is here now" : "begun", done: "done", "not done": "not done", "not needed": "not needed" }[i.stands];
  const { go, why } = goes(plan, i);
  return [head(`Step ${number(plan, i) || i.number}`, hands),
    h("div", { class: "muted small" }, [state, !mine && KIND[i.kind], i.by === "app" ? "put in by the app" : i.by === "him" ? "yours" : i.by === "check" ? "put in by the app: something is to be mended" : "", i.pending].filter(Boolean).join(" · ")),
    hands.trouble() ? h("div", { class: "warn small", role: "alert" }, hands.trouble()) : "",
    why ? h("div", { class: go === null ? "muted" : go ? "goes" : "stops" }, why) : "",
    mine ? h("div", { class: "card-row" }, i.hold ? button("Let it go", () => hands.send({ do: "free", item: i.id }), "", "Turns it green: the work does this step without asking.") : button("Stop before it", () => hands.send({ do: "hold", item: i.id }), "", "Turns it red: the work waits here for you."),
      button("Stop until…", () => { part = part === "until" ? "" : "until"; again(); }, "", "Turns it red until something is so: another step is done, a file is there, a time has come.")) : "",
    i.until?.last ? h("div", { class: "muted small" }, `Last look: ${i.until.last}`) : "",
    part === "until" && mine ? untilForm(hands.chat(), i, { again, stop: () => { part = ""; again(); }, fail: hands.fail, done: (got) => { part = ""; hands.took(got); again(); } }) : "",
    mine ? [area("text", "What to do", 3), area("done", "Complete when", 2),
      h("div", { class: "card-row" }, i.kind && KIND[i.kind] ? h("label", {}, h("span", { class: "muted" }, "Kind "), h("select", { "aria-label": "Kind of step", onchange: typed("kind") }, Object.entries(KIND).map(([v, t]) => h("option", { value: v, selected: v === d.kind }, t)))) : "", save)]
      : [h("div", { class: "card-said" }, i.text || i.what), line("Complete when", i.done_when)],
    line("Result", i.result), i.said.length ? line("You said here", i.said.map((x) => h("div", {}, x))) : "",
    part === "under" && left ? under(i, hands, () => { part = ""; again(); }) : "",
    fresh ? "" : h("div", { class: "card-buttons" },
      i.now ? "" : button(left ? "Go here now" : "Do it again", () => hands.send({ do: "go", item: i.id }), "", left ? "Does this step next. The open ones before it are done afterwards." : "Does this step once more, next."),
      mine && !i.now ? button("Skip to here", () => hands.send({ do: "skip", item: i.id }), "", "Does this step next. The open ones before it are left out.") : "",
      left && !i.small ? button("Add a step under it", () => { part = "under"; again(); }) : "",
      !i.small && up ? button("↑ Up", move(up, "before")) : "", !i.small && down ? button("↓ Down", move(down, "after")) : "",
      left && i !== single(plan) ? button("Take out", () => hands.send({ do: "drop", item: i.id })) : "")];
}

function under(i, hands, stop) {
  const box = addBox({ ask: "What is to be done under it?", stop, add: async (what) => { if (await hands.send({ do: "add", item: i.id, what })) stop(); } });
  setTimeout(() => box.querySelector("textarea").focus());
  return box;
}
