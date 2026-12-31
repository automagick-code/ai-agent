// WORKING IN HIS BROWSER NEEDS THE EXTENSION (his word 12-30 20:51): as long as it was never connected, everything that hangs on it is gray and says why, with the way to set it up.
import { h } from "./api.js";
import { st } from "./opts.js";
import { show } from "./nav.js";

export const WHY = "Needs Symphony's small extension in Brave, Chrome or Edge. Not in Firefox.";
/** new = never connected on this PC, closed = it was, there = it answers now. */
export const isNew = (state = st.data?.extension) => state === "new";
const PAGES = [["Brave", "brave://extensions"], ["Chrome", "chrome://extensions"], ["Edge", "edge://extensions"]];

/** A small line for places outside of the page Browser. */
export const setItUp = () => h("span", { class: "answer-wrap" }, h("span", { class: "muted small" }, "Not set up yet"), h("button", { type: "button", class: "btn small", title: WHY, onclick: () => show("Computer use", "Browser") }, "Set it up"));

/** The steps, on the page Browser. */
export function steps(folder, { look, tell, again }) {
  const copy = (text, label) => h("button", { type: "button", class: "btn small", onclick: () => navigator.clipboard.writeText(text).then(() => tell("Copied.")) }, label);
  const list = h("ol", { class: "small setup-steps" },
    h("li", {}, "Open this address in your browser: ", PAGES.flatMap(([name, at]) => [copy(at, `Copy for ${name}`), " "])),
    h("li", {}, "Switch on \"Developer mode\" on that page. In Edge it stands at the left."),
    h("li", {}, "Press \"Load unpacked\" and pick this folder: ", h("code", {}, folder), " ", copy(folder, "Copy the folder's name")));
  const foot = h("p", { class: "muted small" }, "The browser warns that it can read websites. It talks to nothing but Symphony on this PC, and only goes where you let it.");
  if (again) return h("details", {}, h("summary", { class: "small" }, "Is it open, but not connected? Put the extension in again"), list, foot);
  return h("div", { class: "perm-card setup-card" }, h("b", {}, "First put the extension into your browser (once, about a minute)"), h("p", { class: "small" }, `${WHY} Until then the settings below are gray; searching and reading web pages work without it.`), list,
    h("div", { class: "row" }, h("span", { class: "muted small", role: "status" }, "Symphony notices by itself when it is there."), h("button", { type: "button", class: "btn small", onclick: look }, "Look again")), foot);
}

/** Gray and not to be pressed. */
export const gray = (off, ...rows) => (off ? h("fieldset", { class: "not-yet", disabled: true, title: "First put the extension into your browser, see above." }, rows) : rows);
