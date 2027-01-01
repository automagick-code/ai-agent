// The menu of the settings: ONE list of groups with their pages, no tabs on top (his word, 12-26 22:53). The open group shows its pages below its name. A new page = one line: [name, view, page inside of the view, what it is for, the long explanation behind its i].
import { h, $ } from "./api.js";
import { setFind } from "./tools.js";
import { info } from "./opts.js";
import { mark } from "./help.js";
import * as arrange from "./arrange.js";

const workshop = document.body.dataset.copy === "workshop";
export const NAV = [
  ["General", [["Updates and start", "settings", "", "New versions, starting with Windows, messages, backup, storage: how long copies and the trash are kept."], ["Appearance", "look", "", "Size, colors and fonts."]]],
  ["Security", [["Connections", "keys", "", "Every model and service Symphony can reach, each set up once.", "Set a connection up here once: its address and its key. Who uses it, and when, stands under Chat, Roles. A key is locked by Windows for your user on this PC and is never shown again. The model never sees one."], ["Trusted connections", "tools", "phone", "Who may give your agent orders from outside, and what is allowed from there.", "Write to your agent from anywhere, and let it write to you. Everything here is off until you switch it on. The PC has to be on and awake, and Symphony has to run; its window may be closed."], ["Passwords", "passwords", "", "Kept by the app, typed by the app, never seen by the model.", "A password the app makes up for a new account is kept by itself. What you type into websites yourself is not taken over: put those in here, or leave them to your browser, the model can use both. The model never sees a password."]]],
  ["Permissions", [["Permissions", "tools", "rules", "What the model may do by itself, when it asks you, and what can be undone.", "The app reads commands and the scripts they start to see what they do. That catches mistakes, not every trick."]]],
  ["Models", [["Model management", "tools", "manage", "Which models to keep, the race for better ones, their settings and speed.", "Which to keep, new ones tried against yours, the settings their makers advise, and the speed test. What each model is good at: Tests. Searching and downloading: Model library. How one is loaded, setting by setting: Model settings."], ["Tests", "tools", "tests", "What each model is good at: every question, the right answer, and what each model said."], ["Model settings", "model-settings", "", "How each model on this PC is loaded, setting by setting."], ["Model library", "models", "", "The models on this PC, and more of them from Hugging Face."]]],
  ["Chat", [["Roles", "best", "", "What your model is told, for each kind of work, and when it gets help.", "A role is a text for the model, with a job flow and a model if you like, and a rule for when it counts. The main role is told at the start of every chat. Click a name: everything about that role stands there."], ["Voice", "tools", "voice", "Speaking to the model, and hearing its answers."]]],
  ["Jobs", [["Activity", "tools", "activity", "What the agent did on this PC, and what is worth a look.", "The app writes this down itself, the moment it happens, and builds the sentences of the diary from it. The model has no part in it. Red: it counts (paying, sending, deleting, an account, a file outside its folders); a click on it shows the step. What you do yourself is not in it. \"This is fine\" makes such a thing routine from then on. What a program does by itself after it was started is only seen in the folders the app watches."], ["Results", "tools", "results", "What your timed jobs found, all in one place.", "Each run leaves one entry: what it found, with price and address, or that there was nothing. The same goes to your phone when the job is set to that. The long answer stands behind \"All it wrote\"."], ["Job flows", "tools", "flows", "Your own step by step instructions, and how the app does each kind of work.", "A flow is a long instruction with a name. Start it here, say \"do the flow NAME\" in a chat, put it on a timer, or name it in a contact's instructions. The model writes flows too: say \"make a workflow for \u2026\", and \"keep it\" when it works."], ["Planning", "tools", "plans", "The plan of the job now, and the roadmap: big things for later.", "A plan is made for the job you give it now, step by step, and stands beside the chat. The roadmap is a list for each project of big things you want LATER; nothing of it is done before you say so. In a chat: \"put it on the roadmap\", and later \"let's do the one about \u2026\"."], ["Research", "tools", "research", "Looking something up in depth.", "Fill the form in and the app writes the request. You can also just say \"do research on \u2026\" in a chat; add \"a little\", \"in-depth\", \"read 25 pages\" or \"at most 30 minutes\" when you want more or less than usual."], ["Timed jobs", "tools", "timers", "Done later, or again and again.", "You can also just say it in a chat: \"remind me at 5\", \"every Monday at 9 look for news about X\". As long as a timer is set, the app stays open in the background when you close its window, without the model loaded. If the PC was off, it is done once when the app runs again. Nobody is there to click Allow, so what needs your yes is not done, and you are told."], ["Projects", "tools", "projects", "What the model is told about each project.", "What the model is told about a project at the start of every new chat there. The model writes it when you press the button, from what is in the folder then. When the folder has changed much since, make it again. Your own text is never overwritten without asking."]]],
  ["Computer use", [["Browser", "tools", "browser", "Working on websites with your logins, and what goes into forms there.", "The model works in the browser you use every day, in tabs of its own (the green group \"Agent\"), with your logins and extensions. You can watch. For a new website it asks in the chat, or you just tell it there; this page is only to look and to change your mind."], ["Programs", "tools", "programs", "Mouse and keyboard in the programs of this PC.", "Whether the model may use a program's window: click, type, press its buttons. Your browser has its own page. Starting a program with a command stands under Permissions."], ["Ways", "tools", "ways", "What it tries first, and what then when that fails.", "For reading a page, searching, pressing on a website and for programs: the order, each way on or off, and ways of your own. Everywhere, or apart for one project, program or website. How the mouse moves and how text is typed stands at each program and website."]]],
  ["Tools", [["Tools", "tools", "tools", "What the model can use. Click the name of one: everything that can be set for it stands there.", "Off = not in the prompt at all. On a tool's own page: its settings, your own words for it, a job flow, and its cards, that is what the app and the model learned about it."]]],
  ...(workshop ? [["Bench", [["Bench", "tools", "bench", "Tests with the real model."]]]] : []),
];
const last = {};                                       // group -> the page he had open there
let open = "General", go = () => {};

