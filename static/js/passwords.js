// Page "Passwords": what the app keeps for websites and programs (core/logins.py, web/api_logins.py). See, change, copy, remove.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { load, onDraw, groups, st } from "./opts.js";

let page = null, d = null, said = "", bad = false, open = "", shown = {};
const send = async (body) => { try { d = await api("/api/logins", body); said = d.said || ""; bad = false; if (d.shown) shown = { [d.shown.id]: d.shown.text }; draw(); return true; } catch (e) { said = e.message; bad = true; draw(); return false; } };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const box = (value, label, type = "text") => h("input", { value, type, placeholder: label, "aria-label": label, autocomplete: type === "password" ? "new-password" : "off", spellcheck: "false" });
const day = (s) => new Date(s * 1000).toLocaleDateString();

function edit(r) {
  const name = box(r?.name || "", "example.com, or steam"), user = box(r?.user || "", "User name or e-mail"), text = box("", r ? "New password (empty = as it is)" : "Password", "password");
  const keep = async () => { const body = { name: name.value, user: user.value, text: text.value }; if (await send(r ? { edit: { id: r.id, ...body } } : { add: body })) { open = ""; draw(); } };
  return h("div", { class: "perm-row" }, h("div", { class: "row wrap" }, name, user, text, button("Keep", keep, "primary"), r ? button("Cancel", () => { open = ""; draw(); }) : ""));
}

function one(r) {
  if (open === r.id) return edit(r);
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), r.user ? ` \u00b7 ${r.user}` : "", shown[r.id] ? h("div", {}, h("code", { class: "secret" }, shown[r.id])) : "",
    h("div", { class: "muted small" }, (r.own ? "Made up by the app" : "Put in by you") + `, ${day(r.made)}.` + (r.used ? ` Last used ${day(r.used)}.` : ""))),
  h("span", { class: "answer-wrap" }, r.name.includes(".") ? "" : h("label", { class: "voice-model", title: "On: a box comes in the chat each time before it is typed." }, h("input", { type: "checkbox", checked: r.ask !== false, onchange: (e) => send({ ask: r.id, on: e.target.checked }) }), h("span", {}, "Ask me")),
    shown[r.id] ? button("Hide", () => { shown = {}; draw(); }) : button("Show", () => send({ show: r.id })), button("Copy", () => send({ copy: r.id })), button("Change", () => { open = r.id; shown = {}; draw(); }), button("Remove", async () => await ask(`Remove the password for ${r.name}? It can not be brought back.`) && send({ remove: r.id }))));
}

export async function showPasswords(where) {
  page = where; said = ""; shown = {}; open = "";
  onDraw(draw);
  try { d = await api("/api/logins"); } catch (e) { said = e.message; bad = true; }
  await load();
  draw();
}

function draw() {
  if (!page || !d || !st.data) return;
  page.replaceChildren(h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said),
    h("div", { class: "perm-card pad" }, h("b", {}, "What is kept, and when"), h("ul", { class: "small" }, h("li", {}, "A password the app makes up for a new account is kept by itself."), h("li", {}, "What you type into websites yourself is not taken over. Put those in below, or leave them to your browser: the model can use both."),
      h("li", {}, "You see and change all of it here. The model never sees one."))),
    h("div", { class: "perm-card" }, d.rows.length ? d.rows.map(one) : h("div", { class: "muted small pad-y" }, "None yet.")), h("h1", {}, "Keep one"), h("div", { class: "perm-card" }, edit(null)), ...groups(["logins"]));
}
