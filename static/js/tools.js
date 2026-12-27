// The pages that draw themselves from the server's list of settings (core/options.py): Voice, Permissions, Browser, Tools, Planning, Bench. Which page shows what stands in PAGES; the menu is nav.js.
import { api, h } from "./api.js";
import { st, load, onDraw, tell, save, saveOld, pills, row, head, groups, found } from "./opts.js";
import { rulesTab, copiesTab } from "./perms.js";
import { sendTab } from "./leaves.js";
import { openCard, addForm } from "./tools_card.js";
import { learnedRows, programList } from "./tools_learned.js";
import { listTab, projectTab } from "./tools_lists.js";
import { benchTab } from "./tools_bench.js";
import { researchTab } from "./tools_research.js";
import { timersTab, forgetTimers } from "./tools_timers.js";
import { mcpTab, forgetMcp } from "./tools_mcp.js";
import { browserTab, forgetBrowser } from "./tools_browser.js";
import { lessonsTab, forgetLessons, boxState } from "./lessons.js";
import { flowsTab, forgetFlows } from "./flows.js";
import { placesBox, forgetPlaces } from "./places.js";
import { formsTab, forgetForms } from "./formsites.js";
import { voicePage } from "./voice.js";
import { programsTab, forgetPrograms } from "./tools_programs.js";

const RESEARCH = ["web.deep_pages", "web.deep_minutes", "web.research"];
const PAGES = {
  rules: () => rulesTab(), send: () => sendTab(tell), copies: () => copiesTab(tell), list: () => listTab(st.data.held, (held) => { st.data.held = held; draw(); }, tell),
  voice: () => [...(voiceTop ||= voicePage(tell)), ...groups(["voice"], ["voice.model"])],
  browser: () => browserTab(draw, tell, groups(["browser"], [], false)),
  lessons: () => lessonsTab(draw, tell, groups(["learn"], [], false)),
  forms: () => formsTab(draw, tell, groups(["forms"], [], false)), flows: () => flowsTab(draw, tell), programs: () => programsTab(draw, tell, groups(["input"])),
  tools: () => toolsTab(), web: () => [...placesBox(draw, tell), ...groups(["web"], ["web.tavily", "web.brave", ...RESEARCH])], research: () => [...[researchTab(draw, tell, () => {})].flat(), head("How research is done", ""), ...groups(["web"], st.data.groups.find((g) => g.id === "web").items.map((s) => s.id).filter((id) => !RESEARCH.includes(id)), false)], run: () => [...groups(["run", "box"]), boxState(draw)],
  timers: () => timersTab(draw, tell), mcp: () => [...[mcpTab(draw, tell, pills)].flat(), ...groups(["mcp"])], projects: () => projectTab(tell),
  plans: () => groups(["plan"]), bench: () => benchTab(draw, tell), find: () => found(find),
};
let tab = "rules", find = "", voiceTop = null;           // voiceTop: kept while the page is open, else every switch would ask the lists again

export function init() { onDraw(draw); }
export const setFind = (text) => { find = text; };
const again = async () => { await load(); draw(); };

export async function onShow(_state, sub) {
  onDraw(draw);                                       // General and Keys draw themselves with the same settings: the page that is open gets the word
  if (sub && sub !== tab) { tab = sub; st.said = ""; document.querySelector("#view-tools").scrollTop = 0; }
  voiceTop = null; forgetPrograms(); forgetLessons(); forgetFlows(); forgetPlaces(); forgetForms(); forgetMcp(); forgetTimers(); forgetBrowser();
  if (!st.data) st.said = "Loading\u2026";
  draw();                                             // what was there last time stands there at once
  await again();
}

// ---------- Tools ----------
function toolsTab() {
  const state = [["on", "On"], ["ask", "Ask"], ["off", "Off"]], made = [["named", "When I name it"], ...state];
  const one = (t) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, t.name), h("span", { class: "muted small" }, t.calls ? `  works ${t.works}% of the last ${t.calls}` : "", t.name === "code" ? "  part of Coding help above" + (st.old.coding_help === "off" ? ": off now" : "") : ""),
    h("div", { class: "muted small clamp", title: t.about }, t.about),
    t.cards.length ? h("div", { class: "row card-links" }, t.cards.map((c) => h("button", { type: "button", class: "btn small", onclick: () => openCard(c.id, again) },
      `Card v${c.version} · ${c.where}` + (c.status === "trial" ? ` · on trial ${c.good}/${c.good + c.bad}` : "")))) : ""),
  h("span", { class: "answer-wrap" }, pills(t.kind === "built in" ? state : made, t.state, (v) => save({ ["tool." + t.name]: v })),
    t.kind === "built in" ? "" : h("button", { type: "button", class: "btn small", onclick: () => confirm(`Remove the tool ${t.name}?`) && drop({ op: "remove_made", name: t.name }) }, "Remove")));
  const drop = async (body) => { try { const { said } = await api("/api/tools/card", body); await load(); tell(said); } catch (e) { tell(e.message, true); } };
  const clear = (label, ask, body) => h("button", { type: "button", class: "link", onclick: () => confirm(ask) && drop(body) }, label);
  const own = st.data.tools.filter((t) => t.kind !== "built in");
  return [h("p", { class: "muted small" }, "Off = not in the prompt at all. A card holds what is known about a tool: rules, corrections, settings. Open it to see every version and go back to an older one."),
 head("Extra help", ""), h("div", { class: "perm-card" },
      row("Coding help", "Instructions for code work, plus the tool called code (below). Auto: the tool is there, the instructions only come along when the work is code. Off: both are off.", pills([["auto", "Auto"], ["on", "Always"], ["off", "Off"]], st.old.coding_help, (v) => saveOld({ coding_help: v }))),
      row("Run the tests after changes", "Only where a project already has Python tests: runs them before and after the model changes code, and what it broke it has to fix. It makes no tests itself.", pills([[true, "On"], [false, "Off"]], st.old.check_edits, (v) => saveOld({ check_edits: v })))),
    head(`What it learned (${st.data.learned.length})`, st.data.learned.length ? clear("Forget all", "Forget everything it learned from wrong commands?", { op: "forget_learned" }) : ""), h("div", { class: "perm-card" }, learnedRows(st.data.learned, draw, again, tell), st.data.programs.length ? programList(st.data.programs, again) : ""),
    head(`Made by the agent (${own.length})`, own.length ? clear("Remove all", `Remove all ${own.length} tools the agent made?`, { op: "remove_made" }) : ""), h("div", { class: "perm-card" }, h("div", { class: "muted small" }, "It makes one when you ask for a tool in the chat, else it has to ask you there first. When I name it = off, except in a chat where you write its name, and in the chat it was made for."), own.map(one)),
    head("Built in", ""), h("div", { class: "perm-card" }, st.data.tools.filter((t) => t.kind === "built in").map(one)),
    head("Add to a card yourself", ""), h("div", { class: "perm-card" }, addForm(st.data.tools, async (body) => {
      try { const out = await api("/api/tools/add", body); st.data = await api("/api/tools"); tell(out.said); } catch (e) { tell(e.message, true); }
    }))];
}

function draw() {
  const view = document.querySelector("#view-tools"), page = view.querySelector(".page"), top = view.scrollTop;
  if (view.classList.contains("hidden")) return;
  const note = h("p", { class: (st.bad ? "warn" : "note") + (st.said ? "" : " hidden") }, st.said);
  page.replaceChildren(note, ...(st.data && st.old ? [PAGES[tab]()].flat() : []));
  view.scrollTop = top;
}
