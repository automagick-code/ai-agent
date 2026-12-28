// Model Hub right side: model card, the quant list (load or download) and download progress.
import { api, h, $ } from "./api.js";
import { ask } from "./dialog.js";
import { render } from "./readme.js";
import { playButton, loadQuant, stopModel } from "./playbtn.js";
import * as live from "./hub_view.js";
import { readPage } from "./modelpage.js";

let models = [];
let server = { state: "idle", key: "" };
let current = "";
let remote = null; // quants Hugging Face offers for the current model
let timer = null;
let waiting = false; // a download we have not reloaded for yet
let reload = async () => {};

export function init(reloadScan) {
  reload = reloadScan;
  $("hubCancel").onclick = () => api("/api/hf/cancel", {}).catch((e) => message(e.message));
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

const size = (bytes) => `${(bytes / 1024 ** 3).toFixed(1)} GB`;
const short = (n) => (n >= 1e9 ? `${+(n / 1e9).toFixed(1)}B` : n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}K` : String(n));
let parts = null, tab = "about", allFiles = false;     // parts: the places of the page that are filled when an answer comes

/** The page of one model: its name, a line of facts, its files, its description. The description is drawn by the app itself (his word 12-27: as clean as Unsloth's); the real page is the second tab. */
export async function show(id) {
  current = id; remote = null; tab = "about"; allFiles = false;
  message("");
  live.close();
  const m = local(), name = m?.name || id.split("/").pop(), box = $("hubDetail");
  parts = { facts: h("div", { class: "hub-facts" }), files: h("div", {}), text: h("div", { class: "md-card" }), tabs: h("div", {}), name };
  box.classList.remove("live");
  box.scrollTop = 0;
  box.replaceChildren(h("div", { class: "hub-page" }, h("div", { class: "hub-title" }, h("div", {}, h("h1", {}, name), h("div", { class: "muted" }, isRepo() ? id.split("/")[0] : m?.folder || "")), parts.tabs), parts.facts, parts.files, parts.text));
  facts(); actions();
  if (!isRepo()) return void parts.text.replaceChildren(h("p", { class: "muted" }, "A model from this PC. It has no page on Hugging Face."));
  parts.text.replaceChildren(h("p", { class: "muted" }, "Loading the description\u2026"));
  try {
    let card = await api("/api/hf/card?repo=" + encodeURIComponent(id));
    if (current !== id) return;
    fill(card);
    if (card.old) { card = await api("/api/hf/card?fresh=1&repo=" + encodeURIComponent(id)); if (current === id) fill(card); }
  } catch (e) { if (current === id && !remote) parts.text.replaceChildren(h("p", { class: "muted" }, /404/.test(e.message) ? "Hugging Face has no page with this name. The model on this PC works all the same." : e.message)); }
}
function fill(card) {
  remote = card.quants;
  facts(card.facts); actions();
  parts.text.replaceChildren(...(card.text ? render(card.text, card.repo) : [h("p", { class: "muted" }, card.missed ? `The description did not come. ${card.missed}` : "No description.")]));
  parts.tabs.replaceChildren(h("div", { class: "steps" }, [["about", "Overview"], ["page", "Hugging Face page"]].map(([id, text]) => h("button", { type: "button", class: "step" + (tab === id ? " selected" : ""), onclick: () => turn(id) }, text))));
}
/** The real page, live, in the same place. Its bar has the way back. */
async function turn(id) {
  if (id !== "page") return show(current);
  const how = await live.possible(), box = $("hubDetail"), m = local();
  if (!how.ok) return message(how.why);
  tab = id;
  live.show(box, current, "", m?.quants.length ? findSettings : null, () => show(current));
}
function facts(f = {}) {
  const i = local()?.info || {}, all = [f.kind, i.architecture || f.arch, f.params && `${short(f.params)} parameters`, (i.context_length || f.context) && `${short(i.context_length || f.context)} context`, local()?.vision && "sees pictures", f.license && `license ${f.license}`,
    f.downloads && `${short(f.downloads)} downloads`, f.likes && `${short(f.likes)} likes`, f.changed && `changed ${f.changed}`];
  parts.facts.replaceChildren(...all.filter(Boolean).map((x) => h("span", { class: "badge" }, x)));
}

function findSettings(url, button) {
  const m = local();
  const q = m?.quants.find((x) => x.key === server.key) || m?.quants[0];      // the loaded quant, else the first
  if (q) readPage(q.key, message, button, false, url);
}

/** One line for each file of the model: what is here first, then what can be downloaded. */
function fileRows() {
  const m = local(), leaf = (f) => f.name.split("/").pop(), have = new Set((m?.quants || []).map((q) => q.file)), online = (q) => (remote || []).find((r) => !r.helper && r.files.some((f) => leaf(f) === q.file));      // by the file, not by what it is called
  const here = (m?.quants || []).map((q) => {
    const mine = server.key === q.key && server.state !== "idle";
    return h("div", { class: "hub-file here" }, h("b", {}, online(q)?.quant || q.quant), h("span", { class: "muted" }, `${q.size_gb} GB`), h("span", { class: "on-pc" }, mine && server.state === "ready" ? "Loaded" : "On this PC"),
      playButton({ state: mine ? server.state : "idle", onPlay: () => loadQuant(m, q).catch((e) => message(e.message)), onStop: () => stopModel().catch((e) => message(e.message)) }));
  });
  const more = (remote || []).filter((q) => q.helper || !q.files.some((f) => have.has(leaf(f)))).map((q) => {
    const file = q.helper && q.files[0].name.split("/").pop(), got = file && (m?.quants || []).some((x) => (x.helpers || []).some((p) => p.replaceAll("\\", "/").endsWith("/" + file)));
    return h("div", { class: "hub-file" }, h("b", {}, q.quant), h("span", { class: "muted" }, size(q.size)), got ? h("span", { class: "on-pc" }, "On this PC") : h("span", {}), got ? h("span", {}) : h("button", { class: "btn small", type: "button", onclick: () => download(q.quant) }, "Download"));
  });
  return [here, more];
}

function actions() {
  if (!parts || tab !== "about") return;
  const [here, more] = fileRows(), m = local(), show = here.length ? allFiles : true;
  parts.files.replaceChildren(here.length || more.length ? h("div", { class: "perm-card hub-files" }, here, show ? more : "",
    here.length ? h("div", { class: "row hub-more" }, more.length ? h("button", { class: "btn small", type: "button", onclick: () => { allFiles = !allFiles; actions(); } }, allFiles ? "Hide the others" : `Show ${more.length} other size${more.length > 1 ? "s" : ""}`) : "", h("span", { class: "grow" }),
      m && h("button", { class: "btn small", type: "button", onclick: () => remove(m) }, "Delete from this PC")) : "") : "");
}

async function remove(m) {
  message("");
  try {
    const plan = await api("/api/models/delete", { model: m.id, dry: true });
    if (!await ask(`Delete ${m.name}?\n\nThis removes ${plan.what}, ${plan.gb} GB, from disk. It can't be undone.`)) return;
    await api("/api/models/delete", { model: m.id });
    current = "";
    parts = null;
    $("hubDetail").replaceChildren(h("p", { class: "muted" }, `${m.name} was deleted.`));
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
