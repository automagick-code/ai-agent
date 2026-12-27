// Page Security, "Connections": every model and service outside, with its key, and the model servers of other programs, each set up once (web/api_outside.py; the search services: core/options.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { serverKeys } from "./model_settings.js";
import { st, load, onDraw, head } from "./opts.js";
import { linksTab, forgetLinks } from "./links.js";
import { showHelp } from "./outside.js";

const people = h("div", {});
let page = null, data = null, said = "", bad = false;
const ABOUT = { openrouter: "One key for many models. Those whose name ends in :free cost nothing. Keys: openrouter.ai/keys", gemini: "Keys: aistudio.google.com/apikey", anthropic: "Costs money. Keys: platform.claude.com. A Claude subscription is no key." };
const send = async (body) => { try { data = await api("/api/outside", body); said = data.said || ""; bad = false; } catch (e) { said = e.message; bad = true; } draw(); };
const toggle = (on, label, body) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: on, onchange: (e) => send({ ...body, on: e.target.checked }) }), h("span", {}, label));
const row = (title, help, ...controls) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, title), h("div", { class: "muted small" }, help)), h("span", { class: "answer-wrap" }, controls.flat()));
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

function service(s) {
  const box = h("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: s.key ? "Set a new key" : "Paste the key", "aria-label": `Key for ${s.name}` });
  const keep = () => { const key = box.value; box.value = ""; if (key.trim()) send({ op: "key", service: s.id, key }); };
  box.onkeydown = (e) => { if (e.key === "Enter") keep(); };
  const state = s.key ? `Key is set${s.last4 ? `, ends in ${s.last4}` : ""}. ` : s.local ? "No key needed for this address. " : "No key. ";
  return row(s.name, state + (ABOUT[s.id] || s.url), box, button("Keep key", keep), s.key ? button("Remove key", async () => await ask(`Remove the key for ${s.name}?`) && send({ op: "key", service: s.id, key: "" })) : "",
    toggle(s.on, "On", { op: "service", service: s.id }), s.own ? button("Remove", async () => await ask(`Remove ${s.name} and its key?`) && send({ op: "drop", service: s.id })) : "");
}

function addOwn() {
  const name = h("input", { placeholder: "Name", "aria-label": "Name of the service" }), url = h("input", { placeholder: "https://…/v1", "aria-label": "Address of the service" });
  return row("Another service", "Any address that works like OpenAI's (\"OpenAI-compatible\").", name, url, button("Add", () => send({ op: "add", name: name.value, url: url.value })));
}

export async function showKeys(where) {
  page = where; forgetLinks(); showHelp(people, "contacts");
  onDraw(draw);
  try { data = await api("/api/outside"); bad = false; said = ""; } catch (e) { said = e.message; bad = true; }
  await load();
  draw();
}

function draw() {
  if (!page || !data || !st.data) return;
  const own = data.services.filter((s) => s.own).length;
  const server = h("div", {});
  page.replaceChildren(h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said),
    head("Models on the internet", "", "With a key of yours. What a role or a contact asks goes there; nothing else does."), h("div", { class: "perm-card" }, data.services.map(service), own < 5 ? addOwn() : ""), people, ...linksTab(draw, (text, wrong) => { said = text; bad = Boolean(wrong); draw(); }), h("details", { class: "perm-card", ontoggle: (e) => { if (e.target.open) serverKeys().then((rows) => server.replaceChildren(...rows)).catch((x) => { server.textContent = x.message; }); } }, h("summary", {}, "Key files of the model server itself"), h("p", { class: "muted small" }, "Not needed: the model server only answers this PC. They count for a model from its next loading on."), server));
}
