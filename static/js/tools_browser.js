// Page "Your browser": the switch, how the extension gets into his browser, and ONE list of websites: "All websites" on top, below it each of his, and every one opens (core/site_own.py; his word 12-27 14:00).
import { api, h } from "./api.js";
import { manner, said } from "./manner.js";
import { waysButton } from "./ways.js";
import { siteLists } from "./site_lists.js";
import { gray, steps } from "./browser_setup.js";
import { partsOf } from "./site_parts.js";
import { load as loadAll, head, st as set, settingRow, info } from "./opts.js";
import { week, visited, visits, forgetVisits } from "./diary_sites.js";

let st = null, fresh = { name: "", what: "use" };
const open = new Set(), SHOWN = 25;
let all = false, look = "", sites = null;                  // sites: the window with the list (his word 12-28 23:50: it gets long)
function openSites() {
  sites = h("dialog", { class: "dialog storage-window", "aria-label": "Your list of websites" }, h("div", { class: "row window-head" }, h("h1", {}, "Websites"), h("button", { type: "button", class: "btn small", onclick: () => sites.close() }, "Close")), h("div", { class: "scroll" }, h("div", { class: "page" })));
  const mine = sites; sites.addEventListener("close", () => { mine.remove(); look = ""; });
  document.body.append(sites); sites.showModal();
}
const when = (at) => new Date(at * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
/** gone.js, "See them": the list of what went is open when he gets here. */
export const showGone = () => { open.add("gone"); st = null; setTimeout(function look(n = 0) { const card = document.getElementById("goneCard"); if (card) card.scrollIntoView({ block: "center" }); else if (n < 20) setTimeout(look, 150, n + 1); }, 150, 0); };
export const forgetBrowser = () => { st = null; forgetVisits(); };
const WHAT = [["use", "may work there"], ["login", "may work there and sign in"], ["never", "never"]];

export function browserTab(redraw, tell) {
  const items = set.data.groups.find((g) => g.id === "browser").items, first = ["browser.on", "browser.whole", "browser.place", "browser.pointer", "browser.tabs", "browser.tabs_most", "browser.tabs_idle", "browser.tabs_wait", "browser.keep_way", "browser.with", "browser.sight", "browser.behind", "browser.frames"], usual = items.filter((x) => !first.includes(x.id) && !x.id.startsWith("browser.model"));
  const top = [head("Working in your browser", ""), h("div", { class: "perm-card" }, first.map((id) => items.find((x) => x.id === id)).filter(Boolean).map(settingRow), h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Which model looks at pages"), h("div", { class: "muted small" }, "Chosen at the role \"Seeing\".")), h("button", { type: "button", class: "btn small", onclick: () => show("Chat", "Roles") }, "Open Roles")))];
  const load = () => api("/api/browser").then((d) => { st = d; redraw(); if (!d.there) return api("/api/browser", { connect: true }); }).catch((e) => tell(e.message, true));
  if (!st) { load(); return [...top, h("p", { class: "muted small" }, "Loading…")]; }
  const send = async (body) => { try { st = await api("/api/browser", body); if (st.said) tell(st.said); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const button = (label, onclick, first) => h("button", { type: "button", class: "btn small" + (first ? " primary" : ""), onclick }, label);
  const pick = (value, onchange, more = []) => h("select", { "aria-label": "What the model may do there", onchange: (e) => onchange(e.target.value) }, [...WHAT, ...more].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
  const isnew = st.state === "new", go = { look: load, tell };
  const line = st.there ? h("p", { class: "small" }, `\u25cf Connected to ${st.browser || "your browser"}.`) : isnew ? steps(st.folder, go)
    : h("div", { class: "perm-card" }, h("p", { class: "small" }, "Your browser is closed, or the extension is switched off there. Symphony connects by itself when it is open."), steps(st.folder, { ...go, again: true }));
  if (isnew) wait(load);
  const name = h("input", { value: fresh.name, "aria-label": "Website", placeholder: "Website, such as example.com", autocomplete: "off", oninput: (e) => { fresh.name = e.target.value; } });
  const fold = (id, title, right, body) => h("div", { class: "with-sub" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("button", { type: "button", class: "link tool-name", "aria-expanded": String(open.has(id)), onclick: () => { if (open.has(id)) open.delete(id); else open.add(id); redraw(); } }, `${open.has(id) ? "\u25be" : "\u25b8"} ${title}`), right.note ? h("div", { class: "muted small" }, right.note) : ""), h("span", { class: "answer-wrap" }, right.control)), open.has(id) ? h("div", { class: "sub-rows" }, body()) : "");
  const fit = st.rules.filter((r) => !look || [r, ...r.below].some((x) => x.name.includes(look.toLowerCase().trim()))), rules = (all || look ? fit : fit.slice(0, SHOWN)).map((r) => { const n = Object.keys(r.own).length; return fold(r.name, r.name, { note: [r.word, r.at ? `last there ${when(r.at)}${r.times > 1 ? `, opened ${r.times} times` : ""}` : "", visited(r.name), n ? `${n} thing${n > 1 ? "s" : ""} set apart from the others` : "", works(r), r.below.length ? `${r.below.length} part${r.below.length > 1 ? "s" : ""} below it` : "", said(st.manner[`site ${r.name}`])].filter(Boolean).join(", "), control: pick(r.what, (what) => send({ rule: what === "drop" ? { name: r.name, what: "", drop: true } : { name: r.name, what } }), [...(r.what ? [] : [["", "as for all websites"]]), ["drop", "take off the list"]]) }, () => [...visits(r.name, did(r)), ...below(r, { usual, send, fold, pick, button }), wayRow(r, send), ...site(r, usual, send, st.groups.find((g) => g.id === r.group)), ...manner(st.manner[`site ${r.name}`] || {}, { ...st.manner.browser, ...st.manner[`kind ${r.group}`] }, (put) => send({ manner: { kind: "site", name: r.name, put } }), r.name, true)]); });
  const inside = () => [
    week(redraw),
    st.rules.length > 8 ? h("div", { class: "row pad-y" }, h("input", { type: "search", id: "siteLook", value: look, placeholder: `Find one of ${st.rules.length}`, "aria-label": "Find a website in the list", oninput: (e) => { look = e.target.value; const at = e.target.selectionStart; redraw(); const again = document.getElementById("siteLook"); again?.focus(); again?.setSelectionRange(at, at); } })) : "",
    h("div", { class: "perm-card" }, rules.length ? rules : h("div", { class: "muted small pad-y" }, look ? "None with these letters." : "None yet."), !all && !look && fit.length > SHOWN ? button(`Show all ${fit.length}`, () => { all = true; redraw(); }) : "",
      h("div", { class: "row pad-y", style: "flex-wrap:wrap" }, name, pick(fresh.what, (what) => { fresh.what = what; }), button("Add", async () => { const n = fresh.name.trim(); if (n && await send({ rule: fresh })) { open.add(st.rules.find((x) => n.includes(x.name))?.name || n); fresh = { name: "", what: "use" }; redraw(); } }, true)))];
  if (sites?.isConnected) { const box = sites.querySelector(".scroll"), top_ = box.scrollTop; box.querySelector(".page").replaceChildren(...[inside()].flat()); box.scrollTop = top_; }
  const last = st.rules.find((r) => r.at);
  return [isnew ? line : "", ...[gray(isnew, ...top)].flat(), isnew ? "" : line, ...[gray(isnew,
    head("Websites", "", "One list for the whole app: those you set, and those the model went to by itself. What you do not set for a website follows its kind, further down."),
    h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, `Your list of websites (${st.rules.length})`), h("div", { class: "muted small" }, last ? `The last one: ${last.name}, ${when(last.at)}. What it did on each, and what it may do there.` : "What it did on each, and what it may do there.")), button("Open the list", () => { openSites(); redraw(); }, true))),
    head("What it may do, by kind of website", "", "First counts what you set for the one website in your list, then its kind from the top down, then \"All websites\"."),
    h("div", { class: "perm-card" },
      fold("*", "All websites", { note: ["What counts where nothing else is set.", said(st.manner.browser)].filter(Boolean).join(" "), control: "" }, () => [...usual.map(settingRow), ...manner(st.manner.browser || {}, null, (put) => send({ manner: { kind: "browser", put } }), "your browser", true)]),
      st.groups.map((g) => fold(`kind ${g.id}`, g.name, { note: g.ready ? apart(g, usual) : "Counts once the lists of websites are fetched, further down on this page.", control: info(g.help) },
        () => usual.filter((x) => x.type === "choice").map((x) => answer(x, g.own[key(x)], `As for all websites (${called(x, x.value)})`, x.choices, g.name, (v) => send({ group: { id: g.id, put: { [key(x)]: v } } }))).concat(manner(st.manner[`kind ${g.id}`] || {}, st.manner.browser || {}, (put) => send({ manner: { kind: "kind", name: g.id, put } }), g.name, true))))),
    ...closed(st.mine, send, fold, button, usual.find((x) => x.id === "browser.mine")),
    ...siteLists(redraw, tell, load))].flat()];
}

