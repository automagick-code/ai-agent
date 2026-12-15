// This chat's goal and task list, shown on the Memory page (it used to sit at the top of the chat).
import { api, h } from "./api.js";

const MARK = { done: "✓", active: "▶" };

// Fills `el` for chat `id`. `again` redraws after a change.
export async function draw(el, id, again) {
  if (!id) return el.replaceChildren(h("div", { class: "muted small" }, "No chat open yet."));
  let data;
  try { data = await api("/api/goal?chat=" + encodeURIComponent(id)); } catch (e) { return el.replaceChildren(h("div", { class: "warn" }, e.message)); }
  if (data.on !== true) return el.replaceChildren(h("div", { class: "muted small" }, "Goals and task lists are used with the Advanced memory type."));
  const newGoal = h("button", { type: "button", class: "btn small", onclick: async () => { await api("/api/goal/new", { chat: id }); again(); } }, "New goal");
  const older = (await api("/api/goals").catch(() => ({ goals: [] }))).goals.filter((g) => g.open && g.title !== data.goal);
  const resume = older.length ? h("select", { class: "role-select", title: "Pick up an unfinished job in this chat", onchange: async (e) => {
    await api("/api/goal/resume", { chat: id, goal: Number(e.target.value) }); again();
  } }, h("option", { value: "" }, "Resume…"), older.map((g) => h("option", { value: g.id }, g.title.slice(0, 60)))) : "";
  const pick = data.goal ? h("select", { class: "role-select", title: "The project this chat is in. Change it if it is wrong.", onchange: async (e) => {
    await api("/api/goal/project", { chat: id, name: e.target.value }); again();
  } }, data.project ? "" : h("option", { value: "", selected: true }, "No project"),
    (data.projects || []).map((n) => h("option", { value: n, selected: n === data.project }, "Project: " + n))) : "";
  el.replaceChildren(
    h("div", { class: "goal-title-full" }, data.goal ? h("b", {}, "Goal: ") : "", data.goal ? data.goal.slice(0, 400) + (data.goal.length > 400 ? "…" : "") : h("span", { class: "muted" }, "No goal yet. Your next message becomes the goal.")),
    h("div", { class: "row" }, pick, resume, data.goal ? newGoal : ""),
    ...data.tasks.map((t) => h("div", { class: "goal-task gt-" + t.status, style: `margin-left:${t.depth * 18}px` }, `${MARK[t.status] || "○"} ${t.num}. ${t.title}`,
      t.finding ? h("span", { class: "muted" }, " — " + t.finding.slice(0, 160)) : "")));
}
