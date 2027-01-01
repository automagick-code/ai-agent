// The pages that draw themselves from the server's list of settings (core/options.py): Voice, Permissions, Browser, Tools, Planning, Bench. Which page shows what stands in PAGES; the menu is nav.js.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { st, load, onDraw, tell, save, saveOld, pills, row, head, info, groups, found, control } from "./opts.js";
import { rulesTab, forgetKept } from "./perms.js";
import { toolPage, toolSwitch, forgetTool, RESEARCH, DOORS } from "./tool_page.js";
import { forgetFlowUse, needFlows } from "./flow_pick.js";
import { forgetSend } from "./send_out.js";
import { forgetActs } from "./act_row.js";
import { titleOf, textsOf } from "./tool_texts.js";
import { addForm } from "./tools_card.js";
import { learnedRows, programList, testRows, twinRows } from "./tools_learned.js";
import { projectTab } from "./tools_lists.js";
import { benchTab } from "./tools_bench.js";
import { researchTab } from "./tools_research.js";
import { timersTab, forgetTimers } from "./tools_timers.js";
import { roadmapsTab, forgetRoadmaps } from "./roadmaps.js";
import * as chat from "./chat.js";
import { mcpTab, forgetMcp } from "./tools_mcp.js";
import { browserTab, forgetBrowser } from "./tools_browser.js";
import { gray, isNew } from "./browser_setup.js";
import { forgetLessons } from "./lessons.js";
import { flowsTab, forgetFlows } from "./flows.js";
import { forgetPlaces } from "./places.js";
import { formsTab, forgetForms } from "./formsites.js";
import { voicePage } from "./voice.js";
import { talkingBox } from "./roles.js";
import { awakeRow } from "./awake.js";
import { home as arrangeHome } from "./arrange.js";
import { phoneTab, forgetPhone } from "./phone.js";
import { myVoice } from "./my_voice.js";
import { programsTab, forgetPrograms } from "./tools_programs.js";
import { forgetVideos } from "./videos.js";
import { activityTab, forgetActivity } from "./activity.js";
import { waysTab, forgetWays } from "./ways.js";
import { manageTab, forgetManage } from "./manage.js";
import { testsTab, forgetTests } from "./tests.js";
import { list as commandList } from "./voice_help.js";
import { redList } from "./activity_red.js";
import { resultsTab, forgetResults } from "./results.js";

const PAGES = {
  rules: () => rulesTab(),
  voice: () => [...(voiceTop ||= voicePage(tell)).slice(0, 2), ...(mineTop ||= myVoice()), ...groups(["mine"], ["mine.strict"], false), ...voiceTop.slice(2), ...groups(["voice"], ["voice.model", "voice.file", "voice.second"]), ...groups(["stay"]), (awake ||= awakeRow(tell)), ...(talkTop ||= talkingBox(tell)), head("Voice commands", "", "Everything you can say. By voice: \"voice commands help\", or \"voice commands help delete\" for one subject."), (saidTop ||= h("details", { class: "perm-card" }, h("summary", {}, "Show them all"), commandList()))],
  browser: () => [...browserTab(draw, tell), ...[gray(isNew(), head("Forms", "", "What the model fills into forms on websites, and what is remembered for that."), ...formsTab(draw, tell, groups(["forms"], [], false)))].flat()],
  flows: () => flowsTab(draw, tell), programs: () => programsTab(draw, tell, groups(["input", "typist"])),
  tools: () => (at === MCP ? mcpPage() : opened() ? toolPage(opened(), { draw, tell, again, open: openIt, back: () => openIt(""), remove: opened().kind === "built in" ? null : removeIt }) : toolsTab()),
  research: () => [...[researchTab(draw, tell)].flat(), head("Settings", ""), ...groups(["web"], st.data.groups.find((g) => g.id === "web").items.map((s) => s.id).filter((id) => !RESEARCH.includes(id)), false)],
  phone: () => phoneTab(draw, tell), activity: () => [...activityTab(), ...redList(tell), ...groups(["activity"])], results: () => resultsTab(draw, tell), manage: () => manageTab(tell), tests: () => testsTab(),
  ways: () => waysTab(draw, tell), timers: () => timersTab(draw, tell), projects: () => projectTab(tell),
  plans: () => [...roadmapsTab(draw, tell), ...groups(["plan"])], bench: () => benchTab(draw, tell), find: () => found(find),
};
const MCP = "mcp servers";
let at = "";                                             // the tool that is open on the page Tools, "" = the list
const opened = () => at && st.data.tools.find((t) => t.name === at);
const place = { top: 0, open: new Set() };              // where he was in the list, and what he had unfolded: when he comes back from a tool it is all the same (12-27)
const view_ = () => document.querySelector("#view-tools");
function openIt(name) { if (!at) place.top = view_().scrollTop; at = name; forgetTool(); st.said = ""; draw(); view_().scrollTop = name ? 0 : place.top; }
const fold = (key, props, title, ...inside) => h("details", { ...props, open: place.open.has(key), ontoggle: (e) => { if (e.target.open) place.open.add(key); else place.open.delete(key); } }, h("summary", { class: props.quiet || "" }, ...[title].flat()), ...inside);
const removeIt = async () => { const name = at; if (await ask(`Remove the tool ${name}?`)) { at = ""; try { const { said } = await api("/api/tools/card", { op: "remove_made", name }); await load(); tell(said); } catch (e) { tell(e.message, true); } } };
const mcpPage = () => [h("div", { class: "row tool-back" }, h("button", { type: "button", class: "btn small", onclick: () => openIt("") }, "\u2190 All tools")), head("MCP servers", "", "An MCP server is a pack of tools made by other people. Three steps: paste what its web page gives, press Add, press Start. Its tools then stand under it. New tools begin with Ask."),
  ...groups(["mcp"], ["mcp.seconds", "mcp.most", "mcp.start", "mcp.words"], false), ...[mcpTab(draw, tell, pills)].flat(), head("Limits for all servers", ""), ...groups(["mcp"], ["mcp.on"], false)];
