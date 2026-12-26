// The page "Outside help": bigger models from outside as advisers. Everything here is off until it is switched on (web/api_outside.py).
import { api, h } from "./api.js";

const page = () => document.querySelector("#view-outside .page");
const HELP = { helper: "When a step does not work after everything the app tried itself. It gets what the job is, where it breaks and what was tried, and answers with commands to try. The local model does the work and reports back.",
  architect: "When a new job is big enough for a plan. It gets your message and says how it would do it. The local planner then makes its own plan with that advice." };
const ABOUT = { openrouter: "One key for many models. Those whose name ends in :free cost nothing. Keys: openrouter.ai/keys", gemini: "Keys: aistudio.google.com/apikey", anthropic: "Costs money. Keys: platform.claude.com. A Claude subscription is no key." };
let data = null, said = "", bad = false, open = "";                 // open: the contact whose card is open

export function init() {}

export async function onShow() {
  said = "";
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

function service(s) {
  const box = h("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: s.key ? "Set a new key" : "Paste the key", "aria-label": `Key for ${s.name}` });
  const keep = () => { const key = box.value; box.value = ""; if (key.trim()) send({ op: "key", service: s.id, key }); };
  box.onkeydown = (e) => { if (e.key === "Enter") keep(); };
  const state = s.key ? `Key is set${s.last4 ? `, ends in ${s.last4}` : ""}. ` : s.local ? "No key needed for this address. " : "No key. ";
  return row(s.name, state + (ABOUT[s.id] || s.url), box, button("Keep key", keep), s.key ? button("Remove key", () => confirm(`Remove the key for ${s.name}?`) && send({ op: "key", service: s.id, key: "" })) : "",
    toggle(s.on, "On", { op: "service", service: s.id }), s.own ? button("Remove", () => confirm(`Remove ${s.name} and its key?`) && send({ op: "drop", service: s.id })) : "");
}

function addOwn() {
  const name = h("input", { placeholder: "Name", "aria-label": "Name of the service" }), url = h("input", { placeholder: "https://…/v1", "aria-label": "Address of the service" });
  return row("Another service", "Any address that works like OpenAI's (\"OpenAI-compatible\").", name, url, button("Add", () => send({ op: "add", name: name.value, url: url.value })));
}

const WAY = "Open https://… with the browser.\nPaste the text into the box for a new question and press the arrow that sends it.\nWait until the answer stands still, then copy all of it.";

/** One contact: whom to ask, and how. Nothing is kept until he presses Keep. */
function contact(c) {
  const id = c.id || "new", draft = { ...c };
  const input = (key, label, placeholder) => h("input", { value: draft[key] || "", placeholder, "aria-label": label, style: "flex:1;min-width:180px", oninput: (e) => { draft[key] = e.target.value; } });
  const area = (key, label, placeholder, rows) => h("textarea", { rows, placeholder, "aria-label": label, style: "width:100%", oninput: (e) => { draft[key] = e.target.value; } }, draft[key] || "");
  const keep = () => send({ op: "contact", contact: Object.fromEntries(["id", "name", "kind", "about", "first", "service", "model", "paid", "way", "site"].map((k) => [k, draft[k]])) }).then(() => { if (!bad) { open = ""; draw(); } });
  const how = h("div", {}), line = (...x) => h("div", { class: "row", style: "flex-wrap:wrap" }, x);
  const body = () => how.replaceChildren(...(draft.kind === "way" ? [
    h("div", { class: "muted small" }, "Write it down as you would tell a person. The local model does exactly this. Many websites of AI services forbid programs in their terms (Perplexity does); then a key is the way that is allowed. You decide that for each contact."),
    area("way", "How it is asked", WAY, 5), line(input("site", "Website", "Its website, such as example.com (so your yes counts there)"))]
    : [line(h("select", { "aria-label": "Service", onchange: (e) => { draft.service = e.target.value; } }, data.services.map((s) => h("option", { value: s.id, selected: s.id === draft.service }, s.name))), input("model", "Model", "name of the model, such as maker/model:free")),
      h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: draft.paid, onchange: (e) => { draft.paid = e.target.checked; } }), h("span", {}, "It may cost money, I want it"))]));
  draft.service ||= data.services[0].id;
  body();
  return h("details", { class: "perm-card", open: open === id, ontoggle: (e) => { if (e.target.open) open = id; else if (open === id) open = ""; } },
    h("summary", {}, c.id ? h("b", {}, c.name) : "Add a contact", c.id ? h("span", { class: "muted small" }, c.why ? `  not ready: ${c.why}` : `  ready${c.kind === "way" ? ", in the way you wrote down" : c.free ? ", costs nothing" : ""}${c.about ? ` · ${c.about}` : ""}`) : ""),
    line(input("name", "Name", "Name, such as: my big helper"), input("about", "What it is good for", "What it is good for (the model reads this)")),
    line(h("select", { "aria-label": "How it is reached", onchange: (e) => { draft.kind = e.target.value; body(); } }, [["key", "with a key (below)"], ["way", "with instructions of mine"]].map(([v, t]) => h("option", { value: v, selected: v === (draft.kind || "key") }, t)))),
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
    r.line.map(one), h("div", { class: "row" }, button(r.line.length ? "Add one for when these refuse" : "Choose a model", () => put((rows) => [...rows, { service: data.contacts[0]?.id || "openrouter", model: "", paid: false }])),
      r.ready ? button("Try it", () => send({ op: "try", role: r.id }, "Asking… this sends only a short test sentence.")) : ""))];
}

