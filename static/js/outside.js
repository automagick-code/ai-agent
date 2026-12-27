// Page "Outside models" (Chat): bigger models from outside as advisers. Everything here is off until it is switched on (web/api_outside.py).
import { api, h } from "./api.js";
import { pills } from "./opts.js";

const page = () => document.querySelector("#view-outside .page");
const HELP = { helper: "When a step does not work after everything the app tried itself. It gets what the job is, where it breaks and what was tried, and answers with commands to try. The local model does the work and reports back.",
  architect: "When a new job is big enough for a plan. It gets your message and says how it would do it. The local planner then makes its own plan with that advice." };
let data = null, said = "", bad = false, open = "";                 // open: the contact whose card is open

export function init() {}

let part = "contacts";                                      // contacts, roles or sent: which page of the menu
export async function onShow(_state, sub = "contacts") {
  part = sub; said = "";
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
const row = (title, help, ...controls) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, title), h("div", { class: "muted small" }, help)), h("span", { class: "answer-wrap" }, controls.flat()));
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

const WAY = "Open https://… with the browser.\nPaste the text into the box for a new question and press the arrow that sends it.\nWait until the answer stands still, then copy all of it.";

/** One contact: whom to ask, and how. Nothing is kept until he presses Keep. */
function contact(c) {
  const id = c.id || "new", draft = { ...c };
  const input = (key, label, placeholder) => h("input", { value: draft[key] || "", placeholder, "aria-label": label, style: "flex:1;min-width:180px", oninput: (e) => { draft[key] = e.target.value; } });
  const area = (key, label, placeholder, rows) => h("textarea", { rows, placeholder, "aria-label": label, style: "width:100%", oninput: (e) => { draft[key] = e.target.value; } }, draft[key] || "");
  const keep = () => send({ op: "contact", contact: Object.fromEntries(["id", "name", "kind", "about", "first", "service", "model", "paid", "way", "site"].map((k) => [k, draft[k]])) }).then(() => { if (!bad) { open = ""; draw(); } });
  const how = h("div", {}), line = (...x) => h("div", { class: "row", style: "flex-wrap:wrap" }, x);
  const body = () => how.replaceChildren(...(draft.kind === "way" ? [
    h("div", { class: "muted small" }, "Write down every step, as you would tell a person. The local model does exactly this, with all its tools: websites, commands, programs, your job flows (\"do the flow NAME\"), a tool by its name. Many websites of AI services forbid programs in their terms (Perplexity does); then a key is the way that is allowed. You decide that for each contact."),
    area("way", "How it is asked", WAY, 10), line(input("site", "Website", "Its website, such as example.com (so your yes counts there)"))]
    : [line(h("select", { "aria-label": "Service", onchange: (e) => { draft.service = e.target.value; } }, data.services.map((s) => h("option", { value: s.id, selected: s.id === draft.service }, s.name))), input("model", "Model", "name of the model, such as maker/model:free")),
      h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: draft.paid, onchange: (e) => { draft.paid = e.target.checked; } }), h("span", {}, "It may cost money, I want it"))]));
  draft.service ||= data.services[0].id;
  body();
  return h("details", { class: "perm-card", open: open === id, ontoggle: (e) => { if (e.target.open) open = id; else if (open === id) open = ""; } },
    h("summary", {}, c.id ? h("b", {}, c.name) : "Add a contact", c.id ? h("span", { class: "muted small" }, c.why ? `  not ready: ${c.why}` : `  ready${c.kind === "way" ? ", in the way you wrote down" : c.free ? ", costs nothing" : ""}${c.about ? ` · ${c.about}` : ""}`) : ""),
    line(input("name", "Name", "Name, such as: my big helper"), input("about", "What it is good for", "What it is good for (the model reads this)")),
    h("b", { class: "small" }, "How is it reached?"), pills([["way", "By my own instructions"], ["key", "With a key"]], draft.kind || "key", (v) => { draft.kind = v; body(); }),
    how, h("div", { class: "muted small" }, "Said first, before every question (may stay empty). Change it whenever its answers should be different."), area("first", "Said first", "For example: Answer short, with exact commands for Windows.", 3),
    line(button("Keep", keep, "primary"), c.id ? button("Remove", () => confirm(`Remove ${c.name}?`) && send({ op: "contact_drop", id: c.id })) : ""));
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
  return [h("h1", {}, r.title), h("div", { class: "perm-card" }, row(r.on ? (r.ready ? "On" : "On, but not ready yet") : "Off", HELP[r.id], toggle(r.on, "On", { op: "role", role: r.id })),
    r.line.map(one), r.id === "helper" && r.line.length > 1 ? h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: r.several, onchange: (e) => send({ op: "role", role: r.id, several: e.target.checked }) }), h("span", {}, "Ask all of them at once and compare (not one after the other)")) : "",
      h("div", { class: "row" }, button(r.line.length ? "Add one for when these refuse" : "Choose a model", () => put((rows) => [...rows, { service: data.contacts[0]?.id || "openrouter", model: "", paid: false }])),
      r.ready ? button("Try it", () => send({ op: "try", role: r.id }, "Asking… this sends only a short test sentence.")) : ""))];
}

function draw() {
  const note = h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said);
  if (!data) return page().replaceChildren(note);
  const number = (id, title, help) => row(title, help, h("input", { type: "number", min: data.numbers[id].min, max: data.numbers[id].max, value: data.numbers[id].value, "aria-label": title, onchange: (e) => send({ op: "number", name: id, value: Number(e.target.value) }) }));
  const pages = {
    contacts: () => [h("p", { class: "muted small" }, "Each contact is reached in one of two ways: with a key, then the app sends the question itself; or with your own instructions, as long as you like: open this, paste that, run this tool, use the job flow NAME. Then say in a chat \"ask NAME \u2026\", or make one the Helper or the Architect. You see the exact text before it goes out."), data.contacts.map(contact), contact({ kind: "way" })],
    roles: () => [data.roles.map(role), h("h1", {}, "Back and forth"), h("div", { class: "perm-card" }, number("rounds", "Answers for one step", "So often the helper is asked again about the same trouble. Then the step is given up."))],
    sent: () => [h("div", { class: "perm-card" }, data.sent.length ? data.sent.map((x) => h("details", {}, h("summary", {}, `${new Date(x.at * 1000).toLocaleString()} \u00b7 ${x.role} \u00b7 ${x.service} \u00b7 ${x.model} \u00b7 ${x.said}`), h("pre", {}, x.text))) : h("div", { class: "muted small" }, "Nothing yet."))],
  };
  page().replaceChildren(...[note,
    h("p", {}, "Others give advice in text, your local model stays the one that works, and all your permissions count as always. Nothing here is used until you set it up."),
    h("p", { class: "warn" }, h("b", {}, "What is sent leaves your PC. "), "Some free services may keep it and use it to train their models. The app takes out what looks like a key, a password, an e-mail address or your user name, but it can not know every secret: read the text before you allow it."),
    pages[part] ? pages[part]() : pages.contacts()].flat(3));
}
