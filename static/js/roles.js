// Page Chat, "Roles": one list, and a page for each role: what it is told, its model, its job flow, when it counts (core/role_cards.py). The Helper has its cases instead: what is done in each way of getting stuck.
import { api, h, $ } from "./api.js";
import { ask } from "./dialog.js";
import { st, load, onDraw, head, row, toggle, groups } from "./opts.js";
import { flowPick, forgetFlowUse, needFlows } from "./flow_pick.js";
import { onShow as showMain } from "./chat_settings.js";
import { showHelp } from "./outside.js";
import { results } from "./best.js";

let page = null, d = null, best = null, out = null, at = "", said = "", bad = false, draft = null;
const help = h("div", {}), button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const tell = (text, wrong = false) => { said = text; bad = wrong; draw(); };
const send = async (body) => { try { d = await api("/api/role-cards", body); said = ""; bad = false; draw(); return true; } catch (e) { tell(e.message, true); return false; } };
const choose = async (role, key) => { try { best = await api("/api/best", { role, key }); said = ""; draw(); } catch (e) { tell(e.message, true); } };
const ABOUT = { main: "Told at the start of every chat. Your notes stand there too.", planning: "Makes the plan for a big job and changes it on the way.", talking: "Counts while you talk with it by voice.", helper: "Always there. What is done when something does not work, one line for each case.", architect: "Is asked outside, before a big plan is made, how it would do the job." };

/** The texts of the main role are a page of their own (index.html, chat_settings.js); it is put in here while it is open and goes home afterwards. */
const mainPage = () => document.querySelector("#view-chat-settings > .page, .main-role > .page");
function mainHome() { const el = document.querySelector(".main-role > .page"); if (el) $("view-chat-settings").append(el); }

export async function showRoles(where) {
  page = where; at = ""; said = ""; draft = null;
  mainHome(); forgetFlowUse(); onDraw(draw);
  try { [d, best, out] = await Promise.all([api("/api/role-cards"), api("/api/best"), api("/api/outside"), load()]); } catch (e) { said = e.message; bad = true; }
  draw();
}

function open(id) {
  mainHome(); at = id; said = "";
  draft = id === "new" ? { name: "", prompt: "", named: true, words: "", kinds: [], on: true } : structuredClone(d.own.find((r) => r.id === id) || null);
  draw();
  page.parentElement.scrollTop = 0;
  if (id === "main") showMain();
  if (id === "helper" || id === "architect") showHelp(help, id);
}

