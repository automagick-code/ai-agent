// Goal and task list above the chat (Long task mode), and "What the model sees".
import { api, h } from "./api.js";
import { copyButton } from "./copybtn.js";

const MARK = { done: "✓", active: "▶" };
let shown = "";

async function refresh(chatId) {
  const panel = document.getElementById("goalPanel");
  const on = document.getElementById("longTask").checked;
  const id = chatId();
  let data = { goal: "", tasks: [] };
  if (on && id) {
    try { data = await api("/api/goal?chat=" + encodeURIComponent(id)); } catch { return; }
  }
  panel.classList.toggle("hidden", !on);
  const next = JSON.stringify([id, data]);
  if (next === shown) return;   // don't redraw (keeps scrolling and selection)
  shown = next;
  const newGoal = h("button", { type: "button", class: "btn small", onclick: async () => { await api("/api/goal/new", { chat: id }); refresh(chatId); } }, "New goal");
  panel.replaceChildren(
    h("div", { class: "goal-head" }, h("b", {}, data.goal ? "Goal: " + data.goal.slice(0, 140) : "No goal yet. Your next message becomes the goal."), data.goal ? newGoal : ""),
    ...data.tasks.map((t) => h("div", { class: "goal-task gt-" + t.status }, `${MARK[t.status] || "○"} ${t.title}`, t.finding ? h("span", { class: "muted" }, " — " + t.finding.slice(0, 120)) : "")));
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
