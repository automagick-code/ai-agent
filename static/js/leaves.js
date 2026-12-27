// Permissions, "What may leave the PC": his own lines about what is not to be sent (core/leave_check.py), and whether outside models may be asked at all (core/outside.py).
import { api, h } from "./api.js";
import { groups, head, row, pills } from "./opts.js";

let out = null, one = "";

export function sendTab(tell) {
  const box = h("div", {});
  const send = async (project, flag, on) => { try { out = await api("/api/outside", { op: "project", project, flag, on }); } catch (e) { tell(e.message, true); } draw(); };
  const flags = (p) => [row("May ask outside models", "For advice when it is stuck, or when you say \"ask NAME\". They answer in text; the work is done here.", pills([[true, "Yes"], [false, "No"]], p.on, (v) => send(p.id, "on", v))),
    ...(p.on ? [row("Show me the text first", "You read exactly what goes out and say yes or no. A text that breaks one of your lines is always shown.", pills([[false, "Yes"], [true, "No"]], p.auto, (v) => send(p.id, "auto", v))),
      row("Lines of my files may go along", "Else it says what is in them in its own words.", pills([[true, "Yes"], [false, "No"]], p.files, (v) => send(p.id, "files", v)))] : [])];
  const draw = () => {
    if (!out) return box.replaceChildren(h("p", { class: "muted small" }, "Loading\u2026"));
    const all = out.projects.find((p) => p.id === "all"), rest = out.projects.filter((p) => p.id !== "all"), mine = rest.find((p) => p.id === one);
    box.replaceChildren(head("Outside models", ""), h("div", { class: "perm-card" }, flags(all)),
      h("details", { class: "perm-card", open: Boolean(mine) }, h("summary", {}, "Otherwise for one project"), h("div", { class: "row pad-y" }, h("select", { "aria-label": "Project", onchange: (e) => { one = e.target.value; draw(); } }, h("option", { value: "" }, "Choose a project"), rest.map((p) => h("option", { value: p.id, selected: p.id === one }, p.name + (p.own ? " (set)" : "")))),
        mine?.own ? h("button", { type: "button", class: "btn small", onclick: () => send(one, "own", false) }, "Same as all others") : ""), mine ? flags(mine) : ""));
  };
  draw();
  api("/api/outside").then((d) => { out = d; draw(); }).catch((e) => tell(e.message, true));
  return [...groups(["send"]), h("p", { class: "muted small" }, "Taken out of every text without your doing: keys, passwords, e-mail addresses, card numbers and your user name."), box];
}
