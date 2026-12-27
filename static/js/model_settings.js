// Model Settings page: left list + settings panel.
import { api, h, $ } from "./api.js";
import { origin, settingRow } from "./setting_row.js";
import { loadQuant, stopModel } from "./playbtn.js";
import { drawList } from "./model_list.js";
import { readPage } from "./modelpage.js";
import { showSpeed, hideSpeed } from "./speed.js";
import { showGood } from "./best.js";
import { bar } from "./bars.js";
import { engine } from "./pages.js";



let groups = null;
let choices = [];            // [{key, label, model, quant}]
let current = "";            // quant key; "" = all models (Default template)
let server = { state: "idle" };
let pending = Promise.resolve();
let starred = "";            // quant key of starred quant, or ""
let drawing = 0;
let closed = new Set();       // section titles the user has folded away

export function onHide() { hideSpeed(); engine.onHide(); }
export function init() {
  engine.init();
  $("msTest").ontoggle = () => { if ($("msTest").open) showSpeed($("speedBox")); else hideSpeed(); };
  $("msGood").ontoggle = () => { if ($("msGood").open) showGood($("goodBox")); };
  $("msPage").onclick = () => readPage(current, note, $("msPage"), "", "", async () => { await draw(); await preview(); });
  $("msSpeed").onclick = useSpeed;
  $("msDefault").onclick = () => choose("");
  bar({ el: $("msList"), grip: $("msCollapse"), key: "bar-models", side: "left", usual: 230, least: 130, most: () => 460, name: "the list of models" });
  $("msEngineBox").ontoggle = () => { if ($("msEngineBox").open) { engine.onShow(); drawFolders(); } else engine.onHide(); };
  $("msCustom").onchange = () => {
    const qkey = current || "_all", value = $("msCustom").value.trim();
    track(api("/api/config/value", { scope: "custom", id: "custom_args", value, quant: qkey }))
      .then(preview).then(offerReload).catch((e) => note(e.message));
  };
}

export async function onShow() {
  if ($("msTest").open) showSpeed($("speedBox"));
  if ($("msEngineBox").open) engine.onShow();
  try {
    const settings = await api("/api/settings");
    closed = new Set(settings.settings.closed_groups || []);
    groups ??= (await api("/api/config/catalog")).catalog;
    const scan = await api("/api/models");
    choices = scan.models.flatMap((model) => model.quants.map((quant) =>
      ({ key: quant.key, label: `${model.name} · ${quant.quant}`, model, quant })))
      .sort((a, b) => a.label.localeCompare(b.label));

    starred = scan.starred || "";

    // Selection rule: running model's quant → starred → newest last_loads → ""
    let sel = "";
    if (server.key && choices.some((c) => c.key === server.key)) {
      sel = server.key;
    } else if (starred && choices.some((c) => c.key === starred)) {
      sel = starred;
    } else {
      let best = "", bestTime = 0;
      for (const c of choices) {
        const t = c.quant.last_loads || 0;
        if (t > bestTime) { bestTime = t; best = c.key; }
      }
      sel = best;
    }
    if (wanted) { sel = wanted; wanted = ""; }
    await choose(sel);
    redrawList();
  } catch (e) {
    note(e.message);
  }
}

export function onState(st) {
  if (st.server.key === server.key && st.server.state === server.state) return;
  server = st.server;
  paintButtons();
  redrawList();
}

let wanted = "";
function redrawList() {
  drawList($("msItems"), { models: choices, selected: current, starred, serverKey: server.key,
    serverState: server.state, onSelect: choose, onPlay: playFromList, onStop: stopFromList, onStar });
}

export function select(key) { wanted = key; }

async function onStar(key) {
  const data = await api("/api/star", { quant: key });
  starred = data.starred || "";
  redrawList();
}

async function choose(key) {
  current = key;
  $("msDefault").classList.toggle("selected", !key);
  const sel = choices.find((c) => c.key === key);
  $("msTitle").textContent = !key ? "Default template" : `${sel.model.name} : ${sel.quant.quant}`;
  $("msCustom").value = "";
  note("");
  paintButtons();
  await draw();
  await preview();
  redrawList();
}

function paintButtons() {
  $("msState").textContent = server.state === "idle" ? "" : `${server.message}`;
}

async function draw() {
  const ticket = ++drawing;
  const key = current;
  const data = await api("/api/config/values?quant=" + encodeURIComponent(key || "_all"));
  if (ticket !== drawing) return;
  const byId = Object.fromEntries(data.values.map((v) => [v.id, v]));
  const info = choices.find((c) => c.key === key)?.model.info;
  $("msRows").replaceChildren(...groups.filter((g) => g !== files()).map((g) => section(g,
    g.settings.map((entry) => settingRow(entry, origin(entry, byId[entry.id], !!key, info), byId[entry.id], info,
      (value) => save(entry, key, value))))));
}

const files = () => groups.find((g) => g.settings.some((e) => e.id === "api_key_file"));
/** The settings of the model server that are files: folders stand with the engine, keys on the page General, Keys (his word 12-27: one spot for each). */
async function fileRows(keys) {
  groups ??= (await api("/api/config/catalog")).catalog;
  const byId = Object.fromEntries((await api("/api/config/values?quant=_all")).values.map((v) => [v.id, v]));
  return files().settings.filter((e) => /key|cert/.test(e.id) === keys).map((e) => settingRow(e, origin(e, byId[e.id], false), byId[e.id], undefined, (value) => api(value === "" ? "/api/config/clear" : "/api/config/value", { scope: "app", id: e.id, ...(value === "" ? {} : { value }) })));
}
const drawFolders = () => fileRows(false).then((rows) => $("msFolders").replaceChildren(...rows)).catch((e) => note(e.message));
export const serverKeys = () => fileRows(true);