let tab = "rules", find = "", voiceTop = null, mineTop = null, saidTop = null, talkTop = null, awake = null;           // voiceTop: kept while the page is open, else every switch would ask the lists again

export function init() { onDraw(draw); }
export const onHide = () => { forgetManage(); forgetTests(); };
export const setFind = (text) => { find = text; };
const OLD = { copies: "rules", list: "rules", race: "manage" };          // pages that are parts of another one now
const again = async () => { await load(); draw(); };

export async function onShow(_state, sub) {
  sub = OLD[sub] || sub;
  onDraw(draw);                                       // General and Keys draw themselves with the same settings: the page that is open gets the word
  const back = sub === "tools" && Boolean(at);         // from the page of a tool, also by the menu
  if (sub === "tools") { at = ""; forgetTool(); }
  if (sub && sub !== tab) { tab = sub; st.said = ""; document.querySelector("#view-tools").scrollTop = 0; }
  voiceTop = null; mineTop = null; saidTop = null; talkTop = null; awake = null; forgetResults(); forgetPhone(); forgetKept(); forgetManage(); forgetTests(); forgetPrograms(); forgetWays(); forgetLessons(); forgetFlowUse(); forgetSend(); forgetActs(); forgetFlows(); forgetPlaces(); forgetForms(); forgetMcp(); forgetTimers(); forgetRoadmaps(); forgetBrowser(); forgetVideos(); forgetActivity();
  if (!st.data) st.said = "Loading\u2026";
  draw();                                             // what was there last time stands there at once
  if (back) view_().scrollTop = place.top;
  await again();
}

