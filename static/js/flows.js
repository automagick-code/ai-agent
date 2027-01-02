// Page "Job flows": his own long instructions with a name, and how the app does each kind of step, with his additions (core/flows.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head, info } from "./opts.js";
import { modelPick } from "./model_pick.js";
import * as chat from "./chat.js";
import { teachPart } from "./teach.js";

const unfolded = new Set();
let d = null, draft = null;                             // draft: { was, name, text } while one is written
export const forgetFlows = () => { d = null; };
const button = (label, onclick, more = "", title = "") => h("button", { type: "button", class: "btn small " + more, onclick, ...(title ? { title } : {}) }, label);
const EMPTY = "What it is for, in one line.\n\n1. Do this.\n2. Then that. Exact commands, names and folders help.\n3. Ask NAME (a contact) what it thinks of the result.\n4. Run the tool NAME.\n5. At the end: what I should get, and where.";
const KIND = { look: "Look into something", research: "Research", choose: "Choose between things", get_ready: "Get something ready or install it", coding: "Coding", write: "Writing", run: "Do something with files or programs", workflow: "Work out a new flow", use: "Use a flow" };

export function flowsTab(redraw, tell) {
  if (!d) { api("/api/flows").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026")]; }
  const send = async (body) => { try { d = await api("/api/flows", body); draft = null; tell(""); return true; } catch (e) { tell(e.message, true); return false; } };
  const change = (f) => { draft = { was: f.name, name: f.name, text: f.text }; redraw(); const box = document.querySelector(".flow-edit"); box?.scrollIntoView({ block: "center" }); box?.querySelector("textarea").focus({ preventScroll: true }); };
  const copy = async (f) => { if (!await send({ copy: f.path })) return; const mine = d.flows.find((x) => x.name === d.made); if (mine) change(mine); tell("This is your copy. The original stays as it is."); };
  const start = (f) => { if (!chat.start(`Do the job flow "${f.name}".`)) tell("The model is not ready yet. The message waits in the message box.", true); };
  const editor = () => {
    const name = h("input", { value: draft.name, placeholder: "Name, such as: weekly report", "aria-label": "Name of the flow", oninput: (e) => { draft.name = e.target.value; } });
    const text = h("textarea", { rows: 16, "aria-label": "The steps", style: "width:100%", placeholder: EMPTY, oninput: (e) => { draft.text = e.target.value; } }, draft.text);
    return h("div", { class: "perm-card pad flow-edit" }, h("div", { class: "row wrap" }, name), text, h("div", { class: "row" }, button("Keep", () => send({ save: draft }), "primary"), button("Cancel", () => { draft = null; redraw(); })));
  };
  const one = (f) => h("details", { class: "flow", open: unfolded.has(f.path), ontoggle: (e) => { if (e.target.open) unfolded.add(f.path); else unfolded.delete(f.path); } }, h("summary", {}, h("b", {}, f.name), h("span", { class: "muted small" }, `  ${f.text.split("\n")[0].replace(/^#+\s*/, "").slice(0, 110)}${f.own ? "" : `  \u00b7 of the project ${f.project}`}`)), h("pre", {}, f.text),
    h("div", { class: "row wrap" }, button("Start it in a new chat", () => start(f), "primary"), f.own ? button("Change", () => change(f)) : button("Make my own copy to change", () => copy(f), "", "Runs nothing. Makes a copy that you can change and use in every project. The original stays."),
      f.own ? button("Delete", async () => await ask(`Delete the flow ${f.name}? It goes to the app's trash.`) && send({ remove: f.name })) : "",
      h("label", { class: "voice-model" }, h("span", { class: "small" }, "Model"), modelPick(d.here, d.models[f.name] || "", async (key) => { await send({ model: { name: f.name, key } }); redraw(); }), info("Loaded before this flow begins. Afterwards the one from before comes back. A timed job with a model of its own keeps that one."))));
  const kind = (k) => { const box = h("textarea", { rows: k.adds ? 4 : 2, "aria-label": `Your additions for ${KIND[k.id] || k.id}`, placeholder: "Your additions, for example: always keep my file names as they are", style: "width:100%", onchange: () => send({ kind: k.id, text: box.value }) }, k.adds);
    return h("details", { class: "flow", open: Boolean(k.adds) }, h("summary", {}, h("b", {}, KIND[k.id] || k.id), h("span", { class: "muted small" }, k.adds ? "  with your additions" : "")), h("div", { class: "muted small" }, `Taken when ${k.when}.`), h("ol", { class: "small" }, k.steps.map((s) => h("li", {}, s))), box); };
  return [...teachPart(redraw, tell, () => { d = null; redraw(); }), head("Your flows", draft ? "" : button("New flow", () => { draft = { was: "", name: "", text: "" }; redraw(); }, "primary")),
    draft ? editor() : "", h("div", { class: "perm-card" }, d.flows.length ? d.flows.map(one) : h("div", { class: "muted small pad-y" }, "None yet.")), d.elsewhere ? h("p", { class: "muted small" }, `${d.elsewhere} more belong to one project. They stand there: Jobs, Projects.`) : "",
    head("How the app does each kind of work", "", "The planner cuts a job into steps of these kinds and puts these instructions in. What you write below one is added to it, in every job. Research has a page of its own, where you can change the whole text."),
    h("div", { class: "perm-card" }, d.kinds.map(kind))];
}