function section(group, rows) {
  const box = h("div", { class: "ms-group" + (closed.has(group.title) ? " closed" : "") });
  const toggle = () => {
    if (box.classList.toggle("closed")) closed.add(group.title); else closed.delete(group.title);
    api("/api/appearance", { closed_groups: [...closed] }).catch((e) => note(e.message));
  };
  box.append(h("h2", {}, h("button", { type: "button", onclick: toggle }, group.title)), ...rows);
  return box;
}

async function save(entry, key, value) {
  const body = { scope: key ? "quants" : "app", id: entry.id };
  if (key) body.quant = key;
  await track(value === "" ? api("/api/config/clear", body) : api("/api/config/value", { ...body, value }));
  await draw();
  await preview();
  offerReload();
}

// Settings only reach a loaded model when it starts. When the loaded one is affected, offer one click to reload it.
function offerReload() {
  const affected = server.state === "ready" && server.key && (current === server.key || current === "");
  const chosen = choices.find((c) => c.key === server.key);
  let bar = $("msReload");
  if (!affected || !chosen) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = h("div", { id: "msReload", class: "warn row" },
      h("span", {}, "Saved. The loaded model still runs with the old settings. Reload it now to use them? "),
      h("button", { class: "btn small", type: "button", onclick: async () => {
        $("msReload")?.remove();
        note("Reloading the model with the new settings…");
        try { await loadQuant(chosen.model, chosen.quant); note(""); } catch (e) { note(e.message); }
      } }, "Reload model"),
      h("button", { class: "link", type: "button", title: "Not now", onclick: () => $("msReload")?.remove() }, "Not now"));
    $("msNote").after(bar);
  }
}

function track(promise) {
  pending = Promise.allSettled([pending, promise]);
  return promise;
}

async function preview() {
  const key = current;
  try {
    const data = await api("/api/config/preview?quant=" + encodeURIComponent(key || "_all"));
    if (key !== current) return;
    const p = data.parts;
    const entries = [];
    if (p.settings) entries.push({ text: p.settings, cls: "muted" });
    if (p.template) entries.push({ text: p.template, template: true });
    const filtered = entries.filter((x) => x.text != null && x.text !== "");
    const children = filtered.length > 0 ? filtered.flatMap((x, i) => i > 0 ? [document.createTextNode(" "), h("span", { class: x.cls || (x.template ? "v-template" : "") }, x.text)] : [h("span", { class: x.cls || (x.template ? "v-template" : "") }, x.text)]) : [];
    $("msCmd").replaceChildren(...children);
    $("msCmd").classList.toggle("hidden", filtered.length === 0);
    note(data.warnings.join("\n"));
    offerSpeed(current);
    showEngine(current);
    const saved = data.custom ?? "";
    if (saved && !$("msCustom").value) $("msCustom").value = saved;
  } catch (e) {
    note(e.message);
  }
}

async function playFromList(key) {
  await pending;
  const chosen = choices.find((c) => c.key === key);
  if (!chosen) return;
  note("");
  try {
    await loadQuant(chosen.model, chosen.quant);
  } catch (e) {
    note(e.message);
  }
}

async function stopFromList() {
  await stopModel().catch((e) => note(e.message));
}

function note(text) {
  $("msNote").textContent = text;
  $("msNote").classList.toggle("hidden", !text);
}

// Which llama.cpp runs this model. Automatic = the one in use, or another one that is here when a setting needs it. Shown only when there is a choice.
async function showEngine(quant, body = null) {
  const box = $("msEngine");
  let v = { builds: [] };
  try { v = quant ? await api("/api/engine" + (body ? "" : "?quant=" + encodeURIComponent(quant)), body || undefined) : v; } catch (e) { if (body) note(e.message); }
  if (quant !== current) return;
  if (v.builds.length < 2) return box.replaceChildren();
  const pick = h("select", { "aria-label": "llama.cpp version for this model" }, h("option", { value: "" }, "Automatic"), v.builds.map((b) => h("option", { value: b.exe }, b.name)));
  pick.value = v.own;
  pick.onchange = async () => { await showEngine(quant, { quant, exe: pick.value }); await preview(); offerReload(); };
  box.replaceChildren(h("b", {}, "llama.cpp version: "), pick, h("span", { class: "muted" }, ` now: ${v.now}`));
}

// The speed test (App page) knows the fastest settings for this model: one click puts them in here.
let fastest = 0;
async function offerSpeed(quant) {
  const button = $("msSpeed");
  fastest = 0;
  try {
    const st = quant ? await api("/api/speed?quant=" + encodeURIComponent(quant)) : { sessions: [] };
    const best = st.sessions.find((s) => s.state === "done" && s.quant === quant);
    if (quant === current && best && st.applied !== best.id) fastest = best.id;
  } catch { /* no speed test: no button */ }
  button.classList.toggle("hidden", !fastest);
}
async function useSpeed() {
  try {
    const r = await api("/api/speed/use", { id: fastest });
    await draw();
    await preview();
    note(["The settings of the speed test are in. Load the model again to use them.", ...(r.warnings || [])].join(" "));
  } catch (e) { note(e.message); }
}
