// How it uses mouse and keyboard at one place: a program, his browser, one website (core/manner.py). The same rows as "Using programs with a window", each with "as everywhere" on top.
import { h } from "./api.js";
import { info, st } from "./opts.js";

const PICK = { "": { way: "", type: "" }, any: { way: "any", type: "quick" }, hands: { way: "hands", type: "" }, natural: { way: "natural", type: "" } };      // Instant fills boxes at once too; Natural always types
const general = (id) => st.data.groups.flatMap((g) => g.items).find((x) => x.id === `input.${id}` || x.id === `voice.${id}` || x.id === id);
const called = (x, v) => x.choices.find((c) => c[0] === v)?.[1] || "", word = (id, v) => called(general(id), v);
/** For the line under a name. */
export const said = (own) => (own?.way ? `mouse and typing: ${word("way", own.way).toLowerCase()}` : own?.type ? `typing: ${word("type", own.type).toLowerCase()}` : "");

/** own: what is set there; wider: what counts for it otherwise (the browser, for a website), else the general settings; put({name: value}): "" = as everywhere. */
export function manner(own, wider, put, where) {
  const up = (k) => wider?.[k] ?? general(k).value, now = (k) => own[k] || up(k), natural = now("way") === "natural";
  const clip = general("typist.paste")?.value === "all" ? "on" : "off", clips = (own.clip || wider?.clip || clip) === "on", typed = natural || now("type") !== "quick";
  const as = wider ? "As for all websites" : "As everywhere";
  const line = (label, help, control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, label), help ? info(help) : ""), control);
  const list = (label, help, value, usual, choices, set) => line(label, help, h("select", { "aria-label": `${label}, ${where}`, onchange: (e) => set(e.target.value) }, h("option", { value: "" }, usual ? `${as} (${usual})` : as), choices.map(([v, t]) => h("option", { value: v, selected: v === value }, t))));
  const way = general("way"), type = general("type"), speed = general("speed"), put_ = general("put");
  return [list("Input method", "Instant: buttons are pressed and boxes filled in one go. Mouse and keyboard: straight and quick. Natural: the mouse goes there in a slight bend, clicks another spot each time, and it types letter by letter with random pauses. What you say in a chat (\"in natural mode\") counts before this.",
    own.way, word("way", up("way")), way.choices, (v) => put(PICK[v])),
  natural ? "" : list(type.label, "Instant: a box is filled in one go. Natural: letter by letter with random pauses, for programs and pages that lose letters.", own.type, word("type", up("type")), type.choices, (v) => put({ type: v })),
  typed || clips ? line(speed.label, speed.help, h("input", { type: "number", min: speed.min, max: speed.max, step: "any", value: own.speed ?? "", placeholder: `${up("speed")} ${speed.unit}`, "aria-label": `${speed.label}, ${where}`, onchange: (e) => put({ speed: e.target.value }) })) : "",
  list("New line", "Shift+Enter makes a new line nearly everywhere and sends nothing. In Word and Excel the app takes Enter by itself.", own.enter, { shift: "Shift+Enter", enter: "Enter", space: "A blank" }[wider?.enter || "shift"], [["shift", "Shift+Enter"], ["enter", "Enter"], ["space", "A blank"]], (v) => put({ enter: v })),
  list(put_.label, put_.help, own.put, called(put_, up("put")), put_.choices, (v) => put({ put: v })),
  list("Clipboard typing", "Ctrl+V types the clipboard letter by letter here, in place of pasting it.", own.clip, { on: "On", off: "Off" }[wider?.clip || clip], [["on", "On"], ["off", "Off"]], (v) => put({ clip: v }))];
}
