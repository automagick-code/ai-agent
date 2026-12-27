// Model Hub left column: installed models, or Hugging Face search results.
import { api, h, fmt, $ } from "./api.js";
import { ask } from "./dialog.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";

let models = [];
let results = [];
let server = { state: "idle", key: "" };
let tab = "installed";
let query = "";
let selected = "";
let note = "";
let ticket = 0;
let onPick = () => {};

export function init(pick) { onPick = pick; }
export function setScan(scan) {
  models = scan.models;
  draw();
  if (tab === "installed" && !selected && models.length) choose((models.find((m) => m.quants.some((q) => q.key === server.key)) || models[0]).id);
}
export function setServer(s) {
  if (s.state === server.state && s.key === server.key) return;
  server = s;
  draw();
}
export function setTab(t) { tab = t; query = ""; note = ""; draw(); }

export async function search(text) {
  query = text;
  if (tab === "installed" || !text) { note = ""; return draw(); }
  const mine = ++ticket;
  note = "Searching…";
  draw();
  try {
    const found = (await api("/api/hf/search?q=" + encodeURIComponent(text))).results;
    if (mine !== ticket) return;
    results = found;
    note = found.length ? "" : "Nothing found.";
  } catch (e) { note = e.message; results = []; }
  draw();
}

function choose(id) { selected = id; draw(); onPick(id); }

function item(id, title, sub, button) {
  return h("div", { class: "hub-row" + (selected === id ? " selected" : ""), onclick: () => choose(id) },
    h("div", { class: "hub-row-info" }, h("div", { class: "hub-row-title" }, title), h("div", { class: "hub-row-sub" }, sub)),
    button);
}

function installed(m) {
  const running = m.quants.find((q) => q.key === server.key && server.state !== "idle");
  const n = m.quants.length;
  return item(m.id, m.name, `${m.id.includes("/") ? m.id.split("/")[0] : "this PC"} \u00b7 ${m.quants.map((q) => q.quant).slice(0, 2).join(", ")}${n > 2 ? ` and ${n - 2} more` : ""}`, playButton({
    state: running ? server.state : "idle",
    onPlay: () => loadQuant(m, m.quants[0]).catch((e) => ask(e.message, "OK")),
    onStop: () => stopModel().catch((e) => ask(e.message, "OK")),
  }));
}

function draw() {
  let rows;
  if (tab === "installed") {
    const q = query.toLowerCase();
    rows = models.filter((m) => (m.name + " " + m.id).toLowerCase().includes(q)).map(installed);
    if (!rows.length) rows = [h("div", { class: "muted" }, "No models found.")];
  } else {
    rows = results.map((r) => item(r.repo, r.repo.split("/")[1], `${r.repo.split("/")[0]} · ${fmt(r.downloads)} downloads`));
    if (note || !rows.length) rows = [h("div", { class: "muted" }, note || "Type a model name above.")];
  }
  $("hubList").replaceChildren(...rows);
}
