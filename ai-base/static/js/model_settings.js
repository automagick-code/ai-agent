// Model Settings page: left list + settings panel.
import { api, h, $ } from "./api.js";
import { origin, settingRow } from "./setting_row.js";
import { loadQuant, stopModel } from "./playbtn.js";
import { drawList } from "./model_list.js";



let groups = null;
let choices = [];            // [{key, label, model, quant}]
let current = "";            // quant key; "" = all models (Default template)
let server = { state: "idle" };
let pending = Promise.resolve();
let starred = "";            // quant key of starred quant, or ""
let drawing = 0;
let closed = new Set();       // section titles the user has folded away

export function init() {
  $("msImport").onclick = () => suggest();
  $("msDefault").onclick = () => choose("");
  $("msCollapse").onclick = async () => {
    const w = document.querySelector(".ms-wrap");
    try { await api("/api/appearance", { list_collapsed: !w.classList.contains("collapsed") }); } catch(e) {}
    w.classList.toggle("collapsed");
    $("msCollapse").textContent = w.classList.contains("collapsed") ? "»" : "«";
  };
  $("msCustom").onchange = () => {
    const qkey = current || "_all", value = $("msCustom").value.trim();
    track(api("/api/config/value", { scope: "custom", id: "custom_args", value, quant: qkey }))
      .then(preview).catch((e) => note(e.message));
  };
}

export async function onShow() {
  try {
    const settings = await api("/api/settings");
    closed = new Set(settings.settings.closed_groups || []);
    const w = document.querySelector(".ms-wrap"), b = $("msCollapse");
    if (w && b) {
      const collapsed = settings.settings.list_collapsed;
      w.classList.toggle("collapsed", !!collapsed);
      b.textContent = collapsed ? "»" : "«";
    }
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
  const allGroups = groups;
  $("msRows").replaceChildren(...allGroups.map((g) => section(g,
    g.settings.map((entry) => settingRow(entry, origin(entry, byId[entry.id], !!key, info), byId[entry.id], info,
      (value) => save(entry, key, value))))));
}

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

async function suggest() {
  note("");
  let r;
  try { r = await api("/api/configure?quant=" + encodeURIComponent(current || "")); } catch (e) { return note(e.message); }
  const f = r.facts;
  const boxes = r.proposals.map((p) => {
    const box = h("input", { type: "checkbox" });
    box.checked = true;
    return { p, box, row: h("label", { class: "sug-row" }, box, h("div", {}, h("b", {}, `${p.label}: ${p.value || "on"}`),
      h("div", { class: "muted small" }, p.why + "  · from " + p.source))) };
  });
  const dialog = h("dialog", { class: "dialog sug-dialog" }, h("h2", {}, "Suggested settings"),
    h("div", { class: "muted small" }, `Your PC: ${f.vram_gb} GB video memory, ${f.ram_gb} GB RAM. Model: ${f.model_gb ?? "?"} GB${f.moe ? ", mixture-of-experts" : ""}. Your own choices (reasoning, context size, GPU target, API prefix) are never touched.`),
    r.note ? h("div", { class: "muted small" }, r.note) : "", boxes.map((b) => b.row),
    h("div", { class: "row end" }, h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, "Cancel"),
      h("button", { class: "btn primary", type: "button", onclick: async () => {
        const items = boxes.filter((b) => b.box.checked).map((b) => b.p);
        dialog.close();
        try { await api("/api/configure/apply", { quant: current, items }); await draw(); note(`Applied ${items.length} settings.`); } catch (e) { note(e.message); }
      } }, "Apply selected")));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
