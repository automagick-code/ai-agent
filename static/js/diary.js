// The diary of what the agent did (core/diary.py): one card for each session, in sentences the app builds from its own log. Used by the page Activity, the box beside the chat, and the visits to a website (diary_sites.js).
import { api, h } from "./api.js";
import { pills } from "./opts.js";
import { askText } from "./dialog.js";
import { rows as stepLines, whyNot, called } from "./act_line.js";

const DAYS = [["1", "Today"], ["2", "2 days"], ["7", "7 days"], ["30", "30 days"], ["400", "All"]];
const KINDS = [["", "Everything"], ["look", "To look at, not seen yet"], ["red", "With something red"], ["away", "While I was away"], ["timer", "Timed jobs"], ["site", "In my browser"], ["site+net", "On the internet"], ["program", "In programs"], ["files", "With files"], ["commands", "With commands"], ["failed", "Something did not work"], ["refused", "Something not allowed"]];
const WHO = { timer: "a timed job", outside: "from a trusted connection" };
const at = { days: "7", kind: "", find: "" }, open = new Set(), steps = {};
let summing = "", page = null, d = null, said = "", busy = 0, how = null, drawn = "";
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
export const day = (s) => { const x = new Date(s * 1000), back = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(x).setHours(0, 0, 0, 0)) / 86400000); return back === 0 ? "Today" : back === 1 ? "Yesterday" : x.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric", ...(back > 300 ? { year: "numeric" } : {}) }); };

/** Pieces of a sentence; a red one opens its line of the log. */
export function bits(list) {
  const show = (b) => (e) => { e.preventDefault(); dispatchEvent(new CustomEvent("agent-open", { detail: b.ids[b.ids.length - 1] })); };
  return list.flatMap((b, n) => [n ? "; " : "", b.red ? h("span", { class: "diary-red", role: "button", tabindex: "0", title: "See this step", onclick: show(b), onkeydown: (e) => { if (e.key === "Enter") show(b)(e); } }, b.t) : b.t]);
}
export const pageLink = (url) => (/^https?:/.test(url || "") ? h("a", { class: "small act-page", href: url, target: "_blank", rel: "noreferrer", title: url }, "Open the page") : "");
/** The steps behind one part, each with what he can follow: links, whole paths, folders, reasons (his word 12-29 00:18: "it just needs to give me more of an ability to follow up"). */
function behind(p, all, home, send) {
  const ids = new Set(p.bits.flatMap((b) => b.ids)), mine = all.filter((r) => ids.has(r.id)), out = [], seen = new Set();
  const link = (url, text) => h("a", { href: url, target: "_blank", rel: "noreferrer", title: url }, text || url);
  const one = (r, ...what) => out.push(h("li", {}, h("span", { class: "muted small" }, `${new Date(r.at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}  `), what, whyNot(r) ? h("div", { class: "act-why" }, whyNot(r)) : ""));
  for (const r of mine) {
    const paths = [["made", "made"], ["changed", "changed"], ["gone", "deleted"]].flatMap(([k, say]) => (r.files[k] || []).map((x) => [x, say])), bare = r.what.split("\n")[0], url = /https?:\/\/\S+/.exec(r.what)?.[0];
    if (p.kind === "files" || paths.length && p.kind !== "commands") for (const [path, say] of paths) { if (seen.has(path + say)) continue; seen.add(path + say); one(r, `${say} `, h("b", {}, path), h("span", { class: "muted small" }, home && path.toLowerCase().startsWith(home.toLowerCase()) ? " in the folder of this job " : " "), say === "deleted" ? "" : h("button", { type: "button", class: "link small", onclick: () => send({ folder: path }) }, "Open the folder")); }
    else if (r.tool === "web_fetch" && url) one(r, "read ", link(url));
    else if (r.tool === "web_search") one(r, `searched for \u201c${bare}\u201d`);
    else if (r.tool === "browser" || r.tool === "computer") one(r, bare, " ", /^https?:/.test(r.files.url || "") ? link(r.files.url, "Open the page") : "");
    else if (r.tool === "run_command") one(r, h("code", {}, bare.slice(0, 300)));
    else one(r, `${called(r.tool)}: `, h("b", {}, bare.slice(0, 300) || "the folder of this job"));
  }
  return h("ol", { class: "act-steps diary-behind" }, out.length ? out : h("li", { class: "muted" }, "Nothing more is known about it."));
}

/** The model's own summary (core/diary_model.py) stands above the app's lines and is marked as what it is. */
function words(s) {
  const w = s.words;
  if (!w) return "";
  if (!w.text) return w.why ? h("div", { class: "muted small" }, `The model's summary is not shown: ${w.why}`) : "";
  return h("div", { class: "diary-words" }, h("div", { class: "muted small" }, `In the model's words${w.older ? `, before the last ${w.older} step${w.older > 1 ? "s" : ""}` : ""}`), w.text,
    w.added.length ? h("div", { class: "small" }, h("span", { class: "muted" }, "Added by the app, the model did not say it: "), w.added.flatMap((t, n) => [n ? "; " : "", h("span", { class: "act-why" }, t)])) : "");
}

