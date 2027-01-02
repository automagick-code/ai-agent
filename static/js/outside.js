// Parts of the pages Roles and Connections: who is asked outside, and how (models outside, or anything he describes himself). Everything here is off until it is switched on (web/api_outside.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head, info, pills, row as line_, toggle as slide } from "./opts.js";
import { needFlows } from "./flow_pick.js";

const HELP = { helper: "When a step does not work after everything the app tried itself. It gets what the job is, where it breaks and what was tried, and answers with commands to try. The local model does the work and reports back.",
  architect: "When a new job is big enough for a plan. It gets your message and says how it would do it. The local planner then makes its own plan with that advice." };
let data = null, said = "", bad = false, open = "";                 // open: the contact whose card is open

let where = null, one = "";                               // where: the place on the page Roles; one: the project he looks at
let part = "helper";
/** what: helper (whom it asks, and what may go there), architect, contacts. */
export async function showHelp(box, what) {
  where = box; part = what; said = "";
  needFlows(draw);
  try { data = await api("/api/outside"); bad = false; } catch (e) { said = e.message; bad = true; }
  draw();
}

// One after the other. body may be a function: it is made when its turn comes, from what the page knows then, so a quick second click does not undo the first.
let line = Promise.resolve();
const send = (body, wait = "") => (line = line.then(async () => {
  if (wait) { said = wait; bad = false; draw(); }
  try { data = await api("/api/outside", typeof body === "function" ? body() : body); said = data.said || ""; bad = false; } catch (e) { said = e.message; bad = true; }
  draw();
}));

const toggle = (on, label, body, off = false) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: on, disabled: off, onchange: (e) => send({ ...body, on: e.target.checked }) }), h("span", {}, label));
const row = (title, help, ...controls) => line_(title, help, h("span", { class: "answer-wrap" }, controls.flat()));
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

const WAY = "Open https://… with the browser.\nPaste the text into the box for a new question and press the arrow that sends it.\nWait until the answer stands still, then copy all of it.";

const flowOf = (draft) => h("label", { class: "voice-model" }, h("span", { class: "small" }, "Job flow for it"), h("select", { "aria-label": "Job flow for asking", onchange: (e) => { draft.flow = e.target.value; } }, h("option", { value: "" }, "none"), (needFlows(draw)?.names || []).map((n) => h("option", { value: n, selected: n === draft.flow }, n))));

