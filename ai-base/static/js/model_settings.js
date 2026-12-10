// Model Settings page: pick a model+quant, change settings, load or stop it.
import { api, h, $ } from "./api.js";
import { origin, settingRow } from "./setting_row.js";
import { playButton, stopModel } from "./playbtn.js";

// Catalog files to show (catalog/<name>.json). Add a name here to show another group.
const SHOWN = ["context"];

let groups = null;
let choices = [];            // [{key, label, model, quant}]
let current = "";            // quant key; "" = all models
let server = { state: "idle" };
let pending = Promise.resolve(); // saves still on their way; Load waits for them
let drawing = 0;
let playSig = "";            // what the play/stop button was last drawn for

export function init() {
  $("msPick").onchange = () => choose($("msPick").value);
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
      ({ key: quant.key, label: `${model.name} · ${quant.quant} (${quant.size_gb} GB)`, model, quant })))
      .sort((a, b) => a.label.localeCompare(b.label));
    $("msPick").replaceChildren(h("option", { value: "" }, "All models (my defaults)"),
      ...choices.map((c) => h("option", { value: c.key }, c.label)));
    await choose(choices.some((c) => c.key === current) ? current : "");
  } catch (e) {
    note(e.message);
  }
}

// Runs every second: only update the buttons. Redrawing rows here made the page jump.
export function onState(state) {
  server = state.server;
  paintButtons();
}

// Also for other pages: open this page, then call select(quantKey).
export function select(key) {
  current = key;
}

async function choose(key) {
  current = key;
  $("msPick").value = key;
  $("msLaunch").classList.toggle("hidden", !key);
  $("msCustom").value = "";
  note("");
  paintButtons();
  await draw();
  await preview();
}

function paintButtons() {
  $("msState").textContent = server.state === "idle" ? "" : `${server.message}`;
  const mine = server.key === current && (server.state === "starting" || server.state === "ready");
  const sig = `${current}|${mine ? server.state : "idle"}`;
  if (sig === playSig) return; // redraw only on a change, so a click is never lost
  playSig = sig;
  $("msPlay").replaceChildren(playButton({ state: mine ? server.state : "idle", disabled: !current,
    onPlay: load, onStop: () => stopModel().catch((e) => note(e.message)) }));
}

async function draw() {
  const ticket = ++drawing;
  const key = current;
  const data = await api("/api/config/values?quant=" + encodeURIComponent(key || "_all"));
  if (ticket !== drawing) return; // a newer choice is already being drawn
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
  await draw(); // same height as before, so the scroll position stays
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

async function load() {
  const chosen = choices.find((c) => c.key === current);
  if (!chosen) return;
  note("");
  await pending;
  try {
    await api("/api/load", { model_key: chosen.model.id, quant: chosen.key,
      custom_args: $("msCustom").value.trim(), use_mmproj: !!chosen.quant.mmproj });
  } catch (e) {
    note(e.message);
  }
}

function note(text) {
  $("msNote").textContent = text;
  $("msNote").classList.toggle("hidden", !text);
}