// ---------- Tools ----------
const row_ = (name, help, control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, name, h("div", { class: "muted small" }, help)), h("span", { class: "answer-wrap" }, control));
const settingControl = (id) => control(st.data.groups.flatMap((g) => g.items).find((x) => x.id === id));
function toolsTab() {
  const used = needFlows(draw)?.uses || {};
  const one = (t) => {
    const [line, more] = textsOf(t), cards = t.cards.length, codeOff = t.name === "code" && st.old.coding_help === "off";
    const behind = [more, t.calls ? `It worked in ${t.works}% of the last ${t.calls} uses.` : "", cards ? `${cards} card${cards > 1 ? "s" : ""} with what was learned about it.` : "", used[`tool:${t.name}`] ? `It follows the job flow "${used[`tool:${t.name}`]}".` : ""].filter(Boolean).join(" ");
    return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-label": `Set up ${titleOf(t.name)}`, onclick: () => openIt(t.name) }, titleOf(t.name)), behind ? info(behind) : "",
      h("div", { class: "muted small" }, codeOff ? "Off now, because Coding help below is off." : line)), h("span", { class: "answer-wrap" }, toolSwitch(t)));
  };
  const drop = async (body) => { try { const { said } = await api("/api/tools/card", body); await load(); tell(said); } catch (e) { tell(e.message, true); } };
  const clear = (label, text, body) => h("button", { type: "button", class: "link", onclick: async () => await ask(text) && drop(body) }, label);
  const own = st.data.tools.filter((t) => t.kind !== "built in");
  const add = fold("add", { class: "perm-card" }, "Add a tool", row("The agent makes one", "Say what it is to do; the agent writes it and tries it.", h("button", { type: "button", class: "btn small", onclick: () => chat.fill("Make a tool that ") }, "Describe it")),
    row("A script or command I have", "The agent looks at it and makes a tool out of it.", h("button", { type: "button", class: "btn small", onclick: () => chat.fill("Make a tool out of this script or command: ") }, "Name it")),
    row("From an MCP server", "A pack of tools made by other people.", h("button", { type: "button", class: "btn small", onclick: () => openIt(MCP) }, "Set it up")));
  const doors = st.data.tools.filter((t) => DOORS.includes(t.name));
  return [add, head("Built in", ""), h("div", { class: "perm-card" }, st.data.tools.filter((t) => t.kind === "built in" && !DOORS.includes(t.name)).map(one)),
    head("Made by others", ""), h("div", { class: "perm-card" }, row_(h("button", { type: "button", class: "link tool-name", onclick: () => openIt(MCP) }, "MCP servers"), "Packs of tools made by other people.", settingControl("mcp.on"))),
    head(`Made by the agent (${own.length})`, own.length ? clear("Remove all", `Remove all ${own.length} tools the agent made?`, { op: "remove_made" }) : "", "It makes one when you ask for a tool in the chat, else it has to ask you there first. When named = off, except in a chat where you write its name, and in the chat it was made for."), h("div", { class: "perm-card" }, twinRows(st.data.twins, st.data.joined, drop), own.length ? own.map(one) : h("div", { class: "muted small pad-y" }, "None yet.")),
    head("Extra help", ""), h("div", { class: "perm-card" },
      row("Coding help", "Instructions for code work, plus the tool called code (below). Auto: the tool is there, the instructions only come along when the work is code. Off: both are off.", pills([["auto", "Auto"], ["on", "Always"], ["off", "Off"]], st.old.coding_help, (v) => saveOld({ coding_help: v }))),
      row("Run the tests after changes", "Only where a project already has Python tests: runs them before and after the model changes code, and what it broke it has to fix. It makes no tests itself.", pills([[true, "On"], [false, "Off"]], st.old.check_edits, (v) => saveOld({ check_edits: v })))),
    fold("learned", { class: "perm-card" }, `What it learned (${st.data.learned.length})`, h("p", { class: "muted small" }, "How a file or program is started so that it works, and the forms that failed. The app puts the right form in by itself. After 30 days, or when the file or program has changed, a form that failed gets a new try."), st.data.learned.length ? clear("Forget all", "Forget everything it learned from wrong commands?", { op: "forget_learned" }) : "", testRows(st.data.tests, drop), st.data.tests.length && !st.data.learned.length ? "" : learnedRows(st.data.learned, draw, again, tell), st.data.programs.length ? programList(st.data.programs, again, fold) : ""),
    fold("doors", { quiet: "muted small" }, [`The app's own functions (${doors.length})`, info("Your model uses these to reach parts of the app when you ask for them: a note, a timer, the roadmap, help. They are set up where the thing itself stands. Off = it can not do that any more.")], h("div", { class: "perm-card" }, doors.map(one))),
    head("Add to a card yourself", ""), h("div", { class: "perm-card" }, addForm(st.data.tools, async (body) => {
      try { const out = await api("/api/tools/add", body); st.data = await api("/api/tools"); tell(out.said); } catch (e) { tell(e.message, true); }
    }))];
}

function draw() {
  const view = document.querySelector("#view-tools"), page = view.querySelector(".page"), top = view.scrollTop;
  if (view.classList.contains("hidden")) return;
  arrangeHome();
  const note = h("p", { class: (st.bad ? "warn" : "note") + (st.said ? "" : " hidden") }, st.said);
  page.replaceChildren(note, ...(st.data && st.old ? [PAGES[tab]()].flat() : []));
  view.scrollTop = top;
}
