// Goal and task list above the chat (Advanced memory), and "What the model sees".
import { api, h } from "./api.js";
import { copyButton } from "./copybtn.js";

const MARK = { done: "✓", active: "▶" };
let shown = "";

async function refresh(chatId) {
  const panel = document.getElementById("goalPanel");
  const id = chatId();
  let data = { goal: "", tasks: [] };
  if (id) {
    try { data = await api("/api/goal?chat=" + encodeURIComponent(id)); } catch { return; }
  }
  const on = data.on === true;
  panel.classList.toggle("hidden", !on);
  const next = JSON.stringify([id, data]);
  if (next === shown) return;   // don't redraw (keeps scrolling and selection)
  shown = next;
  const newGoal = h("button", { type: "button", class: "btn small", onclick: async () => { await api("/api/goal/new", { chat: id }); refresh(chatId); } }, "New goal");
  const older = id && on ? (await api("/api/goals").catch(() => ({ goals: [] }))).goals.filter((g) => g.open && g.title !== data.goal) : [];
  const resume = older.length ? h("select", { class: "btn small", title: "Pick up an unfinished job in this chat", onchange: async (e) => {
    await api("/api/goal/resume", { chat: id, goal: Number(e.target.value) });
    refresh(chatId);
  } }, h("option", { value: "" }, "Resume…"), older.map((g) => h("option", { value: g.id }, g.title.slice(0, 60)))) : "";
  const pick = data.goal ? h("select", { class: "btn small", title: "The project this chat is in. Change it if it is wrong.", onchange: async (e) => {
    await api("/api/goal/project", { chat: id, name: e.target.value });
    refresh(chatId);
  } }, data.project ? "" : h("option", { value: "", selected: true }, "No project"),
    (data.projects || []).map((n) => h("option", { value: n, selected: n === data.project }, "Project: " + n))) : "";
  panel.replaceChildren(
    h("div", { class: "goal-head" }, pick, h("b", {}, data.goal ? "Goal: " + data.goal.slice(0, 140) : "No goal yet. Your next message becomes the goal."), resume, data.goal ? newGoal : ""),
    ...data.tasks.map((t) => h("div", { class: "goal-task gt-" + t.status, style: `margin-left:${t.depth * 18}px` }, `${MARK[t.status] || "○"} ${t.num}. ${t.title}`, t.finding ? h("span", { class: "muted" }, " — " + t.finding.slice(0, 120)) : "")));
}

async function showSent() {
  const { text } = await api("/api/lastsent");
  const box = h("dialog", { class: "seen" });
  box.append(h("div", { class: "goal-head" }, h("b", {}, "What the model saw last"), copyButton(text),
    h("button", { type: "button", class: "btn small", onclick: () => box.remove() }, "Close")), h("pre", {}, text));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

export function init(chatId) {
  document.getElementById("seenBtn").onclick = () => showSent().catch(() => {});
  setInterval(() => refresh(chatId), 1000);
}