/** One contact: whom to ask, and how. Nothing is kept until he presses Keep. */
function contact(c) {
  const id = c.id || "new", draft = { ...c };
  const input = (key, label, placeholder) => h("input", { value: draft[key] || "", placeholder, "aria-label": label, style: "flex:1;min-width:180px", oninput: (e) => { draft[key] = e.target.value; } });
  const area = (key, label, placeholder, rows) => h("textarea", { rows, placeholder, "aria-label": label, style: "width:100%", oninput: (e) => { draft[key] = e.target.value; } }, draft[key] || "");
  const keep = () => send({ op: "contact", contact: Object.fromEntries(["id", "name", "kind", "about", "first", "service", "model", "paid", "way", "site", "flow"].map((k) => [k, draft[k]])) }).then(() => { if (!bad) { open = ""; draw(); } });
  const how = h("div", {}), line = (...x) => h("div", { class: "row", style: "flex-wrap:wrap" }, x);
  const body = () => how.replaceChildren(...(draft.kind === "way" ? [
    h("div", {}, "The steps", info("Write down every step, as you would tell a person. The local model does exactly this, with all its tools: websites, commands, programs, your job flows (\"do the flow NAME\"), a tool by its name. Many websites of AI services forbid programs in their terms (Perplexity does); then a key is the way that is allowed. You decide that for each contact.")),
    area("way", "How it is asked", WAY, 10), line(flowOf(draft), input("site", "Website", "Its website, such as example.com (so your yes counts there)"))]
    : [line(h("select", { "aria-label": "Service", onchange: (e) => { draft.service = e.target.value; } }, data.services.map((s) => h("option", { value: s.id, selected: s.id === draft.service }, s.name))), input("model", "Model", "name of the model, such as maker/model:free")),
      h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: draft.paid, onchange: (e) => { draft.paid = e.target.checked; } }), h("span", {}, "It may cost money, I want it"))]));
  draft.service ||= data.services[0]?.id || "";
  body();
  return h("details", { class: "perm-card", open: open === id, ontoggle: (e) => { if (e.target.open) open = id; else if (open === id) open = ""; } },
    h("summary", {}, c.id ? h("b", {}, c.name) : "Add a contact", c.id ? h("span", { class: "muted small" }, c.why ? `  not ready: ${c.why}` : `  ready${c.kind === "way" ? ", in the way you wrote down" : c.free ? ", costs nothing" : ""}${c.about ? ` · ${c.about}` : ""}`) : ""),
    line(input("name", "Name", "Name, such as: my big helper"), input("about", "What it is good for", "What it is good for (the model reads this)")),
    h("div", {}, "How it is reached"), pills([["way", "By my own instructions"], ["key", "With a key"]], draft.kind || "key", (v) => { draft.kind = v; body(); }),
    how, h("div", {}, "Said first", info("Before every question; may stay empty. Change it whenever its answers should be different.")), area("first", "Said first", "For example: Answer short, with exact commands for Windows.", 3),
    line(button("Keep", keep, "primary"), c.id ? button("Remove", async () => await ask(`Remove ${c.name}?`) && send({ op: "contact_drop", id: c.id })) : ""));
}

function role(r) {
  const put = (change) => send(() => ({ op: "role", role: r.id, line: change(data.roles.find((x) => x.id === r.id).line.map(({ service, model, paid }) => ({ service, model, paid }))) }));
  const one = (x, n) => {
    const set = (more) => put((rows) => rows.map((y, k) => (k === n ? { ...y, ...more } : y)));
    return h("div", { class: "perm-row" }, h("span", { class: "answer-wrap" }, h("span", { class: "muted small" }, n ? "If it refuses:" : "Asks:"),
      h("select", { "aria-label": "Service", onchange: (e) => set({ service: e.target.value, model: "", paid: false }) }, [...data.contacts, ...data.services].map((s) => h("option", { value: s.id, selected: s.id === x.service }, s.name))),
      x.service.startsWith("contact-") ? "" : h("input", { value: x.model, size: 34, placeholder: x.service === "openrouter" ? "maker/model:free" : "name of the model", "aria-label": "Model", onchange: (e) => set({ model: e.target.value, paid: false }) }),
      x.free || !x.model ? "" : h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: x.paid, onchange: (e) => set({ paid: e.target.checked }) }), h("span", {}, "May cost money, I want it")),
      n ? button("Up", () => put((rows) => { [rows[n - 1], rows[n]] = [rows[n], rows[n - 1]]; return rows; })) : "", button("Remove", () => put((rows) => rows.filter((_, k) => k !== n)))),
    h("span", { class: "muted small" }, x.why ? `Not used: ${x.why}.` : x.service.startsWith("contact-") ? "Ready." : x.free ? "Ready, costs nothing." : "Ready."));
  };
  return [head("Whom it asks outside", "", HELP[r.id]), h("div", { class: "perm-card" }, r.id === "helper" ? (r.line.length ? "" : h("div", { class: "muted small pad-y" }, "Nobody yet: then nothing is sent, and the app does what it does without help.")) : row("Plan advice", r.on && !r.ready ? h("span", {}, "Not ready yet: choose who is asked.") : "Before a big plan is made, the models below are asked how they would do the job. Your model decides what it takes from that.", toggle(r.on, "On", { op: "role", role: r.id })),
    r.line.map(one), r.id === "helper" && r.line.length > 1 ? h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: r.several, onchange: (e) => send({ op: "role", role: r.id, several: e.target.checked }) }), h("span", {}, "Ask all of them at once and compare (not one after the other)")) : "",
      h("div", { class: "row" }, button(r.line.length ? "Add one for when these refuse" : "Choose a model", () => put((rows) => [...rows, { service: data.contacts[0]?.id || "openrouter", model: "", paid: false }])),
      r.ready ? button("Try it", () => send({ op: "try", role: r.id }, "Asking… this sends only a short test sentence.")) : ""))];
}