/** One session. use: { send(body) for the steps, tick(session), title(chat), goTo(chat), short, sum(session) } */
export function session(s, use) {
  const key = `steps-${s.key}`, meta = [s.waited && `and ${s.waited} waiting for you`, WHO[s.who], s.away && "you were away", s.now && "still working"].filter(Boolean).join(", ");
  const list = h("div", { class: "act-rows" }), fill = async () => { try { steps[s.key] = (await api(`/api/diary?steps=${encodeURIComponent(s.key)}`)).rows; put(); } catch (e) { list.textContent = e.message; } };
  const put = () => list.replaceChildren(...stepLines(steps[s.key], { title: s.fors[0], open, send: async (body) => { await use.send(body); delete steps[s.key]; } }));
  if (open.has(key)) { if (steps[s.key]) put(); else fill(); }
  return h("div", { class: `${use.short ? "diary-short" : "perm-card diary-card"}${s.seen ? " seen" : ""}` },
    h("div", { class: "diary-head" }, h("i", { class: `act-dot l${s.look ? 2 : s.seen ? 0 : 1}` }), h("span", { class: "grow" }, h("b", {}, s.began), `, ${s.long}`, meta ? h("span", { class: "muted small" }, ` ${meta}`) : ""),
      s.seen ? "" : h("button", { type: "button", class: "act-ok", title: "OK, seen: all of this", "aria-label": "OK, seen: all of this", onclick: () => use.tick(s) }, "\u2713")),
    h("div", { class: "diary-for" }, h("span", { class: "muted" }, "For: "), s.fors.slice(0, 4).flatMap((t, n) => [n ? h("span", { class: "muted" }, ", then ") : "", `\u201c${t}\u201d`]), s.fors.length > 4 ? h("span", { class: "muted" }, ` and ${s.fors.length - 4} more`) : ""),
    words(s), s.parts.map((p, n) => {
      const id = `part-${s.key}-${n}-${p.name}`, on = open.has(id), flip = async () => { if (open.has(id)) open.delete(id); else { open.add(id); if (!steps[s.key]) try { steps[s.key] = (await api(`/api/diary?steps=${encodeURIComponent(s.key)}`)).rows; } catch { steps[s.key] = []; } } use.again(); };
      return h("div", { class: "diary-part" + (p.kind === "failed" ? " diary-failed" : "") }, h("button", { type: "button", class: "link diary-open", "aria-expanded": String(on), title: on ? "Fold it" : "See each of them", onclick: flip }, on ? "\u25be " : "\u25b8 ", h("b", {}, p.name)), p.long ? h("span", { class: "muted" }, `, ${p.long}`) : "", ": ", bits(p.bits), ". ", pageLink(p.url), on && steps[s.key] ? behind(p, steps[s.key], s.home, use.send) : "");
    }),
    use.short ? "" : h("div", { class: "row diary-do" }, h("button", { type: "button", class: "link small", "aria-expanded": String(open.has(key)), onclick: () => { if (open.has(key)) open.delete(key); else open.add(key); use.again(); } }, open.has(key) ? "Hide the steps" : s.steps > 1 ? `All ${s.steps} steps` : "The step"), h("button", { type: "button", class: "link small", title: "What worked here, step by step, for the next time", onclick: () => keep(s.key, "", s.fors[0].split(/\s+/).slice(0, 5).join(" ").replace(/[^\w .,()+-]/g, ""), (t) => { said = t; draw(); }) }, "Keep as a job flow"), use.title(s.chat) ? h("button", { type: "button", class: "link small", onclick: () => use.goTo(s.chat) }, "Open the chat") : "", use.sum?.(s) || ""),
    !use.short && open.has(key) ? list : "");
}

// ---------- the page ----------
/** given: { send, title(chat), goTo(chat), fresh() = how many lines are not seen, seenAll() } */
export function diaryPage(given) {
  how = given;
  if (!page) page = h("div", {});
  get();
  return page;
}
/** Shown when he switched it on: the model sums one session up. */
function sum(s) {
  if (!d?.say || d.say === "off") return "";
  const link = (label, onclick) => h("button", { type: "button", class: "link small", onclick }, label);
  if (summing === s.key || d.busy === s.key) return h("span", { class: "muted small" }, "The model sums it up\u2026 ", link("Stop", () => api("/api/diary", { stop: true }).catch(() => {})));
  return link(s.words?.text ? "Sum it up anew" : "Sum it up", async () => { summing = s.key; draw(); let text = ""; try { await api("/api/diary", { sum: s.key }); } catch (e) { text = /stopped/.test(e.message) ? "" : e.message; } summing = ""; await get(); if (text) { said = text; draw(); } });
}
/** What worked becomes a job flow (core/keep_way.py). site: only that website, and the way to do it there from now on. */
export async function keep(key, site, first, say) {
  const name = await askText(site ? `Keep this as the way to do it on ${site}. A name for the job flow:` : "Keep this as a job flow. Its name:", first);
  if (!name?.trim()) return;
  try { say((await api("/api/diary", { keep: key, name, ...(site ? { site } : {}) })).said); } catch (e) { say(e.message); }
}
export const lookAt = () => { at.kind = "look"; at.days = "400"; at.find = ""; d = null; page?.replaceChildren(); };
export const forget = () => { page = null; d = null; said = ""; };

