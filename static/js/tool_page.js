// ONE PLACE FOR A TOOL (his word 12-27 11:52): click its name on the page Tools, and everything that can be set for it stands there. A tool with settings of its own = one line in SETTINGS; one that has a whole page elsewhere = one line in ELSEWHERE.
import { h } from "./api.js";
import { st, head, groups, pills, row, save } from "./opts.js";
import { toolCards } from "./tool_open.js";
import { openCard } from "./tools_card.js";
import { placesBox } from "./places.js";
import { videosTab } from "./videos.js";
import { lessonsTab, boxState } from "./lessons.js";
import { show } from "./nav.js";
import { isNew, setItUp } from "./browser_setup.js";
import { titleOf, textsOf } from "./tool_texts.js";

export const RESEARCH = ["web.deep_pages", "web.deep_minutes", "web.research"];
/** One switch, not two: these are only there while a setting of their own is on. The switch of the tool moves both. */
const MASTER = { sandbox: "box.on", video: "video.on", browser: "browser.on", lesson: "learn.lessons" };
const ELSEWHERE = { browser: ["Computer use", "Browser"], computer: ["Computer use", "Programs"], timer: ["Jobs", "Timed jobs"], roadmap: ["Jobs", "Planning"], phone: ["Security", "Trusted connections"], note: ["Chat", "Roles"], undo: ["Permissions", "Permissions"], ask_contact: ["Security", "Connections"], ask_for_help: ["Chat", "Roles"], web_fetch: ["Tools", "Tools", "web_search"] };
const value = (id) => st.data.groups.flatMap((g) => g.items).find((x) => x.id === id)?.value;

const SETTINGS = {
  sandbox: (draw) => [boxState(draw, groups(["box"], ["box.on"], false))],
  web_search: (draw, tell) => [...placesBox(draw, tell), ...groups(["web"], RESEARCH, false)],
  run_command: () => groups(["run"], [], false),
  video: (draw, tell) => videosTab(draw, tell, groups(["video"], ["video.on"], false)),
  lesson: (draw, tell) => lessonsTab(draw, tell, groups(["learn"], ["learn.lessons"], false)),
};
export const canSet = (name) => name in SETTINGS || name in ELSEWHERE;

/** The app's own doors: the model needs them to reach a function of the app (his word 12-27 13:10: they are no tools to choose from). They stand folded at the bottom; what they do is set up where the thing itself stands. */
export const DOORS = ["ask_for_help", "ask_contact", "roadmap", "note", "timer", "setting", "search_chats", "picture", "phone", "tool"];

/** On, Ask, Off (and When named for tools the agent made). */
export function toolSwitch(t) {
  if (t.name === "browser" && isNew()) return setItUp();
  const master = MASTER[t.name], off = master && value(master) === false;
  const states = [["on", "On"], ["ask", "Ask"], ["off", "Off"]];
  return pills(t.kind === "built in" ? states : [["named", "When named"], ...states], off ? "off" : t.state, (v) => save({ ["tool." + t.name]: master && v === "off" ? "on" : v, ...(master ? { [master]: v !== "off" } : {}) }), t.name);
}

let kept = { name: "", el: null };
export const forgetTool = () => { kept = { name: "", el: null }; };

/** The page of one tool. back: to the list; remove: only for tools the agent made. */
export function toolPage(t, { draw, tell, again, back, open, remove }) {
  if (kept.name !== t.name) { kept = { name: t.name, el: toolCards(t, again, openCard) }; }
  const to = ELSEWHERE[t.name], button = (label, onclick) => h("button", { type: "button", class: "btn small", onclick }, label);
  return [h("div", { class: "row tool-back" }, button("\u2190 All tools", back)), head(titleOf(t.name), remove ? button("Remove this tool", remove) : "", textsOf(t).join(" ")),
    h("div", { class: "perm-card" }, row("Use it", "", toolSwitch(t)), to ? row("Its settings", "", button(to[2] ? `Open ${to[2]}` : `Open ${to[0]}, ${to[1]}`, () => (to[2] ? open(to[2]) : show(to[0], to[1])))) : "",
      t.kind === "built in" ? row("What the model is told", t.about, "") : ""),
    ...(SETTINGS[t.name] ? SETTINGS[t.name](draw, tell) : []), kept.el];
}
