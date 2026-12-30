// Page Models, "Model management": one page from top to bottom. His models and what to keep (web/api_manage.py), the race (race.js), settings and speed (speed.js), what each is good at (best.js).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { groups, head } from "./opts.js";
import { raceTab, forgetRace } from "./race.js";
import { newsTab, forgetNews } from "./model_news.js";
import { showSpeed, hideSpeed, pick, picked } from "./speed.js";
import { showGood, paintGood } from "./best.js";
import { show } from "./nav.js";
import { select } from "./model_settings.js";

let d = null, said = "", on = false, all = false;
const tableBox = h("div", {}), newsBox = h("div", {}), raceBox = h("div", {}), speedBox = h("div", {}), goodBox = h("div", {});      // boxes of their own: when one is drawn anew, a list that is open in another stays open
const how = h("div", {});
const good = h("details", { class: "perm-card", ontoggle: () => good.open && showGood(goodBox) }, h("summary", {}, "What each model is good at, test by test"), goodBox);
export function forgetManage() { if (on) hideSpeed(); on = false; d = null; said = ""; good.open = false; forgetRace(); forgetNews(); }

const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const day = (at) => (at ? new Date(at * 1000).toLocaleDateString([], { month: "short", day: "numeric" }) : "never");
const SAYS = { keep: "Keep", go: "Could go", open: "Not compared yet" };

async function load() {
  try { d = await api("/api/manage"); said = ""; } catch (e) { said = e.message; }
  table();
}

async function remove(m) {
  said = "";
  try {
    const plan = await api("/api/manage", { delete: m.key, dry: true });
    if (!await ask(`Delete ${m.name} ${m.quant}?\n\n${plan.gb} GB get free: ${plan.what}. It can't be undone.`, "Delete")) return;
    d = await api("/api/manage", { delete: m.key });
    said = `${m.name} ${m.quant} was deleted, ${d.gone.gb} GB are free again.`;
    showSpeed(speedBox, true);
  } catch (e) { said = e.message; }
  table();
}

function lines(m) {
  const cell = (label, text) => h("td", { "data-label": label }, text);
  return [h("tr", { class: "mm-row" }, h("td", {}, h("b", {}, m.name), h("div", { class: "muted small" }, `${m.quant} \u00b7 ${m.gb} GB \u00b7 ${m.race ? "fetched by the race" : "yours"}${m.star ? " \u00b7 starred" : ""}${m.loaded ? " \u00b7 loaded" : ""}`)),
    cell("Best at", m.best.join(", ") || "\u2013"), cell("Own tests", m.right == null ? "none yet" : `${m.right}%${m.tests < m.all ? ` (${m.tests} of ${m.all})` : ""}`), cell("Speed", m.speed ? `${m.speed}/s` : "\u2013"), cell("Last tested", day(m.last))),
  h("tr", { class: "mm-more" }, h("td", { colspan: 5 }, h("div", { class: "row" }, h("div", { class: "grow small" }, h("b", { class: m.advice === "go" ? "warn-text" : "" }, `${SAYS[m.advice]}. `), h("span", { class: "muted" }, m.why)),
    button("Settings and speed", () => { pick(m.key); document.querySelector("#mmSpeed").scrollIntoView({ behavior: "smooth" }); }), button("Delete", () => remove(m)))))];
}

function table() {
  if (!d) return tableBox.replaceChildren(h("p", { class: said ? "warn" : "muted small" }, said || "Loading\u2026"));
  const go_ = d.rows.filter((m) => m.advice === "go"), rows = all ? d.rows : d.rows.slice(0, 8), gb = Math.round(go_.reduce((n, m) => n + m.gb, 0));
  tableBox.replaceChildren(h("div", { class: "perm-card" },
    h("div", { class: "small pad-y" }, !d.rows.length ? "No model is on this PC yet. Get one in the Model library." : go_.length ? `${go_.length} of ${d.rows.length} models could go. That frees ${gb} GB.` : `${d.rows.length} model${d.rows.length > 1 ? "s" : ""} on this PC. None is beaten at everything.`),
    d.rows.length ? h("table", { class: "mm-table small" }, h("thead", {}, h("tr", {}, ["Model", "Best at", "Own tests", "Speed", "Last tested"].map((t) => h("th", {}, t)))), h("tbody", {}, rows.flatMap(lines))) : "",
    d.rows.length > 8 ? h("button", { type: "button", class: "link pad-y", onclick: () => { all = !all; table(); } }, all ? "Show fewer" : `Show all ${d.rows.length}`) : "",
    said ? h("p", { class: "note", role: "status" }, said) : ""));
}

export function manageTab(tell) {
  const race = () => raceBox.replaceChildren(...raceTab(race, tell, []));
  const news = () => newsBox.replaceChildren(...newsTab(news, tell, load));
  if (!on) { on = true; load(); showSpeed(speedBox); }
  how.replaceChildren(...groups(["speed", "idle"]));
  table(); news(); race(); if (good.open) paintGood();
  return [head("Your models", "", "What to keep is reckoned from your own tests and the speed test, never from what a maker claims. A model could go only when one other model of yours did the same tests and is as good or better at everything. The app never deletes a model you downloaded; that takes your click here. Only what the race fetched goes by itself, when it is better at nothing."), tableBox,
    head("Something newer?", "", "Makers put a model up again when they have packed it better. The app compares the fingerprint of your file with the one on its page. A newer version of a family you have is put first in the list of the race below."), newsBox,
    head("Model race", "", "While you are away the app fetches one new model, gives it the same tests as yours, for speed and for each kind of work, and removes it again when it is better at nothing. Come back and it stops; your own model is loaded again."), ...groups(["race"], ["race.newer"], false), raceBox,
    h("div", { id: "mmSpeed" }, head("Settings and speed of one model", button("How it is loaded", () => { select(picked()); show("Models", "Model settings"); }), "First read the settings its maker writes on its page, then let the speed test find the fastest ones for this PC. Everything else about how a model is loaded stands on the page Model settings.")), speedBox,
    good, how];
}