const kindOf = (id) => best.roles.find((r) => r.id === id);
const line = (id, name, about, control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-label": `Open the role ${name}`, onclick: () => open(id) }, name), h("div", { class: "muted small" }, about)), h("span", { class: "answer-wrap" }, control));
const when = (r) => [r.always ? "always" : "", r.named ? `when you say "as ${r.name}"` : "", r.words ? `when you write: ${r.words}` : "", ...r.kinds.map((k) => `for ${kindOf(k)?.name.toLowerCase() || k}`)].filter(Boolean).join(", ") || "never yet: say when";

function list() {
  const told = (id) => line(id, kindOf(id)?.name || id[0].toUpperCase() + id.slice(1), ABOUT[id] || kindOf(id)?.about || "", toggle(!d.off.includes(id), (on) => send({ op: "on", id, on }), id));
  const architect = out?.roles.find((r) => r.id === "architect");
  return [head("The app's roles", "", "Off, at a kind of work: your words and job flow for it do not count. The work itself is done all the same."), h("div", { class: "perm-card" }, line("main", "Main", ABOUT.main, h("span", { class: "muted small" }, `in use: ${d.main}`)), ["planning", ...d.kinds, "talking"].map(told),
      line("helper", "Helper", ABOUT.helper, h("span", { class: "muted small" }, "always on")), line("architect", "Architect", ABOUT.architect, architect ? toggle(architect.on, async (on) => { try { out = await api("/api/outside", { op: "role", role: "architect", on }); draw(); } catch (e) { tell(e.message, true); } }, "Architect") : "")),
    head(`Your own (${d.own.length})`, button("New role", () => open("new"), "primary"), "A role of your own: a text, and when it counts. In a chat: \"as NAME: \u2026\", or by words you choose."),
    h("div", { class: "perm-card" }, d.own.length ? d.own.map((r) => line(r.id, r.name, `Counts ${when(r)}.`, toggle(r.on, (on) => send({ op: "own", role: { ...r, on } }), r.name))) : h("div", { class: "muted small pad-y" }, "None yet.")),
    ...(st.data ? groups(["models"], ["models.idle"]) : [])];
}

const area = (value, rows, label, put, placeholder = "") => { const t = h("textarea", { rows, "aria-label": label, placeholder, style: "width:100%", oninput: (e) => put(e.target.value) }); t.value = value || ""; return t; };
const flowsOf = () => needFlows(draw)?.names || [];
const pickFlow = (value, put) => h("select", { "aria-label": "Job flow", onchange: (e) => put(e.target.value) }, h("option", { value: "" }, flowsOf().length ? "Choose a job flow" : "Make one first: Jobs, Job flows"), flowsOf().map((n) => h("option", { value: n, selected: n === value }, n)));
const pickContact = (value, put, none) => h("select", { "aria-label": "Who is asked", onchange: (e) => put(e.target.value) }, h("option", { value: "" }, none), (out?.contacts || []).map((c) => h("option", { value: c.id, selected: c.id === value }, c.name)));

/** One of the app's own kinds of work. */
let words = {};
function kind(id) {
  const k = kindOf(id), mine = words[id] ?? d.told[id] ?? "";
  return [head("What it is told", "", "Your words go along whenever this kind of work is done, on top of what the app says anyway."), h("div", { class: "perm-card pad" }, area(mine, 6, "What it is told", (v) => { words[id] = v; }, "For example: Always keep my comments. Ask before a new file is made."), h("div", { class: "row" }, button("Keep", async () => { if (await send({ op: "told", id, text: words[id] ?? mine })) { delete words[id]; tell("Kept."); } }, "primary"))),
    k && d.kinds.includes(id) ? h("div", { class: "perm-card" }, row("Model", "Counts only while \"Switch to the best model for the job\" is not off.", h("select", { "aria-label": `Model for ${k.name}`, onchange: (e) => choose(id, e.target.value) }, [["", "the best of the tests"], ["stay", "whatever is loaded"], ...best.here.map((m) => [m.key, m.label])].map(([v, t]) => h("option", { value: v, selected: v === (best.chosen[id] || "") }, t)))), row("Job flow", "Followed in every step of this kind.", flowPick(`role:${id}`, draw, tell))) : "",
    k ? h("details", { class: "perm-card" }, h("summary", {}, "How well each model did its tests"), results(k)) : ""];
}

/** A role of his own. Nothing is kept until he presses Keep. */
function own() {
  const r = draft, fresh = at === "new", put = (key) => (v) => { r[key] = v; }, tick = (label, on, put_) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: on, onchange: (e) => put_(e.target.checked) }), h("span", {}, label));
  const keep = async () => { if (await send({ op: "own", role: r })) { at = ""; tell(`${r.name} is kept. New messages count.`); } };
  return [h("div", { class: "perm-card" }, row("Name", "", h("input", { value: r.name, "aria-label": "Name", placeholder: "Such as: Proofreader", oninput: (e) => { r.name = e.target.value; } }))),
    head("What it is told", ""), h("div", { class: "perm-card pad" }, area(r.prompt, 8, "What it is told", put("prompt"), "For example: You read my texts for mistakes. Change nothing else, and list what you changed.")),
    head("When it counts", "", "As many as you like. Several roles can count for one message; the model then gets all of them."), h("div", { class: "perm-card" },
      row("Always", "In every message.", toggle(r.always, put("always"), "Always")), row("When you say its name", "\"as NAME\", \"ask NAME\", \"NAME: \u2026\"", toggle(r.named, put("named"), "When you say its name")),
      row("When you write one of these words", "With a comma between them.", h("input", { value: r.words || "", "aria-label": "Words", placeholder: "proofread, typos", oninput: (e) => { r.words = e.target.value; } })),
      row("For a kind of work", "", h("span", { class: "answer-wrap" }, d.kinds.map((k) => tick(kindOf(k)?.name || k, r.kinds.includes(k), (on) => { r.kinds = on ? [...r.kinds, k] : r.kinds.filter((x) => x !== k); }))))),
    head("What it uses", ""), h("div", { class: "perm-card" }, row("Job flow", "", pickFlow(r.flow, put("flow"))), row("Asks", "Your own model does the work. Here it can be told to ask one of your contacts about it first.", pickContact(r.contact, put("contact"), "nobody"))),
    h("div", { class: "row" }, button("Keep", keep, "primary"), fresh ? "" : button("Remove", async () => { if (await ask(`Remove the role ${r.name}?`) && await send({ op: "own_drop", id: r.id })) { at = ""; draw(); } }))];
}