const same = (t, view, sub) => t[1] === view && t[2] === (sub || "");
export function init(show) {
  go = show;
  const find = h("input", { type: "search", class: "chat-find", placeholder: "Search the settings", "aria-label": "Search the settings, also in their explanations", oninput: (e) => { setFind(e.target.value); if (e.target.value.trim()) go("tools", "find"); else go(...NAV[0][1][0].slice(1, 3)); find.focus(); } });
  $("settingsNav").replaceChildren(find, h("nav", { class: "nav", id: "navList" }));
  arrange.setMenu(() => NAV);
  draw();
}

let at = ["", ""];
/** view, sub: where he is. The order is his (arrange.js); while he arranges, every group is open and has arrows. */
function draw(view = at[0], sub = at[1]) {
  at = [view, sub];
  const now = arrange.menu(NAV), all = arrange.mode.on, arrows = (name, move) => (all ? h("span", { class: "arr-nav" }, [["\u2191", -1, "up"], ["\u2193", 1, "down"]].map(([sign, by, way]) => h("button", { type: "button", class: "link", "aria-label": `Move ${way} in the menu: ${name}`, onclick: (e) => { e.stopPropagation(); move(by); } }, sign))) : "");
  const line = (item, more, what, group, before) => { if (!all) return item; const el = h("div", { class: "arr-line", draggable: "true" }, item, more); el.ondragstart = (e) => { e.stopPropagation(); held = what; e.dataTransfer.setData("text/plain", ""); }; el.ondragover = (e) => { if (held && !(held.group && before)) e.preventDefault(); }; el.ondrop = (e) => { e.preventDefault(); const w = held; held = null; if (w) arrange.dropMenu(now, w, group, before); }; return el; };
  $("navList").replaceChildren(...now.flatMap(([group, pages, own]) => [
    line(h("button", { type: "button", class: "nav-item nav-group" + (group === open || all ? " open" : ""), "data-page": group, "aria-expanded": String(group === open || all), onclick: () => { $("settingsNav").querySelector("input").value = ""; const t = last[group] && pages.includes(last[group]) ? last[group] : pages[0]; if (t) go(...t.slice(1, 3)); } }, group),
      [arrows(group, (by) => arrange.moveGroup(now, group, by)), own && all ? h("button", { type: "button", class: "link", "aria-label": `Remove the group ${group}`, title: "Remove; its pages go back", onclick: () => arrange.dropGroup(now, group) }, "\u00d7") : ""], { group }, group, ""),
    ...(all || group === open && pages.length > 1 ? pages.map((t) => line(h("button", { type: "button", class: "nav-item nav-sub" + (same(t, view, sub) ? " active" : ""), "data-sub": t[0], onclick: () => go(t[1], t[2] || undefined) }, t[0]), arrows(t[0], (by) => arrange.movePage(now, t[0], by)), { page: t[0] }, group, t[0])) : [])]));
}
let held = null;
export const again = () => { const g = arrange.menu(NAV).find(([, pages]) => pages.some((t) => same(t, ...at))); if (g) open = g[0]; draw(); };

/** From another page: a group and the name of its page. */
export const show = (_group, name) => { const page = NAV.flatMap(([, pages]) => pages).find((t) => t[0] === name); if (page) go(page[1], page[2] || undefined); };

export function paint(view, sub = "") {
  const g = arrange.menu(NAV).find(([, pages]) => pages.some((t) => same(t, view, sub))), page = g?.[1].find((t) => same(t, view, sub));
  if (g) { open = g[0]; last[g[0]] = page; }
  draw(view, sub);
  $("pageTitle").classList.toggle("hidden", !page);
  if (page) $("pageTitle").replaceChildren(h("h1", {}, page[0], page[4] ? info(page[4]) : "", mark(page[0])), h("div", { class: "muted" }, page[3]));
  arrange.here(view, sub);
}
