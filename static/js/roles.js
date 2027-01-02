// Page Chat, "Roles": one list, and a page for each role: what it is told, its model, its job flow, when it counts (core/role_cards.py). The app's own texts: role_text.js, the Helper: role_help.js, notes: notes.js.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { st, load, onDraw, head, info, row, toggle, groups, rows } from "./opts.js";
import { flowPick, forgetFlowUse } from "./flow_pick.js";
import { drawLong } from "./long_chats.js";
import { notesList } from "./notes.js";
import { area, button, ownText, preview } from "./role_text.js";
import { contactPicker, flowPicker, helperPage } from "./role_help.js";
import { showHelp } from "./outside.js";
import { results } from "./best.js";
import { eyesRow } from "./eyes.js";

let page = null, d = null, best = null, out = null, eyes = null, at = "", said = "", bad = false, draft = null, notes = "";
const help = h("div", {}), long = h("div", {});
const tell = (text, wrong = false) => { said = text; bad = wrong; draw(); };
const send = async (body) => { try { d = await api("/api/role-cards", body); said = ""; bad = false; draw(); return d; } catch (e) { tell(e.message, true); return false; } };
const choose = async (role, key) => { try { best = await api("/api/best", { role, key }); said = ""; draw(); } catch (e) { tell(e.message, true); } };
const ABOUT = { seeing: "Looks at the picture of a website, when the loaded model can not see or another one sees better.", main: "Told at the start of every chat, unless another role stands in its place.", planning: "Makes the plan for a big job and changes it on the way.", talking: "Counts while you talk with it by voice.", helper: "Always there. What is done when something does not work, one line for each case.", plain: "Two short sentences in place of Main, for talk without work.", compressor: "Meant to sum up the oldest part of a long chat. Not used at the moment: that part is dropped, it can still be searched.", architect: "Is asked outside, before a big plan is made, how it would do the job." };

export async function showRoles(where) {
  page = where; at = ""; said = ""; draft = null;
  forgetFlowUse(); onDraw(draw); notes = notesList();
  try { [d, best, out, eyes] = await Promise.all([api("/api/role-cards"), api("/api/best"), api("/api/outside"), api("/api/browser").catch(() => null), load()]); } catch (e) { said = e.message; bad = true; }
  draw();
}

function open(id) {
  at = id; said = "";
  draft = id === "new" ? { name: "", prompt: "", named: true, words: "", kinds: [], on: true } : structuredClone(d.own.find((r) => r.id === id) || null);
  draw();
  page.parentElement.scrollTop = 0;
  if (id === "main") drawLong(long);
  if (id === "helper" || id === "architect") showHelp(help, id);
}

/** Which model looks at pictures of websites. The choice stands here and nowhere else. */
const seen = () => { const way = value("browser.model"), e = eyes?.eyes; return !e ? "" : !e.models.length ? "no model here can see" : way === "off" ? "the loaded model" : (e.models.find((m) => m.key === e.chosen)?.label || e.best || "the best in the tests"); };
const value = (id) => st.data?.groups.flatMap((g) => g.items).find((x) => x.id === id)?.value;
const seeing = () => [groupsOf(["browser.model", "browser.model_timed"]), eyes?.eyes ? h("div", { class: "perm-card" }, eyesRow(eyes.eyes, async (b) => { try { eyes = await api("/api/browser", b); draw(); } catch (e) { tell(e.message, true); } })) : "",
  h("p", { class: "muted small" }, "Pictures you put into the chat are looked at by the model that is loaded. What it does with a page, and whether it gets the picture at all, stands under Computer use, Browser.")];
const groupsOf = (ids) => h("div", { class: "perm-card" }, !st.data ? "" : rows((st.data.groups.flatMap((g) => g.items) || []).filter((x) => ids.includes(x.id))));
const kindOf = (id) => best.roles.find((r) => r.id === id);
const line = (id, name, about, control) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-label": `Open the role ${name}`, onclick: () => open(id) }, name), about.startsWith("Counts ") || about.startsWith("Stands ") ? h("div", { class: "muted small" }, about) : info(about)), h("span", { class: "answer-wrap" }, control));
const when = (r) => [r.always ? "always" : "", r.named ? `when you say "as ${r.name}"` : "", r.words ? `when you write: ${r.words}` : "", ...r.kinds.map((k) => `for ${kindOf(k)?.name.toLowerCase() || k}`)].filter(Boolean).join(", ") || "never yet: say when";

