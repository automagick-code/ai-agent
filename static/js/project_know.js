// Page Jobs, Projects, in a project: what belongs to it alone, and only here (his word 01-02 00:33): its notes (notes.js), job flows (project_flows.js), timed jobs (tools_timers.js), roadmap (roadmaps.js), jobs, learned commands, tools, and what he allowed in it (core/know.py). They go with the project when it is deleted.
import { api, h } from "./api.js";
import { openChat } from "./chat.js";
import { ask } from "./dialog.js";
import { notesList } from "./notes.js";
import { info } from "./opts.js";
import { projectFlows } from "./project_flows.js";
import { projectRoadmap } from "./roadmaps.js";
import { openTool } from "./tools.js";
import { projectTimers } from "./tools_timers.js";
import { learnedRows, testRows } from "./tools_learned.js";

export function knows(p, tell) {
  const rest = h("div", {});
  const job = (j) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("div", {}, j.what), h("div", { class: "muted small" }, j.open ? `${j.done} of ${j.total} steps done${j.next ? `. Next: ${j.next}` : ""}` : "done")),
    h("button", { type: "button", class: "btn small", onclick: async () => { try { await openChat({ chat: j.chat, old: true }); } catch (e) { tell(e.message, true); } } }, "Open the chat"));
  const post = (at, body) => async () => { try { await api(at, body); await look(); } catch (e) { tell(e.message, true); } };
  const tool = (t) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, t.name), t.about ? info(t.about) : ""), h("button", { type: "button", class: "btn small", onclick: () => openTool(t.name) }, "Open"));
  const allowed = (r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, r.answer === "never" ? "Never ask: " : "", r.label), h("button", { type: "button", class: "btn small", onclick: async () => await ask("Take this back? It asks again then.", "Take back") && post("/api/grants", { drop: r.id })() }, "Remove"));
  const fold = (title, help, rows) => h("details", { class: "perm-card" }, h("summary", {}, title, info(help)), ...rows);
  const look = async () => {
    try {
      const d = await api(`/api/projects/know?project=${p.id}`), open = d.jobs.filter((j) => j.open).length;
      const draw = () => rest.replaceChildren(
        d.jobs.length ? fold(`Jobs (${d.jobs.length}${open ? `, ${open} open` : ""})`, "What was done in the chats of this project, step by step. The newest first.", d.jobs.map(job)) : "",
        d.learned.length ? fold(`Commands it learned (${d.learned.length})`, "A command failed here and another form of it worked. The right form is used by itself, in this project only.", learnedRows(d.learned, draw, look, tell)) : "",
        d.tests.length ? fold("Test command", "How the tests of this project are run.", testRows(d.tests, (body) => post("/api/tools/card", body)())) : "",
        d.tools.length ? fold(`Tools (${d.tools.length})`, "Tools the agent made for this project. Other chats do not have them.", d.tools.map(tool)) : "",
        d.allowed.length ? fold(`Allowed here (${d.allowed.length})`, "What you allowed with \"In this project\", or never want to be asked about here.", d.allowed.map(allowed)) : "");
      draw();
    } catch (e) { rest.replaceChildren(h("p", { class: "warn" }, e.message)); }
  };
  look();
  return h("div", { class: "proj-know" }, notesList(p.id), projectFlows(p, tell), projectTimers(p, tell), projectRoadmap(p, tell), rest);
}