let waits = 0;
/** Nobody has to press anything: it looks whether the extension has come, while this page is open. */
function wait(load) {
  clearTimeout(waits);
  waits = setTimeout(async () => {
    if (!document.querySelector(".setup-card")) return;
    try { if ((await api("/api/browser/state")).state !== "new") { await loadAll(); return load(); } } catch { /* later */ }
    wait(load);
  }, 2500);
}

const key = (x) => (x.id === "browser.sites" ? "go" : x.id.slice(8)), called = (x, v) => x.choices.find((c) => c[0] === v)?.[1] || "";
/** What is set apart for a kind of website, in one line. */
const apart = (g, usual) => usual.filter((x) => g.own[key(x)]).map((x) => `${x.label}: ${called(x, g.own[key(x)])}`).concat(said(st.manner[`kind ${g.id}`]) || []).join(" \u00b7 ") || "As for all websites.";
const answer = (x, value, usually, choices, where, put) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, x.label), x.help ? info(x.help) : ""), h("select", { "aria-label": `${x.label}, ${where}`, onchange: (e) => put(e.target.value) }, h("option", { value: "" }, usually), choices.map(([v, t]) => h("option", { value: v, selected: v === value }, t))));

/** Cookies of websites he closes: where it is not sure whether he has a login, and what went (core/site_mine.py). */
function closed(m, send, fold, button, row) {
  if (!m.on && !m.log.length && !m.maybe.length && !m.logins.length) return [];
  const say = (name, is) => send({ login: { name, is } }), line = (name, ...more) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, name), h("span", { class: "answer-wrap" }, more));
  return [head("Cookies of websites you close", "", row?.help || ""), h("div", { class: "perm-card", id: "goneCard" },
    m.maybe.length ? fold("maybe", `Do you have a login there? (${m.maybe.length})`, { note: "Not sure, so their cookies stay until you say it. Once for each website.", control: "" }, () => m.maybe.map((n) => line(n, button("Yes, keep them", () => say(n, "login")), button("No login", () => say(n, "no"))))) : "",
    m.logins.length ? fold("logins", `Seen signed in (${m.logins.length})`, { note: "They count as \"Websites where you have a login\".", control: "" }, () => m.logins.map((n) => line(n, button("No login", () => say(n, "no"))))) : "",
    fold("gone", `What went${m.log.length ? ` (${m.log.length})` : ""}`, { note: !m.log.length ? "Nothing yet." : `The last: ${m.log[0][1]}, ${when(m.log[0][0])}${m.log[0][3] === "show" ? ", only shown" : ""}`, control: "" }, () => m.log.map(([t, n, c, how]) => h("div", { class: "small site-did" }, h("span", { class: "muted" }, `${when(t)}  `), `${n}: ${c} cookie${c === 1 ? "" : "s"} ${how === "show" ? "would go" : "deleted"}`))))];
}