function list() {
  const told = (id) => line(id, kindOf(id)?.name || id[0].toUpperCase() + id.slice(1), ABOUT[id] || kindOf(id)?.about || "", toggle(!d.off.includes(id), (on) => send({ op: "on", id, on }), id));
  const architect = out?.roles.find((r) => r.id === "architect");
  return [head("The app's roles", "", "Off, at a kind of work: your words and job flow for it do not count. The work itself is done all the same."), h("div", { class: "perm-card" }, line("main", "Main", ABOUT.main, h("span", { class: "muted small" }, d.instead ? `not in use: ${place()} stands in its place` : "in use")), ["planning", ...d.kinds].map(told), line("seeing", "Seeing", ABOUT.seeing, h("span", { class: "muted small" }, seen())),
      line("helper", "Helper", ABOUT.helper, h("span", { class: "muted small" }, "always on")), ...["plain", "compressor"].filter((id) => d.instead === id).map((id) => line(id, id === "plain" ? "Plain chat" : "Compressor", ABOUT[id], inPlace(id, id))), line("architect", "Architect", ABOUT.architect, architect ? toggle(architect.on, async (on) => { try { out = await api("/api/outside", { op: "role", role: "architect", on }); draw(); } catch (e) { tell(e.message, true); } }, "Architect") : "")),
    head(`Your own (${d.own.length})`, button("New role", () => open("new"), "primary"), "A role of your own: a text, and when it counts. In a chat: \"as NAME: \u2026\", or by words you choose."),
    h("div", { class: "perm-card" }, d.own.length ? d.own.map((r) => line(r.id, r.name, r.id === d.instead ? "Stands in place of Main in every chat." : `Counts ${when(r)}.`, toggle(r.on, (on) => send({ op: "own", role: { ...r, on } }), r.name))) : h("div", { class: "muted small pad-y" }, "None yet.")), notes,
    ...(st.data ? [...groups(["learn"]), ...groups(["models"], ["models.idle"])] : [])];
}

const place = () => ({ plain: "Plain chat", compressor: "Compressor" })[d.instead] || d.own.find((r) => r.id === d.instead)?.name || "";
/** One role alone can stand at the start of the chats; off = Main again. */
const inPlace = (id, name) => toggle(d.instead === id, (on) => send({ op: "instead", id: on ? id : "" }), `${name} in place of Main`);
const placeRow = (id, name) => h("div", { class: "perm-card" }, row("Replace Main", "In every chat this text stands at the start and Main's text is left out. Your notes stay.", inPlace(id, name)));
const text = (id, more) => ownText(d, id, { send, tell, title: "The app's own text", ...more });

/** One of the app's own kinds of work. */
let words = {};
function kind(id) {
  const k = kindOf(id), few = k && k.models.filter((m) => !m.out && m.done * 2 >= k.tests.length).length < 2, mine = words[id] ?? d.told[id] ?? "";
  return [head("What it is told", "", "Your words go along whenever this kind of work is done, on top of what the app says anyway."), h("div", { class: "perm-card pad" }, area(mine, 6, "What it is told", (v) => { words[id] = v; }, "For example: Always keep my comments. Ask before a new file is made."), h("div", { class: "row" }, button("Keep", async () => { if (await send({ op: "told", id, text: words[id] ?? mine })) { delete words[id]; tell("Kept."); } }, "primary"))),
    text(id, { help: d.kinds.includes(id) ? "Put into every step of this kind while a job goes by a plan." : id === "talking" ? "Said below your message while you talk and listen. What stands below a line with only --- is shown, not read aloud." : "What the planner is told. Its words in capitals and the numbered form are read back by the app." }),
    k && (d.kinds.includes(id) || id === "planning") ? h("div", { class: "perm-card" }, row("Model", `Counts only while "Auto switch" below is on.${id === "planning" ? " The model race looks for slow, clever models for planning as long as this does not stand on \"whatever is loaded\"; the switch below does not matter for that. Taken when your message is above all about a plan, at its start; the same model then goes on with the work." : ""}${few ? " Fewer than two models have done enough of its tests yet, so \"the best of the tests\" changes nothing for now." : ""}`, h("span", { class: "answer-wrap" }, few ? h("span", { class: "muted small" }, k.models.length ? "too few tests yet to tell the best" : "no tests done yet") : "", h("select", { "aria-label": `Model for ${k.name}`, onchange: (e) => choose(id, e.target.value) }, [["", "the best of the tests"], ["stay", "whatever is loaded"], ...best.here.map((m) => [m.key, m.label])].map(([v, t]) => h("option", { value: v, selected: v === (best.chosen[id] || "") }, t))))), d.kinds.includes(id) ? row("Job flow", "Followed in every step of this kind.", flowPick(`role:${id}`, draw, tell)) : "") : "",
    k ? h("details", { class: "perm-card" }, h("summary", {}, "How well each model did its tests"), results(k)) : ""];
}

