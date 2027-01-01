// How it uses mouse and keyboard at one place: a program, his browser, one website (core/manner.py). The same rows as "Using programs with a window", each with "as everywhere" on top.
import { h } from "./api.js";
import { info, st } from "./opts.js";

const PERSON = { way: "human", path: "person", spot: "random", type: "person" }, FAST = { way: "any", path: "jump", spot: "middle", type: "quick" }, NONE = { pace: "", speed: "", least: "", most: "", enter: "" };
const is = (own, set) => Object.entries(set).every(([k, v]) => own[k] === v) && Object.keys(own).length === 4;
const kind = ({ put, clip, ...own }) => !Object.keys(own).length ? "" : is(own, PERSON) ? "person" : is(own, FAST) ? "fast" : "own";
const KINDS = { person: "Like a person", fast: "The fastest", own: "Your own choice" };
/** For the line under a name. */
export const said = (own) => { const k = kind(own || {}); return k ? `mouse and typing: ${KINDS[k].toLowerCase()}` : ""; };
const shown = new Set(), general = (id) => st.data.groups.flatMap((g) => g.items).find((x) => x.id === id);

/** own: what is set there; wider: what counts for it otherwise (the browser, for a website), else the general settings; put({name: value}): "" = as everywhere. */
export function manner(own, wider, put, where) {
  const items = st.data.groups.find((g) => g.id === "input").items.filter((x) => x.id !== "input.quiet"), now = kind(own), more = shown.has(where) || now === "own";
  const usual = (x) => { const k = x.id.slice(6), v = wider?.[k] ?? x.value; return x.type === "choice" ? x.choices.find((c) => c[0] === v)?.[1] : `${v}${x.unit ? ` ${x.unit}` : ""}`; };
  const type = own.type || wider?.type || items.find((x) => x.id === "input.type").value, human = (own.way || wider?.way) === "human";
  const counts = (k) => k === "speed" ? type !== "quick" && type !== "range" || human : k === "least" || k === "most" ? type === "range" : true;
  const as = wider ? "As for all websites" : "As everywhere";
  const line = (label, help, control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, label), help ? info(help) : ""), control);
  const list = (k, label, usual_, choices) => h("select", { "aria-label": `${label}, ${where}`, onchange: (e) => put({ [k]: e.target.value }) }, h("option", { value: "" }, `${as} (${usual_})`), choices.map(([v, t]) => h("option", { value: v, selected: v === own[k] }, t)));
  const one = (x) => { const k = x.id.slice(6); return line(x.label, x.help, x.type === "choice" ? list(k, x.label, usual(x), x.choices) : h("input", { type: "number", min: x.min, max: x.max, step: "any", value: own[k] ?? "", placeholder: usual(x), "aria-label": `${x.label}, ${where}`, onchange: (e) => put({ [k]: e.target.value }) })); };
  items.push({ id: "input.enter", label: "New line", help: "Shift+Enter makes a new line nearly everywhere and sends nothing. In Word and Excel the app takes Enter by itself.", type: "choice", value: "shift", choices: [["shift", "Shift+Enter"], ["enter", "Enter"], ["space", "A blank"]] });
  const on = general("typist.paste")?.value === "all" ? "On" : "Off", clip = line("Type my clipboard", "Ctrl+V types the clipboard letter by letter here, in place of pasting it.", list("clip", "Type my clipboard", wider?.clip ? { on: "On", off: "Off" }[wider.clip] : on, [["on", "On"], ["off", "Off"]]));
  return [line("Mouse and typing", "Like a person: the mouse goes there in a bend, clicks another spot each time, and it types letter by letter with uneven pauses. The fastest: buttons are pressed and boxes filled in one go. What you say in a chat (\"like a human\") counts before this.",
    h("select", { "aria-label": `Mouse and typing, ${where}`, onchange: (e) => { const v = e.target.value; if (v === "own") { shown.add(where); return put({}); } shown.delete(where); const none = Object.fromEntries(Object.keys({ ...PERSON, ...NONE }).map((k) => [k, ""])); put({ ...none, ...(v === "person" ? PERSON : v === "fast" ? FAST : {}) }); } },
      h("option", { value: "" }, as), ["fast", "person", "own"].map((k) => h("option", { value: k, selected: k === (more ? "own" : now) }, k === "own" ? "Choose each thing\u2026" : KINDS[k])))),
  ...(more ? [...items.filter((x) => counts(x.id.slice(6))).map(one)] : []), clip];
}
