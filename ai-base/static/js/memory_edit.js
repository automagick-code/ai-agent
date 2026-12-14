// Memory page: edit, tick and delete goals and tasks; change a saved item's type or how long it is kept.
import { api, h } from "./api.js";

const MARK = { done: "✓", active: "▶" };

const link = (label, title, onclick) => h("button", { class: "link", type: "button", title, onclick }, label);

// Click "Edit": the text becomes a box. Enter saves, Esc cancels.
function editable(text, save) {
  const shown = h("span", { class: "mem-text" }, text);
  const edit = link("Edit", "Change the wording (Enter saves, Esc cancels)", () => {
    const box = h("input", { class: "role-new", value: text });
    box.onkeydown = (e) => { if (e.key === "Enter") save(box.value); if (e.key === "Escape") box.replaceWith(shown); };
    shown.replaceWith(box);
    box.focus();
  });
  return [shown, edit];
}

function choose(options, value, onchange) {
  const box = h("select", { onchange: () => onchange(box.value) }, options.map((o) => h("option", { value: o }, o)));
  box.value = value;
  return box;
}

function itemRow(item, types, send) {
  const [text, edit] = editable(item.text, (value) => send({ item: { id: item.id, text: value } }));
  const keeps = ["project", "always", ...(item.in_goal ? ["goal"] : [])];
  if (!keeps.includes(item.keep)) keeps.push(item.keep);
  const sent = item.sent ? "sent " + new Date(item.sent).toLocaleString() : "never sent";
  return h("div", { class: "mem-row mem-item", "data-text": item.text.toLowerCase() },
    h("span", { class: "muted small" }, "#" + item.id), text,
    choose(types, item.type, (type) => send({ item: { id: item.id, type } })),
    choose(keeps, item.keep, (keep) => send({ item: { id: item.id, keep } })),
    h("span", { class: "muted small", title: item.about }, (item.about ? item.about + " · " : "") + sent + (item.like ? ` · looks like #${item.like}` : "")),
    edit, link("✕", "Forget this", () => send({ item: { id: item.id, drop: true } })));
}

function goalRows(goal, send, branch) {
  const under = (parent) => goal.tasks.filter((t) => t.parent === parent).map((t) => {
    const [title, edit] = editable(t.title, (value) => send({ task: { id: t.id, title: value } }));
    const line = h("div", { class: "goal-task gt-" + t.status, "data-text": (t.title + " " + t.finding).toLowerCase(), title: t.finding },
      h("input", { type: "checkbox", title: "Done", checked: t.status === "done", onchange: (e) => send({ task: { id: t.id, done: e.target.checked } }) }),
      ` ${MARK[t.status] || "○"} ${t.num}. `, title, edit,
      link("✕", "Delete this task and its subtasks", () => confirm(`Delete task ${t.num} and its subtasks?`) && send({ task: { id: t.id, delete: true } })));
    return h("div", {}, line, h("div", { class: "tree-in" }, under(t.id)));
  });
  const [title, edit] = editable(goal.title.slice(0, 200), (value) => send({ goal: { id: goal.id, title: value } }));
  return branch("goal:" + goal.id, goal.title.slice(0, 90), goal.open ? goal.open + " open" : "finished",
    h("div", { "data-text": goal.title.toLowerCase() }, title, edit,
      link("Delete goal", "Delete this goal and all its tasks", () => confirm("Delete this goal and all its tasks?") && send({ goal: { id: goal.id, delete: true } }))),
    under(null));
}

// Fills `spot` with the two trees. `branch` folds them; `done` re-applies the search box.
export async function drawEditor(spot, branch, done, body) {
  let data;
  try { data = await api("/api/memory/edit", body); } catch (e) { return spot.replaceChildren(h("p", { class: "warn" }, e.message)); }
  const send = (change) => drawEditor(spot, branch, done, change);
  const twins = data.items.filter((i) => i.like).length;
  spot.replaceChildren(
    branch("items", "All saved items", data.items.length + (twins ? `, ${twins} likely repeats` : ""),
      data.items.map((i) => itemRow(i, data.types, send))),
    branch("goals", "Goals and tasks", data.goals.length, data.goals.map((g) => goalRows(g, send, branch))));
  done();
}
