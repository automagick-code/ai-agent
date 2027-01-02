// Page Jobs, Projects, in a project: what belongs to it alone: its notes (notes.js), its jobs and the commands it learned (core/know.py). They go with the project when it is deleted.
import { api, h } from "./api.js";
import { openChat } from "./chat.js";
import { notesList } from "./notes.js";
import { info } from "./opts.js";
import { learnedRows } from "./tools_learned.js";

export function knows(p, tell) {
  const rest = h("div", {});
  const job = (j) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("div", {}, j.what), h("div", { class: "muted small" }, j.open ? `${j.done} of ${j.total} steps done${j.next ? `. Next: ${j.next}` : ""}` : "done")),
    h("button", { type: "button", class: "btn small", onclick: async () => { try { await openChat({ chat: j.chat, old: true }); } catch (e) { tell(e.message, true); } } }, "Open the chat"));
  const fold = (title, help, rows) => h("details", { class: "perm-card" }, h("summary", {}, title, info(help)), ...rows);
  const look = async () => {
    try {
      const d = await api(`/api/projects/know?project=${p.id}`), open = d.jobs.filter((j) => j.open).length;
      const draw = () => rest.replaceChildren(
        d.jobs.length ? fold(`Jobs (${d.jobs.length}${open ? `, ${open} open` : ""})`, "What was done in the chats of this project, step by step. The newest first.", d.jobs.map(job)) : "",
        d.learned.length ? fold(`Commands it learned (${d.learned.length})`, "A command failed here and another form of it worked. The right form is used by itself, in this project only.", learnedRows(d.learned, draw, look, tell)) : "");
      draw();
    } catch (e) { rest.replaceChildren(h("p", { class: "warn" }, e.message)); }
  };
  look();
  return h("div", { class: "proj-know" }, notesList(p.id), rest);
}
