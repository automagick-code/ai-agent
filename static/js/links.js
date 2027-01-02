// Part of the page Security, "Connections" (web/api_backend.py): where the model runs and who may use it. One of three is on: Symphony alone, Symphony as a server for other programs too, or the model of another program.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head, info, row, toggle } from "./opts.js";
import * as tokens from "./tokens.js";

let d = null, there = null, said = "", key = "", open = "", busy = false;      // open: the one that is unfolded, "" = the one that is on
export const forgetLinks = () => { d = null; there = null; said = ""; open = ""; key = ""; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const NAMES = { all: ["Built-in model", "Symphony runs the model and uses it itself."], server: ["Shared server", "Symphony runs the model, and another agent or editor uses it too."], other: ["External model", "Symphony uses the model of another program or PC and loads none itself."] };

export function linksTab(redraw, tell, serverFiles) {
  if (!d) {
    if (!busy) { busy = true; api("/api/backend").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)).finally(() => { busy = false; }); }
    return [h("p", { class: "muted small" }, "Loading\u2026")];
  }
  const send = async (body) => { try { d = await api("/api/backend", body); said = ""; } catch (e) { said = e.message; } redraw(); return !said; };
  const shown = open || d.mode;
  const pick = async (id) => { open = id; if (id === "other" && !d.address) { said = ""; return redraw(); } if (id !== d.mode) { said = "One moment\u2026"; redraw(); await send({ mode: id }); } };
  const parts = { all: () => [h("div", { class: "muted small pad-y" }, "Nothing to set here. Which model is loaded you choose in the chat or on the page Models.")], server: () => serverPart(serverFiles), other: () => otherPart(send, redraw, pick) };
  const one = (id) => h("div", { "data-link": id }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-expanded": String(shown === id), onclick: () => { open = id; said = ""; redraw(); } }, shown === id ? "\u25be " : "\u25b8 ", h("b", {}, NAMES[id][0])), info(NAMES[id][1])),
    toggle(d.mode === id, (on) => pick(on ? id : "all"), NAMES[id][0])), shown === id ? parts[id]() : "");
  return [head("Where the model runs", "", "One of the three is on. Click a name to see its settings."), h("div", { class: "perm-card" }, Object.keys(NAMES).map(one),
    said ? h("p", { class: /^(Looking|One moment)/.test(said) ? "muted small" : "warn", role: "status" }, said) : "", kept(send))];
}

/** Setups under a name: the choice above with its address, key, model and context. */
function kept(send) {
  const name = h("input", { placeholder: "Name, such as: Unsloth on the big PC", "aria-label": "Name of this setup", style: "width:240px" });
  return h("details", { open: d.kept.length > 0 }, h("summary", {}, "Kept setups"), d.kept.map((k) => row(k.name, [NAMES[k.mode]?.[0], k.mode === "other" ? k.model || k.address : ""].filter(Boolean).join(": "),
    h("span", { class: "answer-wrap" }, button("Load", async () => { open = ""; await send({ load: k.name }); }), button("Remove", async () => await ask(`Remove the setup ${k.name}?`) && send({ drop: k.name }))))),
  h("div", { class: "row pad-y", style: "flex-wrap:wrap" }, name, button("Keep as\u2026", () => (name.value.trim() ? send({ keep: name.value }) : name.focus())), info("Keeps what is on now, with its address, key, model and context, under this name.")));
}

function serverPart(serverFiles) {
  const copy = (text) => button("Copy", async (e) => { await navigator.clipboard.writeText(text).catch(() => {}); e.target.textContent = "Copied"; });
  const soft = (text) => h("span", { class: "muted" }, text);
  return h("div", {}, h("div", { class: "muted small pad-y" }, "Enter this in the other program as an \"OpenAI-compatible\" server. ", info("Only programs on this PC get through. Both share the one model: when a chat here works, the other one waits. The address also answers while \"Built-in model\" is on, as it always did.")),
    row("Address", "", h("span", { class: "answer-wrap" }, h("code", {}, d.mine || "is in use by another program"), d.mine ? copy(d.mine) : "")), row("Key", "", soft("Any word, it is not looked at")), row("Model name", "The name the program is told. Most programs take any.", soft("Any word")),
    row("Now", "", soft(d.state === "ready" ? d.label : "No model is loaded")), serverFiles());
}

function otherPart(send, redraw, pick) {
  if (d.workshop) return h("div", { class: "pad-y" }, "The workshop uses whatever your own copy uses.");
  const address = h("input", { value: d.address, list: "usualServers", placeholder: "http://127.0.0.1:8888", "aria-label": "Address", spellcheck: "false", style: "width:240px" });
  const word = h("input", { type: "password", value: key, autocomplete: "off", placeholder: d.key ? "Kept, locked by Windows" : "Only if it wants one", "aria-label": "Key", oninput: (e) => { key = e.target.value; } });
  const look = async () => {
    const at = address.value, k = key; said = "Looking\u2026"; d = { ...d, address: at }; redraw();
    try { there = await api("/api/backend", { look: at, key: k }); } catch (e) { there = null; said = e.message; return redraw(); }
    if (await send({ address: at, ...(k ? { key: k } : {}), ...(there.models.includes(d.model) ? {} : { model: there.models[0] || "" }) })) { key = ""; if (!there.models.length) said = "It answers, but no model is loaded there."; }
    redraw();
  };
  address.onchange = () => address.value.trim() && look();      // typed or pasted: that is enough
  word.onchange = () => key && address.value.trim() && look();
  const names = [...new Set([...(there?.models || []), d.model].filter(Boolean))];
  return h("div", {}, h("div", { class: "muted small pad-y" }, "Unsloth Studio, LM Studio, Ollama or any llama-server. ", info("Context and speed are set there. Some things only a llama-server can do are missing then, such as the exact room left in the chat. Only addresses on this PC or in your own network; a model on the internet stands above. A key belongs to its address: with a new address you put it in again.")),
    d.on && d.why ? h("div", { class: "warn" }, d.why) : "",
    row("Address", "Where the other program listens, such as http://127.0.0.1:8888. Its own page or settings say it.", h("span", { class: "answer-wrap" }, address, h("datalist", { id: "usualServers" }, d.usual.map(([v, t]) => h("option", { value: v }, t))), button("Look", look))),
    row("Key", "Only when the other program asks for one. Kept on this PC, locked by Windows.", h("span", { class: "answer-wrap" }, word, d.key ? button("Remove", () => send({ forget_key: true })) : "")),
    names.length ? row("Model", "Which of the models of the other program is used.", h("select", { "aria-label": "Model", onchange: (e) => send({ model: e.target.value }) }, names.map((n) => h("option", { value: n, selected: n === d.model }, n)))) : "",
    there?.llama ? "" : row("Context", "How much the other program gives the model for one chat. It has to be the number that is set there; a llama-server tells it by itself.", h("span", { class: "answer-wrap" }, h("input", { class: "size-in", value: tokens.show(d.ctx), placeholder: "32K", "aria-label": "Context", onchange: (e) => send({ ctx: tokens.read(e.target.value) || d.ctx }) }))),
    !d.on && d.address ? h("div", { class: "row pad-y" }, button("Use this model", () => pick("other"), "primary")) : "");
}
