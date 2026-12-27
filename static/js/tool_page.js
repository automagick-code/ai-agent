// ONE PLACE FOR A TOOL (his word 12-27 11:52): click its name on the page Tools, and everything that can be set for it stands there. A tool with settings of its own = one line in SETTINGS; one that has a whole page elsewhere = one line in ELSEWHERE.
import { h } from "./api.js";
import { st, head, groups, pills, row, save } from "./opts.js";
import { toolCards } from "./tool_open.js";
import { openCard } from "./tools_card.js";
import { boxState } from "./lessons.js";
import { placesBox } from "./places.js";
import { showHelp } from "./outside.js";
import { show } from "./nav.js";

export const RESEARCH = ["web.deep_pages", "web.deep_minutes", "web.research"];
/** One switch, not two: these are only there while a setting of their own is on. The switch of the tool moves both. */
const MASTER = { sandbox: "box.on", video: "video.on", browser: "browser.on", lesson: "learn.lessons" };
const ELSEWHERE = { browser: ["Computer use", "Browser"], computer: ["Computer use", "Programs"], video: ["Tools", "Videos"], lesson: ["Tools", "Lessons"], timer: ["Jobs", "Timed jobs"], phone: ["Jobs", "Phone"], note: ["Chat", "Prompt"], undo: ["Permissions", "Undo and trash"], ask_contact: ["Tools", "Tools", "ask_for_help"], web_fetch: ["Tools", "Tools", "web_search"] };
const value = (id) => st.data.groups.flatMap((g) => g.items).find((x) => x.id === id)?.value;

const help = h("div", {});
const SETTINGS = {
  sandbox: (draw) => [boxState(draw, groups(["box"], ["box.on"], false))],
  web_search: (draw, tell) => [...placesBox(draw, tell), ...groups(["web"], ["web.tavily", "web.brave", ...RESEARCH], false)],
  run_command: () => groups(["run"], [], false),
  ask_for_help: () => [help],
};
export const canSet = (name) => name in SETTINGS || name in ELSEWHERE;

/** On, Ask, Off (and When named for tools the agent made). */
export function toolSwitch(t) {
  const master = MASTER[t.name], off = master && value(master) === false;
  const states = [["on", "On"], ["ask", "Ask"], ["off", "Off"]];
  return pills(t.kind === "built in" ? states : [["named", "When named"], ...states], off ? "off" : t.state, (v) => save({ ["tool." + t.name]: master && v === "off" ? "on" : v, ...(master ? { [master]: v !== "off" } : {}) }), t.name);
}

let kept = { name: "", el: null };
export const forgetTool = () => { kept = { name: "", el: null }; };

/** The page of one tool. back: to the list; remove: only for tools the agent made. */
export function toolPage(t, { draw, tell, again, back, open, remove }) {
  if (kept.name !== t.name) { kept = { name: t.name, el: toolCards(t, again, openCard) }; if (t.name === "ask_for_help") showHelp(help); }
  const to = ELSEWHERE[t.name], button = (label, onclick) => h("button", { type: "button", class: "btn small", onclick }, label);
  return [h("div", { class: "row tool-back" }, button("\u2190 All tools", back)), head(t.name, remove ? button("Remove this tool", remove) : ""),
    h("div", { class: "perm-card" }, row("Use it", t.about, toolSwitch(t)), to ? row("Its settings", "", button(to[2] ? `Open ${to[2]}` : `Open ${to[0]}, ${to[1]}`, () => (to[2] ? open(to[2]) : show(to[0], to[1])))) : ""),
    ...(SETTINGS[t.name] ? SETTINGS[t.name](draw, tell) : []), kept.el];
}