/** The Helper: a line for each way of getting stuck; lines of his own come first. */
function helper() {
  const what = (c, usual, put) => h("span", { class: "answer-wrap" }, h("select", { "aria-label": "What is done", onchange: (e) => put({ do: e.target.value }) }, [["outside", "Ask outside"], ["flow", "Follow a job flow"], ["usual", usual]].map(([v, t]) => h("option", { value: v, selected: v === c.do }, t))),
    c.do === "outside" ? pickContact(c.who, (who) => put({ who }), "the ones below") : c.do === "flow" ? pickFlow(c.flow, (flow) => put({ flow })) : "");
  const rows = d.help_own, set = (n, more) => send({ op: "help_own", rows: rows.map((r, k) => (k === n ? { ...r, ...more } : r)) });
  const fresh = h("input", { placeholder: "web_search, or: access denied", "aria-label": "When this stands in it", style: "min-width:220px" });
  return [head("What is done when it is stuck", "", "Can somebody outside not be asked (nobody chosen, or it may not leave this PC), the app does what the last choice says."), h("div", { class: "perm-card" }, d.cases.map((c) => row(c.title, c.about, what(d.help[c.id], c.usual, (more) => send({ op: "help", case: c.id, put: more })))),
      row("You say \"ask NAME\"", "That contact is asked, whatever stands here.", ""), row("A tool may fail", "So often in a row, then it counts as stuck.", h("span", { class: "answer-wrap" }, h("input", { type: "number", min: d.tries_from, max: d.tries_to, value: d.tries, "aria-label": "Tries", onchange: (e) => send({ op: "tries", value: Number(e.target.value) }) }), h("span", { class: "muted small" }, "times")))),
    head("Your own cases", "", "They count before the ones above. Write the name of a tool, or words out of an error; one of them is enough."), h("div", { class: "perm-card" }, rows.map((c, n) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("span", { class: "muted small" }, "When this stands in it: "), h("b", {}, c.when)), what(c, "What the app does without help", (more) => set(n, more)), button("Remove", () => send({ op: "help_own", rows: rows.filter((_, k) => k !== n) })))),
      h("div", { class: "row pad-y" }, fresh, button("Add", () => fresh.value.trim() && send({ op: "help_own", rows: [...rows, { when: fresh.value.trim(), do: "outside" }] })))), help];
}

function draw() {
  if (!page || !d) { if (page && said) page.replaceChildren(h("p", { class: "warn" }, said)); return; }
  if (at === "main" && page.querySelector(".main-role")) return;      // he may be typing in it
  const note = h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said);
  if (!at) return page.replaceChildren(note, ...list().flat());
  const title = { main: "Main", helper: "Helper", architect: "Architect", new: "New role" }[at] || kindOf(at)?.name || draft?.name || at[0].toUpperCase() + at.slice(1);
  const body = at === "main" ? [h("div", { class: "main-role" }, mainPage())] : at === "helper" ? helper() : at === "architect" ? [help] : draft ? own() : kind(at);
  page.replaceChildren(note, h("div", { class: "row tool-back" }, button("\u2190 All roles", () => { mainHome(); at = ""; said = ""; draw(); })), head(title, "", ABOUT[at] || ""), ...body);
}
