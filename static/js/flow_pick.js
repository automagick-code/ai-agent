// "Follow this job flow": the same small choice at a tool, at the web search and at a role (core/flows.py, uses).
import { api, h } from "./api.js";

let d = null, asked = null;
export const forgetFlowUse = () => { d = null; asked = null; };
export const flowUse = () => d;
/** redraw once when it is there. */
export function needFlows(redraw) { if (!d) asked ||= api("/api/flow-use").then((got) => { d = got; redraw(); }).catch(() => {}); return d; }

export function flowPick(place, redraw, tell) {
  if (!needFlows(redraw)) return "";
  const now = d.uses[place] || "";
  return h("label", { class: "voice-model" }, h("span", { class: "small" }, "Job flow"), h("select", { "aria-label": "Job flow for this", title: "A flow from the page Jobs, Job flows. The model follows it whenever this is used.", onchange: async (e) => {
    try { d = await api("/api/flow-use", { place, name: e.target.value }); } catch (err) { tell(err.message, true); }
    redraw();
  } }, h("option", { value: "" }, d.names.length ? "none" : "none (make one under Jobs)"), d.names.map((n) => h("option", { value: n, selected: n === now }, n))));
}
