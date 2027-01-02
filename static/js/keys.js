// Page Security, "Connections": every model and service outside, with its key, and the model servers of other programs, each set up once (web/api_outside.py; the search services: core/options.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { serverKeys } from "./model_settings.js";
import { st, load, onDraw, head, info, toggle } from "./opts.js";
import { linksTab, forgetLinks } from "./links.js";
import { showHelp } from "./outside.js";

const people = h("div", {});
let page = null, data = null, said = "", bad = false, open = "";      // open: the service whose name was clicked
const ABOUT = { openrouter: "One key for many models. Those whose name ends in :free cost nothing. Keys: openrouter.ai/keys", gemini: "Keys: aistudio.google.com/apikey", anthropic: "Costs money. Keys: platform.claude.com. A Claude subscription is no key." };
const send = async (body) => { try { data = await api("/api/outside", body); said = data.said || ""; bad = false; } catch (e) { said = e.message; bad = true; } draw(); return !bad; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const input = (label, value, placeholder, width = 230) => h("input", { value, placeholder, "aria-label": label, spellcheck: "false", autocomplete: "off", style: `width:${width}px` });

/** A key is kept the moment it is pasted; typed by hand: with Enter, or when he leaves the box. The box is emptied first, so nothing is sent twice. */
function keyBox(s) {
  const box = h("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: s.key ? `Kept, locked by Windows${s.last4 ? ` (ends in ${s.last4})` : ""}` : s.local ? "No key needed here" : "Paste the key", "aria-label": `Key for ${s.name}`, style: "width:270px" });
  const keep = (text) => { box.value = ""; if (text.trim()) send({ op: "key", service: s.id, key: text.trim() }); };
  box.onpaste = (e) => { const text = e.clipboardData?.getData("text") || ""; if (text.trim()) { e.preventDefault(); keep(text); } };
  box.onkeydown = (e) => { if (e.key === "Enter") keep(box.value); };
  box.onchange = () => keep(box.value);
  return box;
}

function service(s) {
  const more = () => {
    const name = input("Name", s.name, "Name"), url = input("Address", s.url, "https://…/v1", 330);
    const change = async () => {
      if (url.value.trim() !== s.url && s.key && !await ask("The key does not go along to a new address: you put it in again there. Change the address?")) { url.value = s.url; return; }
      send({ op: "edit", service: s.id, name: name.value, url: url.value });
    };
    name.onchange = url.onchange = change;
    return h("div", { class: "pad-y" }, ABOUT[s.id] ? h("div", { class: "muted small" }, ABOUT[s.id]) : "", h("div", { class: "row", style: "flex-wrap:wrap" }, name, url, info("A new address begins without a key and switched off."),
      s.key ? button("Remove key", async () => await ask(`Remove the key for ${s.name}?`) && send({ op: "key", service: s.id, key: "" })) : "",
      button("Remove", async () => await ask(`Remove ${s.name} and its key?`) && send({ op: "drop", service: s.id }))));
  };
  return h("div", { "data-service": s.id }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-expanded": String(open === s.id), title: "Name, address, remove", onclick: () => { open = open === s.id ? "" : s.id; draw(); } }, open === s.id ? "\u25be " : "\u25b8 ", h("b", {}, s.name)), info("A service with models on the internet. Click the name for its address and to remove it. The key is kept on this PC, locked by Windows, and nothing is sent before a contact or a role uses it.")),
    h("span", { class: "answer-wrap" }, keyBox(s), toggle(s.on, (on) => send({ op: "service", service: s.id, on }), `${s.name} on`))), open === s.id ? more() : "");
}

function addOne() {
  const own = data.services.filter((s) => s.own).length, name = input("Name of the service", "", "Name", 150), url = input("Address of the service", "", "https://…/v1");
  const which = h("select", { "aria-label": "Add a service", onchange: (e) => { const v = e.target.value; if (v === "own") { open = "own"; draw(); } else if (v) send({ op: "back", service: v }); } }, h("option", { value: "" }, "Add…"),
    data.missing.map((m) => h("option", { value: m.id }, m.name)), own < 5 ? h("option", { value: "own", selected: open === "own" }, "Another one, by its address") : "");
  return h("div", { class: "row pad-y", style: "flex-wrap:wrap" }, which, open === "own" ? [name, url, button("Add", async () => { if (await send({ op: "add", name: name.value, url: url.value })) { open = ""; draw(); } }), info("Any address that works like OpenAI's (\"OpenAI-compatible\").")] : "");
}

export async function showKeys(where) {
  page = where; forgetLinks(); showHelp(people, "contacts");
  onDraw(draw);
  try { data = await api("/api/outside"); bad = false; said = ""; } catch (e) { said = e.message; bad = true; }
  await load();
  draw();
}

/** Key file and certificate of llama-server, folded inside "Shared server". */
function serverFiles() {
  const box = h("div", {});
  return h("details", { ontoggle: (e) => { if (e.target.open) serverKeys().then((rows) => box.replaceChildren(...rows)).catch((x) => { box.textContent = x.message; }); } }, h("summary", {}, "Key file and SSL"),
    h("p", { class: "muted small" }, "Only needed when other PCs may use the model server. They count for a model from its next loading on."), box);
}

function draw() {
  if (!page || !data || !st.data) return;
  page.replaceChildren(h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said),
    head("Models on the internet", "", "With a key of yours. What a role or a contact asks goes there; nothing else does. A key is kept at once when you paste it. Click a name to change or remove it."),
    h("div", { class: "perm-card" }, data.services.map(service), addOne()), people, ...linksTab(draw, (text, wrong) => { said = text; bad = Boolean(wrong); draw(); }, serverFiles));
}
