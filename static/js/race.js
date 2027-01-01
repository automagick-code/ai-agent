// Page Models, Model management, the race (core/race.py, web/race_run.py): new models against his own, one at a time, and the report on each.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { row } from "./opts.js";

let d = null, timer = 0, said = "", typed = "";
export const forgetRace = () => { d = null; said = ""; clearTimeout(timer); };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const day = (at) => (at ? new Date(at * 1000).toLocaleDateString([], { month: "short", day: "numeric" }) : "");
const opened = new Set();                              // what he unfolded stays open: the page is drawn anew every few seconds while something runs (12-31: it shut itself)
const fold = (key, title, ...more) => h("details", { class: "perm-card", open: opened.has(key), ontoggle: (e) => (e.target.open ? opened.add(key) : opened.delete(key)) }, h("summary", {}, title), ...more);
/** Kind of work by kind of work: the new one beside the best of his, on the same tests. */
function marks(rows, key = "now") {
  const cell = (n) => (n == null ? "\u2013" : `${n}%`);
  return h("details", { class: "small race-marks", open: opened.has(`m-${key}`), ontoggle: (e) => (e.target.open ? opened.add(`m-${key}`) : opened.delete(`m-${key}`)) }, h("summary", {}, "What it is compared in"),
    h("table", {}, h("thead", {}, h("tr", {}, ["Kind of work", "This one", "Your best", ""].map((x) => h("th", {}, x)))), h("tbody", {}, rows.map((r) => h("tr", {}, h("td", { title: r.about || "" }, r.role), h("td", { class: r.right != null && r.was != null && r.right > r.was ? "good" : "" }, cell(r.right)), h("td", {}, cell(r.was)), h("td", { class: "muted" }, [r.than, r.of ? `${r.done} of ${r.of} tests` : ""].filter(Boolean).join(", ")))))));
}
const short = (repo) => h("a", { href: `https://huggingface.co/${repo}`, target: "_blank", rel: "noreferrer" }, h("b", {}, repo.split("/")[1].replace(/-GGUF$/i, "")));

/** settings: the rows of the group "race" from tools.js. */
export function raceTab(redraw, tell, settings) {
  if (!d) { api("/api/race").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [h("p", { class: "muted small" }, "Loading\u2026"), ...settings]; }
  const send = async (body) => { try { d = await api("/api/race", body); said = ""; } catch (e) { said = e.message; } redraw(); };
  clearTimeout(timer);
  if (d.looking || d.rows.some((r) => ["getting", "testing"].includes(r.state))) timer = setTimeout(async () => { const here = document.querySelector("[data-race]"); if (!here) return; if (here.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return redraw(); d = await api("/api/race").catch(() => d); redraw(); }, d.looking ? 1500 : 6000);
  const of = (...states) => d.rows.filter((r) => states.includes(r.state));
  const card = (title, rows, line, empty = "") => (rows.length || empty ? h("div", { class: "perm-card" }, h("h2", {}, title), rows.length ? rows.map(line) : h("div", { class: "muted small pad-y" }, empty)) : "");
  const line = (r, more, ...buttons) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, short(r.repo), h("span", { class: "muted small" }, `  ${[r.quant, r.gb ? `${r.gb} GB` : "", r.slow ? "slow" : ""].filter(Boolean).join(" \u00b7 ")}`), h("div", { class: "muted small" }, more)), h("span", { class: "answer-wrap" }, buttons));
  const under = (r) => h("div", {}, line(r, r.state === "getting" ? `Downloading: ${d.total ? `${Math.round(100 * d.done / d.total)} %` : "begins"}${d.hung ? `. ${d.hung}` : ""}`
    : `${d.doing?.key === r.key ? `Right now: ${d.doing.what}.` : `Waits: ${d.idle || "it goes on while you are away"}.`} ${d.left ? `${d.left} tests to go.` : ""}`, button("Stop", async () => await ask(`Stop with ${r.repo}?`) && send({ stop: r.repo }))), r.state === "testing" ? marks(d.marks) : "");
  const other = d.doing?.key && !d.rows.some((r) => r.state === "testing" && r.key === d.doing.key) ? h("div", { class: "perm-card" }, h("h2", {}, "Being tested now"), h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, d.doing.label), h("div", { class: "muted small" }, `Your own model: ${d.doing.what}. Its results stand below, under "What each model is good at".`)))) : "";
  const unreached = d.rows.filter((r) => r.state === "found" && r.misses), ended = (rows, title, help) => (rows.length ? fold(title, `${title} (${rows.length})`, h("div", { class: "muted small" }, help), ...rows.map((r) => h("div", {}, line(r, [r.report || r.said || r.why || "", r.ended ? ` ${day(r.ended)}.` : ""], button("Forget it", () => send({ forget: r.repo }))), r.lines?.length ? marks(r.lines, r.repo) : ""))) : "");
  return [h("div", { "data-race": "" },
    other, card("Now", of("getting", "testing"), under),
    card("Worth keeping", of("kept"), (r) => line(r, [r.good === false ? h("span", {}, "Better at nothing. ") : "", r.report, r.ended ? ` ${day(r.ended)}.` : ""]), d.rows.length ? "None yet." : ""),
    card("Next", of("found"), (r) => line(r, `${r.chance ? `${r.chance}. ` : ""}${r.why ? `${r.why}.` : ""}${r.misses ? " Hugging Face did not answer, it is tried again." : ""}${r.made ? ` Out since ${r.made}.` : ""}${r.go ? " Is tried next." : ""}`, r.go ? button("Not next", () => send({ go: r.repo, on: false })) : button("Try it", () => send({ go: r.repo })), button("No", () => send({ skip: r.repo }))), "Nothing on the list. Press \"Look for new ones\", or name one below."),
    h("div", { class: "perm-card" }, row("Look for new ones", d.said || "New models of the last five months that fit your card and memory.", button(d.looking ? "Looking\u2026" : "Look for new ones", () => send({ look: true }))),
      row("One you name", "The name from Hugging Face, maker/model. The app picks the size that fits this PC best.", h("form", { class: "answer-wrap", onsubmit: (e) => { e.preventDefault(); if (typed.trim()) { const name = typed; typed = ""; send({ add: name }); } } }, h("input", { value: typed, placeholder: "unsloth/Name-GGUF", spellcheck: "false", "aria-label": "Model by name", style: "width:230px", oninput: (e) => { typed = e.target.value; } }), h("button", { class: "btn small" }, "Add"))),
      said ? h("p", { class: "warn", role: "status" }, said) : "", h("div", { class: "muted small pad-y" }, d.card ? `This PC: ${d.card} GB on the card, ${d.ram} GB of main memory. Models with experts (MoE) may use a part of main memory; dense ones have to fit into the card.` : "No graphics card was found.")),
    unreached.length ? h("div", { class: "muted small pad-y" }, `Hugging Face did not answer for ${unreached.length} of them. They are tried again by themselves.`) : "",
    ended(of("gone"), "Tested, and lost", "They had the same tests as yours and were better at nothing. Their files are gone again."),
    ended(of("skipped"), "Not for this PC, or you said no", "Never downloaded."),
    ended(of("failed"), "Did not work", "They could not be loaded or fetched, for a reason of their own.")), ...settings].filter(Boolean);
}