function draw() {
  const note = h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said);
  if (!data) return page().replaceChildren(note);
  const number = (id, title, help) => row(title, help, h("input", { type: "number", min: data.numbers[id].min, max: data.numbers[id].max, value: data.numbers[id].value, "aria-label": title, onchange: (e) => send({ op: "number", name: id, value: Number(e.target.value) }) }));
  const own = data.services.filter((s) => s.own).length;
  page().replaceChildren(...[h("h1", {}, "Outside help"), note,
    h("p", {}, "Others give advice in text, your local model stays the one that works, and all your permissions count as always. Nothing here is used until you set it up."),
    h("p", { class: "warn" }, h("b", {}, "What is sent leaves your PC. "), "Some free services may keep it and use it to train their models. The app takes out what looks like a key, a password, an e-mail address or your user name, but it can not know every secret: read the text before you allow it."),
    h("h1", {}, "Contacts"), h("p", { class: "muted small" }, "Whom the agent can ask, and how. Say in a chat \"ask NAME …\", or make one the Helper or the Architect below. You see the exact text before it goes out."),
    data.contacts.map(contact), contact({ kind: "key" }),
    h("h1", {}, "Services and keys"), h("p", { class: "muted small" }, "A key is locked by Windows for your user on this PC. It is never shown again. Only keys count here, not the web page of a subscription."),
    h("div", { class: "perm-card" }, data.services.map(service), own < 5 ? addOwn() : ""),
    data.roles.map(role),
    h("h1", {}, "Projects"), h("p", { class: "muted small" }, "A chat that uses other projects too may only ask when all of them are on. Without \"send without asking\" you see the exact text each time and say yes or no."),
    h("div", { class: "perm-card" }, data.projects.map((p) => row(p.name, p.on ? (p.auto ? "Sends WITHOUT asking you." : "Shows you the text first.") : "Nothing is sent.", toggle(p.on, "May ask for help", { op: "project", project: p.id, flag: "on" }),
      p.on ? [toggle(p.auto, "Send without asking", { op: "project", project: p.id, flag: "auto" }), toggle(p.files, "Lines of files may go along", { op: "project", project: p.id, flag: "files" })] : ""))),
    h("h1", {}, "Limits"), h("div", { class: "perm-card" }, number("rounds", "Answers for one step", "So often it goes back and forth. Then the step is given up as usual."), number("seconds", "Seconds to wait", "For one service. After that the next one is asked.")),
    h("h1", {}, "What was sent"), h("div", { class: "perm-card" }, data.sent.length ? data.sent.map((x) => h("details", {}, h("summary", {}, `${new Date(x.at * 1000).toLocaleString()} · ${x.role} · ${x.service} · ${x.model} · ${x.said}`), h("pre", {}, x.text))) : h("div", { class: "muted small" }, "Nothing yet."))].flat(3));
}