/** What the model did there, the newest first (core/site_visits.py). */
function did(r) {
  return r.did.length ? [h("div", { class: "perm-row" }, h("div", { class: "perm-text", style: "flex:1" }, h("b", {}, "What it did there"), h("ul", { class: "small site-did" }, r.did.map(([at, text]) => h("li", {}, h("span", { class: "muted" }, `${when(at)}  `), text)))))] : [];
}

const WAY = [["tools", "The quick reader"], ["browser", "Only your browser"], ["human", "Only like a person, with mouse and keyboard"]];
const works = (r) => (r.way ? `works: ${WAY.find((w) => w[0] === r.way.way)?.[1].toLowerCase()}${r.way.his ? " (you said so)" : ""}` : "");
/** What it found out about getting in there; he can say it himself. up: what counts for the website above a part. */
const wayRow = (r, send, up) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "What works here"), h("div", { class: "muted small" }, !r.way ? (up ? "Nothing of its own: the same as for the whole website." : "Nothing special found out: it takes the usual ways one after the other.") : r.way.his ? "You said so. It stays." : `Found out ${when(r.way.at)}. After a month it is tried anew.`)),
  h("select", { "aria-label": `What works on ${r.name}`, onchange: (e) => send({ way: { name: r.name, way: e.target.value } }) }, h("option", { value: "" }, up ? `As for ${up.name}` : "It finds out by itself"), WAY.map(([v, t]) => h("option", { value: v, selected: v === r.way?.way }, t))));
