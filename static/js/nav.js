// The menu of the settings: one list. A new page = one line here: [name, tabs]; a tab = [name, view, page inside of the view tools.js].
import { h, $ } from "./api.js";
import { setFind } from "./tools.js";

const workshop = document.body.dataset.copy === "workshop";
export const NAV = [
  ["General", [["General", "settings"], ["Storage", "storage"]]],
  ["Appearance", [["Appearance", "look"]]],
  ["Models", [["Settings", "model-settings"], ["Hub", "models"], ["Which for what", "best"], ["Speed and versions", "engine"]]],
  ["Chat", [["Roles", "chat-settings"], ["Planning", "tools", "plans"], ["Notes", "notes"], ["Outside models", "outside"]]],
  ["Voice", [["Voice", "tools", "voice"]]],
  ["Permissions", [["What it may do", "tools", "rules"], ["What may leave the PC", "tools", "send"], ["Copies and trash", "tools", "copies"], ["Waiting for you", "tools", "list"]]],
  ["Browser, programs", [["Your browser", "tools", "browser"], ["Other programs", "tools", "programs"]]],
  ["Tools", [["Tools", "tools", "tools"], ["Web search", "tools", "web"], ["Commands", "tools", "run"], ["Timed jobs", "tools", "timers"], ["MCP servers", "tools", "mcp"], ["Project sheets", "tools", "projects"]]],
  ["Keys", [["Keys", "keys"]]],
  ...(workshop ? [["Bench", [["Bench", "tools", "bench"]]]] : []),
];
const last = {};                                       // page -> the tab he had open there

/** go(view, sub): app.js. Draws the menu; paint(view, sub) marks where he is. */
export function init(go) {
  const find = h("input", { type: "search", class: "chat-find", placeholder: "Search the settings", "aria-label": "Search the settings, also in their explanations", oninput: (e) => { setFind(e.target.value); if (e.target.value.trim()) go("tools", "find"); else go(...NAV[0][1][0].slice(1)); find.focus(); } });
  $("settingsNav").replaceChildren(find, h("nav", { class: "nav" }, NAV.map(([name, tabs]) => h("button", { type: "button", class: "nav-item", "data-page": name, onclick: () => { find.value = ""; go(...(last[name] || tabs[0]).slice(1)); } }, name))));
  $("subTabs").onclick = (e) => { const b = e.target.closest("button"); if (b) go(b.dataset.view, b.dataset.sub || undefined); };
}

export function paint(view, sub = "") {
  const at = NAV.find(([, tabs]) => tabs.some((t) => t[1] === view && (t[2] || "") === sub));
  document.querySelectorAll("#settingsNav .nav-item").forEach((b) => { b.classList.toggle("active", b.dataset.page === at?.[0]); });
  const strip = $("subTabs"), tabs = at && at[1].length > 1 ? at[1] : [];
  strip.classList.toggle("hidden", !tabs.length);
  strip.replaceChildren(...tabs.map((t) => h("button", { type: "button", class: "sub-tab" + (t[1] === view && (t[2] || "") === sub ? " selected" : ""), "data-view": t[1], "data-sub": t[2] || "" }, t[0])));
  if (at) last[at[0]] = at[1].find((t) => t[1] === view && (t[2] || "") === sub);
}
