// Model Hub right side: model card, the quant list (load or download) and download progress.
import { api, h, $ } from "./api.js";
import { ask } from "./dialog.js";
import { render } from "./md.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";
import * as live from "./hub_view.js";
import { readPage } from "./modelpage.js";

let models = [];
let server = { state: "idle", key: "" };
let current = "";
let remote = null; // quants Hugging Face offers for the current model
let timer = null;
let shown = false; // the live page is on the screen, not the text
let waiting = false; // a download we have not reloaded for yet
let reload = async () => {};

export function init(reloadScan) {
  reload = reloadScan;
  $("hubCancel").onclick = () => api("/api/hf/cancel", {}).catch((e) => message(e.message));
  document.addEventListener("click", (e) => {
    if (!$("hubActions").contains(e.target)) document.querySelector(".hub-quants")?.classList.add("hidden");
  });
}
export function setScan(scan) { models = scan.models; if (current) actions(); }
export function setServer(s) {
  if (s.state === server.state && s.key === server.key) return;
  server = s;
  if (current) actions();
}
export function message(text) {
  $("hubMsg").textContent = text;
  $("hubMsg").classList.toggle("hidden", !text);
}

const local = () => models.find((m) => m.id === current);
const isRepo = () => /^[^\\/]+\/[^\\/]+$/.test(current);

export async function show(id) {
  current = id;
  remote = null;
  message("");
  const m = local();
  const name = m?.name || id.split("/").pop();
  $("hubRepo").textContent = isRepo() ? "huggingface.co/" + id : m?.folder || "";
  const i = m?.info || {};
  const facts = [i.architecture, i.context_length && `max context ${i.context_length}`, m?.vision && "vision"].filter(Boolean);
  live.close();
  shown = false;
  const card = $("hubDetail");
  card.classList.remove("live");
  card.replaceChildren();
  const how = isRepo() ? await live.possible() : { ok: false };
  if (current !== id) return;
  shown = how.ok;
  if (shown) live.show(card, id, facts.join(" · "), m?.quants.length ? findSettings : null);
  else readme(card, id, name, facts, how.why);
  actions();
  if (!isRepo()) return;
  try {
    const info = await api("/api/hf/repo?repo=" + encodeURIComponent(id));
    if (current !== id) return;
    remote = info.quants;
    actions();
  } catch { /* offline: only the installed quants are listed */ }
}

// Without a browser: the description as plain text, as Hugging Face stores it.
function readme(card, id, name, facts, why) {
  const text = h("div", { class: "readme muted" }, isRepo() ? "Loading the description…" : "A local model with no Hugging Face page.");
  card.replaceChildren(h("h1", {}, name), h("div", { class: "badges" }, facts.map((f) => h("span", { class: "badge" }, f))), why ? h("p", { class: "muted small" }, why) : "", text);
  if (!isRepo()) return;
  api("/api/hf/readme?repo=" + encodeURIComponent(id))
    .then((d) => { text.replaceChildren(...render(d.text || "No description.")); text.classList.remove("muted"); })
    .catch((e) => { text.textContent = e.message; });
}

function findSettings(url, button) {
  const m = local();
  const q = m?.quants.find((x) => x.key === server.key) || m?.quants[0];      // the loaded quant, else the first
  if (q) readPage(q.key, message, button, false, url);
}

function quantRows() {
  const m = local();
  const rows = (m?.quants || []).map((q) => {
    const mine = server.key === q.key && server.state !== "idle";
    return h("div", { class: "hub-quant" }, h("b", {}, q.quant), h("span", {}, `${q.size_gb} GB`), h("span", {}, "✓ installed"),
      playButton({ state: mine ? server.state : "idle",
        onPlay: () => loadQuant(m, q).catch((e) => message(e.message)), onStop: () => stopModel().catch((e) => message(e.message)) }));
  });
  const have = new Set((m?.quants || []).map((q) => q.quant));
  for (const q of remote || []) {
    if (have.has(q.quant)) continue;
    const file = q.helper && q.files[0].name.split("/").pop();
    if (file && (m?.quants || []).some((x) => (x.helpers || []).some((p) => p.replaceAll("\\", "/").endsWith("/" + file)))) {
      rows.push(h("div", { class: "hub-quant" }, h("b", {}, q.quant), h("span", {}, `${(q.size / 1024 ** 3).toFixed(1)} GB`), h("span", {}, "✓ installed")));
      continue;
    }
    rows.push(h("div", { class: "hub-quant" }, h("b", {}, q.quant), h("span", {}, `${(q.size / 1024 ** 3).toFixed(1)} GB`),
      h("span", { class: "muted" }, "not downloaded"),
      h("button", { class: "dl-btn", type: "button", title: "Download", onclick: () => download(q.quant) }, "⬇")));
  }
  return rows;
}

function actions() {
  const open = document.querySelector(".hub-quants:not(.hidden)") != null;
  const list = h("div", { class: "hub-quants" + (open ? "" : " hidden"), onclick: (e) => e.stopPropagation() }, quantRows());
  const count = local()?.quants.length || 0;
  const button = h("button", { class: "btn", type: "button", onclick: (e) => { e.stopPropagation(); list.classList.toggle("hidden"); } },
    count ? `Quants · ${count} installed ▾` : "Download ▾");
  const page = isRepo() && !shown && h("button", { class: "btn", type: "button",
    onclick: () => window.open("https://huggingface.co/" + current, "_blank", "noopener") }, "Open page ↗");
  const m = local();
  const del = m && h("button", { class: "btn", type: "button", title: "Delete this model from disk", onclick: () => remove(m) }, "🗑 Delete");
  $("hubActions").replaceChildren(button, page || "", del || "", list);
}

async function remove(m) {
  message("");
  try {
    const plan = await api("/api/models/delete", { model: m.id, dry: true });
    if (!await ask(`Delete ${m.name}?\n\nThis removes ${plan.what}, ${plan.gb} GB, from disk. It can't be undone.`)) return;
    await api("/api/models/delete", { model: m.id });
    current = "";
    live.close();
    $("hubDetail").classList.remove("live");
    $("hubDetail").replaceChildren(h("p", { class: "muted" }, `${m.name} was deleted.`));
    $("hubActions").replaceChildren();
    await reload();
  } catch (e) { message(e.message); }
}

async function download(quant) {
  message("");
  try { await api("/api/hf/download", { repo: current, quant }); waiting = true; watch(); } catch (e) { message(e.message); }
}

export async function watch() {
  clearTimeout(timer);
  try {
    const st = await api("/api/hf/progress");
    const running = st.state === "running";
    $("hubProgress").classList.toggle("hidden", !running);
    if (running) {
      waiting = true;
      $("hubBar").style.width = (st.total ? (100 * st.done) / st.total : 0) + "%";
      $("hubProgressText").textContent = `${st.quant}: ${(st.done / 1024 ** 3).toFixed(1)} of ${(st.total / 1024 ** 3).toFixed(1)} GB`;
      timer = setTimeout(watch, 1000);
    } else if (waiting) {
      waiting = false;
      if (st.state === "error") message(st.error);
      await reload();
    }
  } catch { /* try again next time the page opens */ }
}
