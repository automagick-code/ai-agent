// Page Models, "Connections" (web/api_backend.py): the model of this app for other programs, and the model server of another program for this app.
import { api, h } from "./api.js";
import { head, row, toggle } from "./opts.js";
import * as tokens from "./tokens.js";

let d = null, there = null, said = "", key = "";
export const forgetLinks = () => { d = null; there = null; said = ""; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

export function linksTab(redraw, tell) {
  if (!d) { api("/api/backend").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026")]; }
  const send = async (body) => { try { d = await api("/api/backend", body); said = ""; } catch (e) { said = e.message; } redraw(); return !said; };
  const copy = (text) => button("Copy", async (e) => { await navigator.clipboard.writeText(text).catch(() => {}); e.target.textContent = "Copied"; });
  const address = h("input", { value: d.address, list: "usualServers", placeholder: "http://127.0.0.1:8888", "aria-label": "Address", spellcheck: "false", style: "width:240px" });
  const word = h("input", { type: "password", value: key, autocomplete: "off", placeholder: d.key ? "A key is kept" : "Only if it wants one", "aria-label": "Key", oninput: (e) => { key = e.target.value; } });
  const keep = async () => { if (address.value.trim() === d.address && !key) return true; const ok = await send({ address: address.value, ...(key ? { key } : {}) }); if (ok) key = ""; return ok; };
  const look = async () => { said = "Looking\u2026"; const at = address.value, k = key; redraw(); try { there = await api("/api/backend", { look: at, key: k }); said = there.models.length ? "" : "It answers, but no model is loaded there."; d = { ...d, address: at }; } catch (e) { there = null; said = e.message; d = { ...d, address: at }; } if (there && await send({ address: at, ...(k ? { key: k } : {}), ...(there.models.includes(d.model) ? {} : { model: there.models[0] || "" }) })) key = ""; redraw(); };
  const names = [...new Set([...(there?.models || []), d.model].filter(Boolean))];
  return [head("Use this model in another program", "", "Another agent or editor can use the model that is loaded here: enter it there as an \"OpenAI-compatible\" server. Only programs on this PC get through. Both share the one model: when a chat here works, the other one waits."),
    h("div", { class: "perm-card" }, row("Address", "", h("span", { class: "answer-wrap" }, h("code", {}, d.mine || "is in use by another program"), d.mine ? copy(d.mine) : "")), row("Key", "", h("span", { class: "muted" }, "Any word, it is not looked at")), row("Name of the model", "", h("span", { class: "muted" }, "Any word")),
      row("Now", "", h("span", { class: "muted" }, d.state === "ready" ? d.label : "No model is loaded"))),
    head("Use the model of another program", "", "Unsloth Studio, LM Studio, Ollama or any llama-server. Symphony then loads no model of its own and works with the one that is loaded there. Its settings (context, speed) are set there. Some things only a llama-server can do are missing then, such as the exact room left in the chat. Only addresses on this PC or in your own network; a model on the internet belongs under Tools, ask_for_help, Contacts."),
    d.workshop ? h("div", { class: "perm-card" }, h("div", { class: "pad-y" }, "The workshop uses whatever your own copy uses.")) : h("div", { class: "perm-card" },
      row("Use it", d.on && d.why ? d.why : "", toggle(d.on, async (on) => { if (on && !await keep()) return; send({ on }); }, "Use the model of another program")),
      row("Address", "", h("span", { class: "answer-wrap" }, address, h("datalist", { id: "usualServers" }, d.usual.map(([v, t]) => h("option", { value: v }, t))), button("Look", look))),
      row("Key", "", h("span", { class: "answer-wrap" }, word, d.key ? button("Remove", () => send({ forget_key: true })) : "")),
      names.length ? row("Model", "", h("select", { "aria-label": "Model", onchange: (e) => send({ model: e.target.value }) }, names.map((n) => h("option", { value: n, selected: n === d.model }, n)))) : "",
      there?.llama ? "" : row("Context", "How much the other program gives the model for one chat. It has to be the number that is set there; a llama-server tells it by itself.", h("span", { class: "answer-wrap" }, h("input", { class: "size-in", value: tokens.show(d.ctx), placeholder: "32K", "aria-label": "Context", onchange: (e) => send({ ctx: tokens.read(e.target.value) || d.ctx }) }))),
      said ? h("p", { class: /^Looking/.test(said) ? "muted small" : "warn", role: "status" }, said) : "")];
}
