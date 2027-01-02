// Page Jobs, Projects, in a project: its own job flows (core/flows.py, of_project). One that is used outside of the project too stands on the page Job flows as well (flows.js).
import { api, h } from "./api.js";
import * as chat from "./chat.js";
import { ask } from "./dialog.js";
import { modelPick } from "./model_pick.js";
import { info } from "./opts.js";

const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const unfolded = new Set();

export function projectFlows(p, tell) {
  const box = h("div", {});
  let d = null, edit = null;                           // edit: { path, text } while one is changed
  const send = async (body) => { try { d = await api("/api/flows", { ...body, list: p.id }); edit = null; draw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const start = (f) => { if (!chat.start(`Do the job flow "${f.name}" of the project ${p.name}.`)) tell("The model is not ready yet. The message waits in the message box.", true); };
  const one = (f) => h("details", { class: "flow", open: unfolded.has(f.path), ontoggle: (e) => { if (e.target.open) unfolded.add(f.path); else unfolded.delete(f.path); } },
    h("summary", {}, h("b", {}, f.name), h("span", { class: "muted small" }, `  ${f.text.split("\n")[0].replace(/^#+\s*/, "").slice(0, 110)}`)),
    edit?.path === f.path ? h("div", {}, h("textarea", { rows: 16, style: "width:100%", "aria-label": "The steps", oninput: (e) => { edit.text = e.target.value; } }, edit.text), h("div", { class: "row" }, button("Save", () => send({ write: edit }), "primary"), button("Cancel", () => { edit = null; draw(); })))
      : [h("pre", {}, f.text), h("div", { class: "row wrap" }, button("Start it in a new chat", () => start(f), "primary"), button("Change", () => { edit = { path: f.path, text: f.text }; draw(); }),
        button("Copy for all projects", async () => await send({ copy: f.path }) && tell(`The copy "${d.made}" stands under Jobs, Job flows.`)), button("Delete", async () => await ask(`Delete the flow ${f.name}? It goes to the app's trash.`, "Delete") && send({ away: f.path })),
        h("label", { class: "voice-model" }, h("span", { class: "small" }, "Model"), modelPick(d.here, d.models[f.name] || "", (key) => send({ model: { name: f.name, key } })), info("Loaded before this flow begins. Afterwards the one from before comes back.")))]);
  const draw = () => box.replaceChildren(d.flows.length ? h("details", { class: "perm-card", open: unfolded.has(p.id), ontoggle: (e) => { if (e.target !== e.currentTarget) return; if (e.target.open) unfolded.add(p.id); else unfolded.delete(p.id); } }, h("summary", {}, `Job flows (${d.flows.length})`, info("Step by step instructions that lie in the folder workflows of this project.")), d.flows.map(one)) : "");
  api(`/api/flows?project=${p.id}`).then((got) => { d = got; draw(); }).catch((e) => tell(e.message, true));
  return box;
}
