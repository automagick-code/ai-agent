// The page Ways: for each kind of work what the model tries first and what then (core/ways.py). Everywhere, or apart for one project, program or website.
import { api, h } from "./api.js";
import { head, info } from "./opts.js";
import { show } from "./nav.js";

let d = null, at = "all", fresh = { kind: "program", name: "" }, writing = "";
const more = new Set();                                    // places he is just adding, before anything is set there
export const forgetWays = () => { d = null; };
/** On the page of a program or a website: its ways are one click away. */
export const waysButton = (place) => button("What it tries first here\u2026", () => { at = place; more.add(place); d = null; document.querySelector("dialog.storage-window[open]")?.close(); show("Computer use", "Ways"); });

const button = (label, onclick, cls = "") => h("button", { type: "button", class: `btn small ${cls}`, onclick }, label);
const called = (place) => (place === "all" ? "Everywhere" : place === "browser" ? "Your browser, all websites" : place.startsWith("project ") ? `Project: ${d.projects.find((p) => String(p.id) === place.slice(8))?.name || place.slice(8)}` : place.startsWith("program ") ? `Program: ${place.slice(8)}` : `Website: ${place.slice(5)}`);
const FITS = { all: () => true, browser: (k) => k !== "program" && k !== "search", site: (k) => k === "read" || k === "press", program: (k) => k === "program", project: () => true };
const split = (place) => { const [kind, ...name] = place.split(" "); return { place: kind, name: name.join(" ") }; };

