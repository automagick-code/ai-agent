// Which project a chat belongs to: the list above the plan, and the project's jobs in an empty chat (web/api_projects.py, core/project_jobs.py).
import { api, h, $ } from "./api.js";
import { ask, askText } from "./dialog.js";
import { openMore } from "./project_more.js";
import * as roadmap from "./roadmap.js";

let data = null, chat = "", asked = 0, trouble = "";
let current = () => "", redraw = () => {}, say = () => {};

export function init(chatId, again, speak) {
  current = chatId; redraw = again; say = speak;
  $("modeChip").onclick = async () => {
    const live = data?.trial;
    if (!await ask(live ? "Go live?\n\nFrom your next message on, jobs work in your real folder Projects, with the planner and all that was built. Chats that began in a test keep their test folder."
      : "Back to testing?\n\nFrom your next message on, jobs work in the test folder, and a copy of the chat is kept there to be looked at.")) return;
    try { await api("/api/tools", { set: { "keep.trial": !live } }); trouble = ""; } catch (e) { trouble = e.message; }
    read();
  };
  $("projectPick").onchange = async (e) => {
    const value = e.target.value;
    if (value === "more") { paint(); return openMore(() => data, send, () => trouble || data.said || "Saved."); }
    if (value !== "new") return send({ project: value === "" ? null : Number(value) });
    const name = await askText("Name of the new project");
    paint();
    if (name?.trim()) send({ make: name.trim() });
  };
}

/** The chat on the screen. fresh: ask again, something may have changed. */
export function show(id, fresh = false) {
  if (id === chat && data && !fresh) return paint();
  chat = id;
  trouble = "";
  read();
}

async function read() {
  const mine = ++asked;
  try {
    const got = await api("/api/projects?chat=" + encodeURIComponent(chat));
    if (mine !== asked) return;
    const jobs = JSON.stringify([data?.jobs, data?.now]);
    data = got;
    paint();
    if (jobs !== JSON.stringify([data.jobs, data.now])) redraw();
  } catch { /* the list stays as it was */ }
}

async function send(body) {
  const id = chat || current();
  if (!id) { trouble = "Write something first, then choose the project."; paint(); return false; }
  asked++;
  let ok = false;
  try { data = await api("/api/projects", { chat: id, ...body }); trouble = ""; ok = true; } catch (e) { trouble = e.message; }
  paint();
  redraw();
  return ok;
}

function paint() {
  const el = $("projectPick");
  if (!data) return;
  const now = data.now == null ? "" : String(data.now), mode = $("modeChip");
  mode.classList.toggle("hidden", !data.can_make);
  mode.classList.toggle("test", data.trial);
  mode.textContent = data.trial ? "Testing" : "Live";
  mode.title = data.trial ? "Jobs work in the test folder. Click to go live." : "Jobs work in your real folder. Click to go back to testing.";
  el.replaceChildren(h("option", { value: "", selected: !now }, "No project"),
    ...data.projects.map((p) => h("option", { value: String(p.id), selected: String(p.id) === now }, p.name)),
    data.can_make ? h("option", { value: "new" }, "New project\u2026") : "", h("option", { value: "more" }, data.now == null ? "Use projects\u2026" : "About this project\u2026"));
  el.value = now;
  el.classList.toggle("on", Boolean(now));
  $("chatHint").textContent = trouble;
  roadmap.show(chat, data.now, data.roadmap);
}

/** For an empty chat: what is open in this project, and what was done. */
export function jobs() {
  if (!data?.jobs?.length || data.own) return "";
  const go = async (j) => { if (await send({ take: j.chat })) say("go on"); };
  const day = (j) => new Date(j.at * 1000).toLocaleDateString([], { day: "numeric", month: "short" });
  return h("div", { class: "project-jobs" }, h("h3", {}, "In this project"),
    ...data.jobs.slice(0, 6).map((j) => h("div", { class: "project-job" },
      h("div", {}, h("div", { class: "project-what" }, j.what), h("div", { class: "muted small" }, j.open ? `${j.done} of ${j.total} steps done \u00b7 next: ${j.next} \u00b7 ${day(j)}` : `finished \u00b7 ${day(j)}`)),
      j.open ? h("button", { type: "button", class: "btn small", onclick: () => go(j) }, "Go on here") : "")));
}