/** The parts of a website: search.ebay.com, ebay.com/sch (his word 01-01 06:48). One comes by itself when the model was on it, or when the usual way failed there and another one worked. */
function below(r, { usual, send, fold, pick, button }) {
  const add = h("input", { placeholder: `search.${r.name} or ${r.name}/search`, "aria-label": `A part of ${r.name}`, autocomplete: "off" }), put = async () => { if (add.value.trim()) await send({ below: { of: r.name, name: add.value } }); };
  add.onkeydown = (e) => { if (e.key === "Enter") put(); };
  const kind = st.groups.find((g) => g.id === r.group), over = { own: { ...kind?.own, ...r.own } };
  return [fold(`below ${r.name}`, `Parts of this website (${r.below.length})`, { note: "Each can have settings of its own. What is not set there comes from the website.", control: "" }, () => [
    ...r.below.map((p) => { const n = Object.keys(p.own).length, area = p.name.includes("/");
      return fold(p.name, p.name, { note: [p.at ? `last there ${when(p.at)}${p.times > 1 ? `, opened ${p.times} times` : ""}` : "", works(p), n ? `${n} thing${n > 1 ? "s" : ""} set apart` : "", said(st.manner[`site ${p.name}`])].filter(Boolean).join(", ") || "the same as the whole website",
        control: [area ? "" : pick(p.what, (what) => send({ rule: { name: p.name, what } }), [["", `as for ${r.name}`]]), button("Take off", () => send({ below: { of: r.name, name: p.name, drop: true } }))] },
      () => [wayRow(p, send, r), ...site(p, usual, send, over, r.name), ...manner(st.manner[`site ${p.name}`] || {}, { ...st.manner.browser, ...st.manner[`kind ${r.group}`], ...st.manner[`site ${r.name}`] }, (x) => send({ manner: { kind: "site", name: p.name, put: x } }), p.name, true)]); }),
    h("div", { class: "row pad-y" }, add, button("Add a part", put))])];
}

/** One website: the same rows as for all, each with "as for all websites" on top. */
function site(r, usual, send, kind, above = "") {
  const put = (more) => send({ own: { name: r.name, put: more } }), kinds = usual.filter((x) => x.type === "choice" && x.id !== "browser.sites"), own = r.own;
  const one = (x) => { const id = x.id.slice(8), up = kind?.own[id], choices = id === "pay" ? [...x.choices.filter((c) => c[0] !== "yes"), ["limit", "Allow up to an amount"], ...x.choices.filter((c) => c[0] === "yes")] : x.choices;
    return answer(x, own[id], up ? `${above ? `As for ${above}` : "As for its kind"} (${up === "limit" ? "Allow up to an amount" : called(x, up)})` : `As for all websites (${called(x, x.value)})`, choices, r.name, (v) => put({ [id]: v })); };
  const field = (id, label, help, more) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, label), help.length > 64 ? info(help) : h("div", { class: "muted small" }, help)), h("input", { value: own[id] ?? "", "aria-label": `${label}, ${r.name}`, autocomplete: "off", onchange: (e) => put({ [id]: e.target.value }), ...more }));
  const note = h("textarea", { rows: 3, "aria-label": `Your own words for ${r.name}`, placeholder: "For example: always choose standard shipping, never the newsletter. Search in the section Tools first.", style: "width:100%", onchange: (e) => put({ note: e.target.value }) }); note.value = own.note || "";
  return [...partsOf(r, send), ...kinds.flatMap((x) => [one(x), ...(x.id === "browser.pay" && own.pay === "limit" ? [
    field("most", "At most", "In the money the page shows. The app reads the price on the page itself, not the model. Can it not read one, or is it more: you are asked.", { type: "number", min: 0, step: "any", placeholder: "25" }),
    field("words", "Only for", "Words of the thing; one of them has to stand on the page. Empty = anything.", { placeholder: "coffee filters, Hario V60" }),
    field("left", "How often", "1 = one time only. Empty = no limit.", { type: "number", min: 0, placeholder: "1" }), field("until", "Until", "The last day it counts. Empty = no end.", { type: "date" })] : []), ...(x.id === "browser.forget" && ["new", "all"].includes(own.forget || kind?.own.forget || x.value) ? [field("wait", "How long after that", "Seconds. Empty = as for all websites.", { type: "number", min: 0, placeholder: String(usual.find((y) => y.id === "browser.forget_wait")?.value ?? 30) })] : [])]),
    h("div", { class: "perm-row" }, h("div", { class: "perm-text", style: "flex:1" }, h("b", {}, "Your own words for this website"), h("div", { class: "muted small" }, above ? `The model reads them with every page there, together with those for ${above}.` : "The model reads them with every page there, before those for all websites."), note)), h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "How it is done here"), h("div", { class: "muted small" }, own.flow ? "Each time the model comes here it is told to follow these steps." : "Nothing is kept: the model finds its own way each time. To keep one: say \"save how you did it on this website\" in the chat, or press \"Keep this as the way to do it here\" at a visit above.")), h("select", { "aria-label": `Job flow for ${r.name}`, onchange: (e) => put({ flow: e.target.value }) }, h("option", { value: "" }, above ? `As for ${above}` : "Nothing, it finds its own way"), [...new Set([...st.flows, ...(own.flow ? [own.flow] : [])])].map((f) => h("option", { value: f, selected: f === own.flow }, f)))), waysButton(`site ${r.name}`)];
}