async function get() {
  const mine = ++busy;
  try { const got = await api("/api/diary?" + new URLSearchParams(at)); if (mine === busy) { d = got; said = ""; draw(); } } catch (e) { said = e.message; draw(); }
}
export const again = () => { if (page?.isConnected) return get(); };

export async function tick(s, after) {
  try { await api("/api/diary", { seen: s.runs, last: s.last }); delete steps[s.key]; } catch (e) { said = e.message; }
  await after?.();
}

function draw() {
  if (!page) return;
  if (!d) return page.replaceChildren(h("p", { class: said ? "warn" : "muted small" }, said || "Loading\u2026"));
  const pick = (key, list, label) => h("select", { "aria-label": label, onchange: (e) => { at[key] = e.target.value; get(); } }, list.map(([v, t]) => h("option", { value: v, selected: at[key] === v }, t)));
  const find = page.querySelector(".act-find") || h("input", { type: "search", class: "act-find", value: at.find, placeholder: "Search: a website, a file, a job", "aria-label": "Search the diary", oninput: (e) => { at.find = e.target.value; clearTimeout(draw.wait); draw.wait = setTimeout(get, 300); } });
  const typing = document.activeElement === find, use = { ...how, tick: (s) => tick(s, () => how.changed()), again: draw, sum }, out = [];
  let head = "";
  for (const s of d.sessions) { const now = day(s.at); if (now !== head) { out.push(h("h2", { class: "diary-day" }, now)); head = now; } out.push(session(s, use)); }
  page.replaceChildren(h("div", { class: "row act-top" }, pick("days", DAYS, "Time"), pick("kind", KINDS, "Which"), find, how.fresh() ? button("All seen", how.seenAll) : ""),
    said ? h("p", { class: "warn", role: "status" }, said) : "", ...(out.length ? out : [h("div", { class: "perm-card" }, h("div", { class: "muted small pad-y" }, at.kind === "look" ? "Nothing that needs a look." : "Nothing here."))]),
    d.cut ? h("p", { class: "muted small" }, "There is more, and the oldest one here may not be whole. Choose fewer days or search.") : "");
  if (typing) find.focus();
}

// ---------- beside the chat ----------
/** What it did in this chat, in a few lines that never get more (core/activity_short.py). chat: its number. given: { all() = shows the page, changed(), send() } */
export async function beside(side, chat, given) {
  let d = null;
  try { d = chat ? await api("/api/activity?" + new URLSearchParams({ short: chat })) : null; } catch { return; }
  const now = JSON.stringify([chat, d]);
  if (now === drawn) return;
  drawn = now;
  if (!d?.steps) return side.replaceChildren();
  const red = d.look.reduce((n, x) => n + x.n, 0), show = (x) => dispatchEvent(new CustomEvent("agent-open", { detail: x.ids[0] }));
  side.replaceChildren(h("details", { class: "act-side", open: !open.has("beside-shut"), ontoggle: (e) => { if (e.target.open) open.delete("beside-shut"); else open.add("beside-shut"); } },
    h("summary", {}, h("i", { class: `act-dot l${red ? 2 : 1}` }), `What it did${red ? `: ${red} to look at` : ""}`),
    d.look.slice(0, 3).map((x) => h("div", { class: "row act-look" }, h("button", { type: "button", class: "link small act-why", title: "See the newest of them", onclick: () => show(x) }, `${x.say}${x.n > 1 ? ` (${x.n})` : ""}`), h("button", { type: "button", class: "act-ok", title: "OK, seen", "aria-label": `OK, seen: ${x.say}`, onclick: () => given.send({ seen: x.ids }) }, "\u2713"))),
    d.look.length > 3 ? h("div", { class: "muted small" }, `And ${d.look.length - 3} more kinds.`) : "",
    h("table", { class: "act-sums" }, h("tbody", {}, d.lines.map((x) => h("tr", { title: x.all.join("\n") }, h("td", { class: "muted" }, x.name), h("td", {}, x.says))))),
    h("div", { class: "row" }, h("button", { type: "button", class: "link small", onclick: given.all }, "See everything"), d.failed ? h("span", { class: "muted small" }, `${d.failed} of ${d.steps} steps did not work`) : "")));
}
