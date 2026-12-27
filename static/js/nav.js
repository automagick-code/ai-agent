// The menu of the settings: ONE list of groups with their pages, no tabs on top (his word, 12-26 22:53). The open group shows its pages below its name. A new page = one line: [name, view, page inside of the view, what it is for].
import { h, $ } from "./api.js";
import { setFind } from "./tools.js";

const workshop = document.body.dataset.copy === "workshop";
export const NAV = [
  ["General", [["Updates and start", "settings", "", "New versions, starting with Windows, messages, storage."], ["Appearance", "look", "", "Size, colors and fonts."], ["Keys", "keys", "", "The keys of outside services."]]],
  ["Models", [["Model settings", "model-settings", "", "How each model on this PC is loaded. Below: the speed test, and what each model is good at."], ["Model library", "models", "", "The models on this PC, and more of them from Hugging Face."], ["Engine and folders", "engine", "", "The program that runs the models, and where things are."]]],
  ["Chat", [["Prompt", "chat-settings", "", "What the model reads at the start of every chat: its role, and your notes."], ["Roles", "best", "", "Who does what: the model and the job flow for each kind of work, and who is asked for help."], ["Voice", "tools", "voice", "Speaking to the model, and hearing its answers."]]],
  ["Jobs", [["Job flows", "tools", "flows", "Your own step by step instructions, and how the app does each kind of work."], ["Planning", "tools", "plans", "When a plan is made and when it waits for you."], ["Research", "tools", "research", "Looking something up in depth."],
    ["Timed jobs", "tools", "timers", "Done later, or again and again."], ["Projects", "tools", "projects", "What the model is told about each project."]]],
  ["Permissions", [["What it may do", "tools", "rules", "Commands, files and folders, and what may leave this PC."], ["Copies and trash", "tools", "copies", "Undo, and what was deleted."], ["Waiting for you", "tools", "list", "What it wanted to do and may not decide alone."]]],
  ["Computer use", [["Browser", "tools", "browser", "Working on websites with your logins, and what goes into forms there."], ["Passwords", "passwords", "", "Kept by the app, typed by the app, never seen by the model."], ["Programs", "tools", "programs", "Mouse and keyboard in the programs of this PC."]]],
  ["Tools", [["Tools", "tools", "tools", "What the model can use. Open one to change what it is told, its cards and its job flow."], ["Lessons", "tools", "lessons", "What it learned from its mistakes."], ["Web search", "tools", "web", "Where it searches, and in which order."], ["Commands", "tools", "run", "How commands are run."], ["MCP servers", "tools", "mcp", "Tools made by others."]]],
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

export function paint(view, sub = "") {
  const at = NAV.find(([, pages]) => pages.some((t) => same(t, view, sub))), page = at?.[1].find((t) => same(t, view, sub));
  if (at) { open = at[0]; last[at[0]] = page; }
  draw(view, sub);
  $("pageTitle").classList.toggle("hidden", !page);
  if (page) $("pageTitle").replaceChildren(h("h1", {}, page[0]), h("div", { class: "muted small" }, page[3]));
}