function draw() {
  const note = h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said);
  if (!where) return;
  if (!data) return where.replaceChildren(note);
  const number = (id, title, help) => row(title, help, h("input", { type: "number", min: data.numbers[id].min, max: data.numbers[id].max, value: data.numbers[id].value, "aria-label": title, onchange: (e) => send({ op: "number", name: id, value: Number(e.target.value) }) }));
  const yes = (on, put) => pills([[true, "Yes"], [false, "No"]], on, put), flag = (p, name) => (v) => send({ op: "project", project: p.id, flag: name, on: v });
  const flags = (p) => [row("Outside help", "For advice when it is stuck, or when you say \"ask NAME\". They answer in text; the work is done here. Off: nothing leaves this PC, and the model writes you a text you can hand to somebody yourself.", yes(p.on, flag(p, "on"))),
    ...(p.on ? [row("Text preview", "You read exactly what goes out and say yes or no. A text that breaks one of your lines (Permissions, Send out) is always shown.", slide(!p.auto, (v) => flag(p, "auto")(!v))),
      row("File excerpts", "Lines of your files may go along with a question. Off: it says what is in them in its own words.", yes(p.files, flag(p, "files")))] : [])];
  const all = data.projects.find((p) => p.id === "all"), rest = data.projects.filter((p) => p.id !== "all"), mine = rest.find((p) => p.id === one);
  const parts = {
    helper: () => [data.roles.filter((r) => r.id === "helper").map(role), h("div", { class: "perm-card" }, number("rounds", "Answers for one step", "So often the helper is asked again about the same trouble. Then the step is given up.")),
      head("What may leave this PC for it", "", "Others give advice in text; your model stays the one that works, and all your permissions count. Some free services keep what is sent: read the text before you allow it."),
  h("div", { class: "perm-card" }, flags(all), h("details", { open: Boolean(mine) }, h("summary", { class: "small" }, `Another answer for one project${rest.some((p) => p.own) ? ` (${rest.filter((p) => p.own).length} set)` : ""}`), h("div", { class: "row pad-y" }, h("select", { "aria-label": "Project", onchange: (e) => { one = e.target.value; draw(); } }, h("option", { value: "" }, "Choose a project"), rest.map((p) => h("option", { value: p.id, selected: p.id === one }, p.name + (p.own ? " (set)" : "")))),
      mine?.own ? button("Same as all others", () => send({ op: "project", project: one, flag: "own", on: false })) : ""), mine ? flags(mine) : "")), sentBox()],
    architect: () => [data.roles.filter((r) => r.id === "architect").map(role)],
    contacts: () => [head("Contacts", "", "Whom it can ask. With a key the app sends the question itself. Or by your own instructions, as long as you like: open this, paste that, run this tool, follow this job flow. Say in a chat \"ask NAME \u2026\", or choose one at a role (Chat, Roles). The keys stand above."), data.contacts.map(contact), contact({ kind: "way" })],
  };
  where.replaceChildren(...[note, parts[part]()].flat(4));
}
const sentBox = () => h("details", { class: "perm-card" }, h("summary", {}, `What was sent (${data.sent.length})`), data.sent.length ? data.sent.map((x) => h("details", {}, h("summary", {}, `${new Date(x.at * 1000).toLocaleString()} \u00b7 ${x.role} \u00b7 ${x.service} \u00b7 ${x.model} \u00b7 ${x.said}`), h("pre", {}, x.text))) : h("div", { class: "muted small" }, "Nothing yet."));
