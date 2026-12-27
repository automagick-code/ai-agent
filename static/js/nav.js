// The menu of the settings: ONE list of groups with their pages, no tabs on top (his word, 12-26 22:53). The open group shows its pages below its name. A new page = one line: [name, view, page inside of the view, what it is for, the long explanation behind its i].
import { h, $ } from "./api.js";
import { setFind } from "./tools.js";
import { info } from "./opts.js";

const workshop = document.body.dataset.copy === "workshop";
export const NAV = [
  ["General", [["Updates and start", "settings", "", "New versions, starting with Windows, messages, storage, backup."], ["Appearance", "look", "", "Size, colors and fonts."], ["Keys", "keys", "", "The keys of outside services.", "A key is locked by Windows for your user on this PC and is never shown again. The model never sees one."]]],
  ["Models", [["Model settings", "model-settings", "", "How each model on this PC is loaded, its speed test, and what it is good at."], ["Model library", "models", "", "The models on this PC, and more of them from Hugging Face."], ["Connections", "tools", "links", "This model for other programs, or the model of another program for Symphony."]]],
  ["Chat", [["Prompt", "chat-settings", "", "What the model reads at the start of every chat: its role, and your notes.", "The instruction text at the start of every chat. Your folders and the notes below are added after it; Preview shows all of it. Variables you can use: {folders} {start}."], ["Roles", "best", "", "Who does what: the model and the job flow for each kind of work."], ["Voice", "tools", "voice", "Speaking to the model, and hearing its answers."]]],
  ["Jobs", [["What it did", "tools", "day", "One day at a time: jobs, chats, files, and what waits for you."], ["Job flows", "tools", "flows", "Your own step by step instructions, and how the app does each kind of work.", "A flow is a long instruction with a name. Start it here, say \"do the flow NAME\" in a chat, put it on a timer, or name it in a contact's instructions. The model writes flows too: say \"make a workflow for \u2026\", and \"keep it\" when it works."], ["Planning", "tools", "plans", "When a plan is made and when it waits for you."], ["Research", "tools", "research", "Looking something up in depth.", "Fill the form in and the app writes the request. You can also just say \"do research on \u2026\" in a chat; add \"a little\", \"in-depth\", \"read 25 pages\" or \"at most 30 minutes\" when you want more or less than usual."],
    ["Timed jobs", "tools", "timers", "Done later, or again and again.", "You can also just say it in a chat: \"remind me at 5\", \"every Monday at 9 look for news about X\". As long as a timer is set, the app stays open in the background when you close its window, without the model loaded. If the PC was off, it is done once when the app runs again. Nobody is there to click Allow, so what needs your yes is not done, and you are told."], ["Phone", "tools", "phone", "Talk to your agent when you are out.", "Write to your agent from anywhere, and let it write to you. Everything here is off until you switch it on. The PC has to be on and awake, and Symphony has to run; its window may be closed. What you may do from outside is less than at the PC: see the table below."], ["Projects", "tools", "projects", "What the model is told about each project.", "What the model is told about a project at the start of every new chat there. The model writes it when you press the button, from what is in the folder then. When the folder has changed much since, make it again. Your own text is never overwritten without asking."]]],
  ["Permissions", [["What it may do", "tools", "rules", "Commands, files and folders, and what may leave this PC.", "The app reads commands and the scripts they start to see what they do. That catches mistakes, not every trick."], ["Undo and trash", "tools", "copies", "Undo, protected files, and what was deleted."], ["Waiting for you", "tools", "list", "What it wanted to do and may not decide alone.", "Allow runs it now. The model hears your answer with your next message in that chat."]]],
  ["Computer use", [["Browser", "tools", "browser", "Working on websites with your logins, and what goes into forms there.", "The model works in the browser you use every day, in tabs of its own (the green group \"Agent\"), with your logins and extensions. You can watch. For a new website it asks in the chat, or you just tell it there; this page is only to look and to change your mind."], ["Passwords", "passwords", "", "Kept by the app, typed by the app, never seen by the model.", "A password the app makes up for a new account is kept by itself. What you type into websites yourself is not taken over: put those in here, or leave them to your browser, the model can use both. The model never sees a password."], ["Programs", "tools", "programs", "Mouse and keyboard in the programs of this PC.", "Whether the model may use a program's window: click, type, press its buttons. Your browser has its own page. Starting a program with a command stands under Permissions."]]],
  ["Tools", [["Tools", "tools", "tools", "What the model can use. Click the name of one: everything that can be set for it stands there.", "Off = not in the prompt at all. On a tool's own page: its settings, your own words for it, a job flow, and its cards, that is what the app and the model learned about it."], ["Lessons", "tools", "lessons", "What it learned from its mistakes."], ["Videos", "tools", "videos", "What is there twice, what your videos are about, sorting them, and cutting clips.", "You can do all of this in a chat too: \"look for copies in D:\\Videos\", \"what is this video about\", \"make a clip of the part about the drill\". Your videos are never changed. Nothing is moved or deleted without your click or your yes. Clips and lists go into the folder videos of the project."]]],
  ...(workshop ? [["Bench", [["Bench", "tools", "bench", "Tests with the real model."]]]] : []),
];
const last = {};                                       // group -> the page he had open there
let open = "General", go = () => {};

const same = (t, view, sub) => t[1] === view && t[2] === (sub || "");
export function init(show) {
  go = show;
  const find = h("input", { type: "search", class: "chat-find", placeholder: "Search the settings", "aria-label": "Search the settings, also in their explanations", oninput: (e) => { setFind(e.target.value); if (e.target.value.trim()) go("tools", "find"); else go(...NAV[0][1][0].slice(1, 3)); find.focus(); } });
  $("settingsNav").replaceChildren(find, h("nav", { class: "nav", id: "navList" }));
  draw();
}

/** view, sub: where he is. */
function draw(view = "", sub = "") {
  $("navList").replaceChildren(...NAV.flatMap(([group, pages]) => [
    h("button", { type: "button", class: "nav-item nav-group" + (group === open ? " open" : ""), "data-page": group, "aria-expanded": String(group === open), onclick: () => { $("settingsNav").querySelector("input").value = ""; go(...(last[group] || pages[0]).slice(1, 3)); } }, group),
    ...(group === open && pages.length > 1 ? pages.map((t) => h("button", { type: "button", class: "nav-item nav-sub" + (same(t, view, sub) ? " active" : ""), "data-sub": t[0], onclick: () => go(t[1], t[2] || undefined) }, t[0])) : [])]));
}

/** From another page: a group and the name of its page. */
export const show = (group, name) => { const page = NAV.find(([g]) => g === group)?.[1].find((t) => t[0] === name); if (page) go(page[1], page[2] || undefined); };

export function paint(view, sub = "") {
  const at = NAV.find(([, pages]) => pages.some((t) => same(t, view, sub))), page = at?.[1].find((t) => same(t, view, sub));
  if (at) { open = at[0]; last[at[0]] = page; }
  draw(view, sub);
  $("pageTitle").classList.toggle("hidden", !page);
  if (page) $("pageTitle").replaceChildren(h("h1", {}, page[0], page[4] ? info(page[4]) : ""), h("div", { class: "muted" }, page[3]));
}
