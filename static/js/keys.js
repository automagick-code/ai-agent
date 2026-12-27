// Page "Keys": every key in one place (web/api_outside.py; the search services: core/options.py).
import { api, h } from "./api.js";
import { st, load, onDraw, groups, head } from "./opts.js";

let page = null, data = null, kept = null, said = "", bad = false;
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
  return row(s.name, state + (ABOUT[s.id] || s.url), box, button("Keep key", keep), s.key ? button("Remove key", () => confirm(`Remove the key for ${s.name}?`) && send({ op: "key", service: s.id, key: "" })) : "",
    toggle(s.on, "On", { op: "service", service: s.id }), s.own ? button("Remove", () => confirm(`Remove ${s.name} and its key?`) && send({ op: "drop", service: s.id })) : "");
}

function addOwn() {
  const name = h("input", { placeholder: "Name", "aria-label": "Name of the service" }), url = h("input", { placeholder: "https://…/v1", "aria-label": "Address of the service" });
  return row("Another service", "Any address that works like OpenAI's (\"OpenAI-compatible\").", name, url, button("Add", () => send({ op: "add", name: name.value, url: url.value })));
}

// ---------- passwords (web/api_logins.py) ----------
const change = async (body) => { try { kept = await api("/api/logins", body); said = kept.said || ""; bad = false; } catch (e) { said = e.message; bad = true; } draw(); };
const login = (r) => row(r.name + (r.user ? ` \u00b7 ${r.user}` : ""), (r.own ? "Made up by the app" : "Put in by you") + (r.made ? `, ${new Date(r.made * 1000).toLocaleDateString()}. ` : ". ") + (r.used ? `Last used ${new Date(r.used * 1000).toLocaleDateString()}.` : ""),
  r.name.includes(".") ? "" : h("label", { class: "voice-model", title: "On: a box comes in the chat each time before it is typed." }, h("input", { type: "checkbox", checked: r.ask !== false, onchange: (e) => change({ ask: r.id, on: e.target.checked }) }), h("span", {}, "Ask me")),
  button("Copy", () => change({ copy: r.id })), button("Remove", () => confirm(`Remove the password for ${r.name}? It can not be brought back.`) && change({ remove: r.id })));
function addLogin() {
  const box = (label, type = "text") => h("input", { type, placeholder: label, "aria-label": label, autocomplete: type === "password" ? "new-password" : "off", spellcheck: "false" });
  const name = box("example.com, or steam"), user = box("User name or e-mail"), text = box("Password", "password");
  return row("Keep one", "The model only says where it belongs. The app types it, and only into a password box of that website or program.", name, user, text,
    button("Keep", () => { const secret = text.value; text.value = ""; change({ add: { name: name.value, user: user.value, text: secret } }); }));
}

export async function showKeys(where) {
  page = where;
  onDraw(draw);
  try { [data, kept] = await Promise.all([api("/api/outside"), api("/api/logins")]); bad = false; said = ""; } catch (e) { said = e.message; bad = true; }
  await load();
  draw();
}

function draw() {
  if (!page || !data || !st.data) return;
  const own = data.services.filter((s) => s.own).length, search = groups(["web"], st.data.groups.find((g) => g.id === "web").items.map((s) => s.id).filter((id) => !["web.tavily", "web.brave"].includes(id)), false);
  page.replaceChildren(h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said),
    h("p", { class: "muted small" }, "A key is locked by Windows for your user on this PC and is never shown again. The model never sees one."),
    head("Outside models", ""), h("div", { class: "perm-card" }, data.services.map(service), own < 5 ? addOwn() : ""), head("Web search", ""), ...search,
    head("Passwords for websites and programs", ""), h("div", { class: "perm-card" }, kept.rows.map(login), addLogin()), ...groups(["logins"]));
}
