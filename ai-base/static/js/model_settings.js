// Model Settings page: left list + settings panel.
import { api, h, $ } from "./api.js";
import { origin, settingRow } from "./setting_row.js";
import { playButton, stopModel } from "./playbtn.js";
import { drawList } from "./model_list.js";

const SHOWN = ["context"];

let groups = null;
let choices = [];            // [{key, label, model, quant}]
let current = "";            // quant key; "" = all models (Default template)
let server = { state: "idle" };
let pending = Promise.resolve();
let drawing = 0;

export function init() {
  $("msDefault").onclick = () => choose("");
  $("msCustom").onchange = () => {
    const key = current, value = $("msCustom").value.trim();
    track(api("/api/config/value", { scope: "custom", id: "custom_args", value, quant: key }))
      .then(preview).catch((e) => note(e.message));
  };
}

export async function onShow() {
  try {
    groups ??= (await api("/api/config/catalog")).catalog;
    const scan = await api("/api/models");
    choices = scan.models.flatMap((model) => model.quants.map((quant) =>
      ({ key: quant.key, label: `${model.name} · ${quant.quant}`, model, quant })))
      .sort((a, b) => a.label.localeCompare(b.label));

    // Selection rule: running model's quant → starred → newest last_loads → ""
    let sel = "";
    if (server.key && choices.some((c) => c.key === server.key)) {
      sel = server.key;
    } else {
      const starredChoices = choices.filter((c) => isStarred(c.key));
      if (starredChoices.length) sel = starredChoices[0].key;
      else {
        let best = "", bestTime = 0;
        for (const c of choices) {
          const t = c.quant.last_loads || 0;
          if (t > bestTime) { bestTime = t; best = c.key; }
        }
        sel = best;
      }
    }
    await choose(sel);
    drawList($("msItems"), { models: choices, selected: current, starred: starredSet, serverKey: server.key,
      serverState: server.state, onSelect: choose, onPlay: playFromList, onStop: stopFromList, onStar });
  } catch (e) {
    note(e.message);
  }
}

export function onState(st) {
  server = st.server;
  paintButtons();
  drawList($("msItems"), { models: choices, selected: current, starred: starredSet, serverKey: server.key,
    serverState: server.state, onSelect: choose, onPlay: playFromList, onStop: stopFromList, onStar });
}

export function select(key) { current = key; }

const starredSet = new Set();
function isStarred(k) { return starredSet.has(k); }
async function loadStars() { try { const d = await api("/api/stars"); for (const k of d.keys || []) starredSet.add(k); } catch {} }
loadStars();

function onStar(key) {
  if (starredSet.has(key)) starredSet.delete(key); else starredSet.add(key);
  api("/api/star", { key }).catch(() => {});
  drawList($("msItems"), { models: choices, selected: current, starred: starredSet, serverKey: server.key,
    serverState: server.state, onSelect: choose, onPlay: playFromList, onStop: stopFromList, onStar });
}

async function choose(key) {
  current = key;
  const sel = choices.find((c) => c.key === key);
  $("msTitle").textContent = !key ? "Default template" : `${sel.model} : ${sel.quant}`;
  $("msLaunch").classList.toggle("hidden", !key);
  $("msCustom").value = "";
  note("");
  paintButtons();
  await draw();
  await preview();
  drawList($("msItems"), { models: choices, selected: current, starred: starredSet, serverKey: server.key,
    serverState: server.state, onSelect: choose, onPlay: playFromList, onStop: stopFromList, onStar });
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
  const shown = groups.filter((g) => SHOWN.includes(g.name));
  $("msRows").replaceChildren(...shown.map((g) => h("div", { class: "ms-group" },
    h("h2", {}, g.title),
    g.settings.map((entry) => settingRow(entry, origin(entry, byId[entry.id], !!key, info),
      (value) => save(entry, key, value))))));
}

async function save(entry, key, value) {
  const body = { scope: key ? "quants" : "app", id: entry.id };
  if (key) body.quant = key;
  await track(value === "" ? api("/api/config/clear", body) : api("/api/config/value", { ...body, value }));
  await draw();
  await preview();
}

function track(promise) {
  pending = Promise.allSettled([pending, promise]);
  return promise;
}

async function preview() {
  const key = current;
  if (!key) return;
  try {
    const data = await api("/api/config/preview?quant=" + encodeURIComponent(key));
    if (key !== current) return;
    $("msCmd").textContent = data.command || "(nothing changed: llama.cpp defaults)";
    note(data.warnings.join("\n"));
    const saved = data.custom ?? "";
    if (saved && !$("msCustom").value) $("msCustom").value = saved;
  } catch (e) {
    note(e.message);
  }
}

async function playFromList(key) {
  current = key;
  await pending;
  const chosen = choices.find((c) => c.key === key);
  if (!chosen) return;
  note("");
  try {
    await api("/api/load", { model_key: chosen.model.id, quant: chosen.key,
      custom_args: $("msCustom").value.trim(), use_mmproj: !!chosen.quant.mmproj });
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