export function waysTab(redraw, tell) {
  if (!d) { api("/api/ways").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026")]; }
  const send = async (body) => { try { d = await api("/api/ways", body); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const places = ["all", "browser", ...new Set([...Object.keys(d.places).filter((p) => p !== "all" && p !== "browser"), ...more].sort())];
  if (!places.includes(at)) at = "all";
  const add = () => { const n = fresh.name.trim(); if (!n) return; const place = `${fresh.kind} ${fresh.kind === "site" ? n.replace(/^https?:\/\//, "").split("/")[0].toLowerCase() : fresh.kind === "program" ? n.toLowerCase().split(/[\\/]/).pop().replace(/\.exe$/, "") : n}`; more.add(place); at = place; fresh.name = ""; redraw(); };
  const names = fresh.kind === "project" ? h("select", { "aria-label": "Project", onchange: (e) => { fresh.name = e.target.value; } }, h("option", { value: "" }, "Choose the project"), d.projects.map((p) => h("option", { value: p.id, selected: String(p.id) === fresh.name }, p.name)))
    : h("input", { value: fresh.name, list: "wayNames", "aria-label": "Name", autocomplete: "off", placeholder: fresh.kind === "site" ? "example.com" : "Program, such as photoshop", oninput: (e) => { fresh.name = e.target.value; }, onkeydown: (e) => { if (e.key === "Enter") add(); } });
  return [
    h("div", { class: "perm-card" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Where"), info("The narrowest place counts: a website before your browser, a program or a website before the project, the project before Everywhere. What is not set there follows the wider one.")),
      h("select", { "aria-label": "Where", onchange: (e) => { at = e.target.value; redraw(); } }, places.map((p) => h("option", { value: p, selected: p === at }, called(p))))),
    h("div", { class: "row wrap pad-y" }, h("span", { class: "muted small" }, "One more:"), h("select", { "aria-label": "Kind of place", onchange: (e) => { fresh = { kind: e.target.value, name: "" }; redraw(); } }, [["program", "a program"], ["site", "a website"], ["project", "a project"]].map(([v, t]) => h("option", { value: v, selected: v === fresh.kind }, t))), names,
      h("datalist", { id: "wayNames" }, (fresh.kind === "site" ? d.sites : d.programs).map((n) => h("option", { value: n }))), button("Add", add, "primary"))),
    ...d.kinds.filter((k) => FITS[at.split(" ")[0]](k.id)).map((k) => work(k, send, redraw)),
    at !== "all" && at !== "browser" && d.places[at] ? h("div", { class: "row pad-y" }, button(`Take off all that is set for ${called(at)}`, async () => { const old = at; more.delete(old); if (await send({ drop: old })) { at = "all"; redraw(); } })) : "",
    head("Found out by itself", "", "When one way failed and another one worked, the app remembers it for that website or program and begins there the next time. After a month it tries anew, because websites and programs change."),
    h("div", { class: "perm-card" }, d.found.length ? d.found.map((r) => found(r, send)) : h("div", { class: "muted small pad-y" }, "Nothing yet.")),
    h("p", { class: "muted small" }, "In a job flow, or in your message, a line like \"Ways for programs: window, command\" or \"Ways: browser, natural\" counts for that one job. \"Ways for typing: letters\" makes it type letter by letter.")];
}

/** One kind of work: its ways as a list with a number, a tick, arrows; and "as everywhere". */
function work(k, send, redraw) {
  const own = d.places[at]?.[k.id], rows = own || (at === "all" ? d.usual[k.id] : (d.places.all?.[k.id] || d.usual[k.id])), key = `${at}|${k.id}`;
  const put = (next) => send({ ...split(at), work: k.id, rows: next });
  const move = (n, by) => { const next = rows.map((r) => ({ ...r })); const [r] = next.splice(n, 1); next.splice(n + by, 0, r); put(next); };
  const one = (r, n) => h("div", { class: "perm-row way-row" + (r.on ? "" : " off") }, h("label", { class: "perm-text" }, h("input", { type: "checkbox", checked: r.on, "aria-label": `Use: ${d.labels[r.way]}`, onchange: (e) => put(rows.map((x, i) => (i === n ? { ...x, on: e.target.checked } : x))) }),
    h("span", {}, h("b", {}, `${n + 1}. ${r.way === "own" ? (r.flow ? `Job flow: ${r.flow}` : r.text) : d.labels[r.way]}`), d.missing[k.id][r.way] ? h("div", { class: "muted small" }, `Not there now: ${d.missing[k.id][r.way]}. It is passed over.`) : "")),
  h("span", { class: "answer-wrap" }, n ? h("button", { type: "button", class: "act-ok", "aria-label": "Earlier", title: "Earlier", onclick: () => move(n, -1) }, "\u2191") : "", n < rows.length - 1 ? h("button", { type: "button", class: "act-ok", "aria-label": "Later", title: "Later", onclick: () => move(n, 1) }, "\u2193") : "",
    r.way === "own" ? h("button", { type: "button", class: "act-ok", "aria-label": "Remove", title: "Remove", onclick: () => put(rows.filter((_x, i) => i !== n)) }, "\u00d7") : ""));
  const text = h("input", { "aria-label": "Your own way", placeholder: "In your words: use the export in its File menu", style: "flex:1 1 220px" }), flow = h("select", { "aria-label": "A job flow" }, h("option", { value: "" }, "or a job flow\u2026"), d.flows.map((f) => h("option", { value: f }, f)));
  return h("div", {}, h("h1", {}, k.label), h("div", { class: "perm-card" }, h("div", { class: "muted small pad-y" }, own ? (at === "all" ? "Your order. The first one that is there is taken; does it fail, the next one." : `Your order for ${called(at)}.`) : at === "all" ? "The usual order: does the first one fail, the next one is taken." : "As in the wider place. Change something here and it counts only for this one."),
    rows.map(one), h("div", { class: "row wrap pad-y" }, writing === key ? [text, d.flows.length ? flow : "", button("Add", () => { const t = text.value.trim(), f = flow.value; if (!t && !f) return; writing = ""; put([...rows, { way: "own", on: true, text: f ? "" : t, flow: f }]); }, "primary"), button("Not now", () => { writing = ""; redraw(); })] : button("Add a way of your own", () => { writing = key; redraw(); }),
      own ? button(at === "all" ? "The usual order again" : "As in the wider place", () => put(null)) : "")));
}

const WAY = [["tools", "Its tools"], ["browser", "Your browser"], ["human", "Natural"]];
function found(r, send) {
  const what = { window: "its window", human: "natural, with mouse and keyboard", command: "a command", letters: "text typed letter by letter", browser: "your browser", tools: "its tools" }[r.way];
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), h("div", { class: "muted small" }, r.his ? "Set by you" : `${r.site ? "" : `Works: ${what}. `}${r.why} ${new Date(r.at * 1000).toLocaleDateString([], { month: "short", day: "numeric" })}`)),
    r.site ? h("select", { "aria-label": `What works on ${r.name}`, onchange: (e) => send({ site: r.name, way: e.target.value }) }, [...WAY, ["", "Forget it"]].map(([v, t]) => h("option", { value: v, selected: v === r.way }, t))) : button("Forget it", () => send({ forget: r.id })));
}