/** A role of his own. Nothing is kept until he presses Keep. */
function own() {
  const r = draft, fresh = at === "new", put = (key) => (v) => { r[key] = v; }, tick = (label, on, put_) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: on, onchange: (e) => put_(e.target.checked) }), h("span", {}, label));
  const keep = async () => { if (await send({ op: "own", role: r })) { at = ""; tell(`${r.name} is kept. New messages count.`); } };
  return [h("div", { class: "perm-card" }, row("Name", "What you call it: \"as NAME: ...\".", h("input", { value: r.name, "aria-label": "Name", placeholder: "Such as: Proofreader", oninput: (e) => { r.name = e.target.value; } }))),
    head("What it is told", ""), h("div", { class: "perm-card pad" }, area(r.prompt, 8, "What it is told", put("prompt"), "For example: You read my texts for mistakes. Change nothing else, and list what you changed.")),
    r.id ? placeRow(r.id, r.name) : "", head("When it counts", "", "As many as you like. Several roles can count for one message; the model then gets all of them."), h("div", { class: "perm-card" },
      row("Always", "It counts in every message.", toggle(r.always, put("always"), "Always")), row("By name", "\"as NAME\", \"ask NAME\", \"NAME: \u2026\"", toggle(r.named, put("named"), "When you say its name")),
      row("By words", "It counts when one of these words stands in your message. Put a comma between them.", h("input", { value: r.words || "", "aria-label": "Words", placeholder: "proofread, typos", oninput: (e) => { r.words = e.target.value; } })),
      row("By work", "It counts whenever this kind of work is done.", h("span", { class: "answer-wrap" }, d.kinds.map((k) => tick(kindOf(k)?.name || k, r.kinds.includes(k), (on) => { r.kinds = on ? [...r.kinds, k] : r.kinds.filter((x) => x !== k); }))))),
    head("What it uses", ""), h("div", { class: "perm-card" }, row("Job flow", "", flowPicker(r.flow, put("flow"), draw)), row("Asks", "Your own model does the work. Here it can be told to ask one of your contacts about it first.", contactPicker(out?.contacts || [], r.contact, put("contact"), "nobody"))),
    h("div", { class: "row" }, button("Keep", keep, "primary"), fresh ? "" : button("Remove", async () => { if (await ask(`Remove the role ${r.name}?`) && await send({ op: "own_drop", id: r.id })) { at = ""; draw(); } }))];
}

function draw() {
  if (!page || !d) { if (page && said) page.replaceChildren(h("p", { class: "warn" }, said)); return; }
  const note = h("p", { class: (bad ? "warn" : "note") + (said ? "" : " hidden"), role: "status" }, said);
  if (!at) return page.replaceChildren(note, ...list().flat());
  const title = { main: "Main", helper: "Helper", architect: "Architect", seeing: "Seeing", plain: "Plain chat", compressor: "Compressor", new: "New role" }[at] || kindOf(at)?.name || draft?.name || at[0].toUpperCase() + at.slice(1);
  const body = at === "main" ? [d.instead ? h("p", { class: "note" }, `${place()} stands in place of this text now.`) : "", text("main", { open: true, rows: 18, more: preview() }), long] : at === "plain" || at === "compressor" ? [text(at, { open: true }), placeRow(at, title)] : at === "helper" ? helperPage({ d, contacts: out?.contacts || [], send, tell, draw, below: help }) : at === "architect" ? [help] : at === "seeing" ? seeing() : draft ? own() : kind(at);
  page.replaceChildren(note, h("div", { class: "row tool-back" }, button("\u2190 All roles", () => { at = ""; said = ""; draw(); })), head(title, "", ABOUT[at] || ""), ...body);
}

/** Page Voice: what the model is told while he talks with it. It was a role of its own until 12-31; he looked for it at the voice. */
export function talkingBox(say) {
  const box = h("div", {});
  let c = null, mine = null;
  const post = async (body) => { try { c = await api("/api/role-cards", body); paint(); return c; } catch (e) { say(e.message, true); return false; } };
  const paint = () => box.replaceChildren(h("div", { class: "perm-card pad" }, h("b", {}, "Your words for talking"), area(mine ?? c.told.talking ?? "", 4, "Your words for talking", (v) => { mine = v; }, "For example: Keep it to two sentences. Call me Ghost."),
    h("div", { class: "row" }, button("Keep", async () => { if (await post({ op: "told", id: "talking", text: mine ?? c.told.talking ?? "" })) { mine = null; say("Kept."); } }, "primary"))),
    ownText(c, "talking", { send: post, tell: say, title: "The app's own text", help: "Said below your message while you talk and listen. What stands below a line with only --- is shown, not read aloud." }));
  api("/api/role-cards").then((got) => { c = got; paint(); }).catch((e) => say(e.message, true));
  return [head("What the model is told while you talk", "", "Goes along with every message you speak, so that the answer can be read aloud."), box];
}
