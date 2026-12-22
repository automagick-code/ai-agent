// API panel on the right of the chat. Closed it shows live numbers; open it shows every request.
import { api, h, $ } from "./api.js";

const FILTERS = [["all", "All"], ["running", "In flight"], ["completed", "Completed"], ["error", "Errors"], ["cancelled", "Cancelled"]];
let full = { sent: "", reply: "" };
let items = [], filter = "all", query = "", selected = null, open = false, shown = "";

const num = (v, unit = "") => (v == null ? "–" : v.toLocaleString() + unit);
const ago = (t) => { const s = Math.max(0, Math.round(Date.now() / 1000 - t)); return s < 90 ? s + "s ago" : Math.round(s / 60) + "m ago"; };
const tile = (label, value, sub) => h("div", { class: "tile" }, h("div", { class: "muted small" }, label), h("b", {}, value),
  sub ? h("div", { class: "muted small" }, sub) : "");

export function init() {
  $("apiToggle").onclick = () => setOpen(!open);
  $("apiSearchBox").oninput = () => { query = $("apiSearchBox").value.toLowerCase(); list(); };
  $("apiFilterPills").replaceChildren(...FILTERS.map(([id, label]) => h("button", {
    type: "button", class: "pill" + (id === filter ? " selected" : ""), "data-filter": id,
    onclick: () => { filter = id; document.querySelectorAll("#apiFilterPills .pill").forEach((b) => b.classList.toggle("selected", b.dataset.filter === id)); list(); },
  }, label)));
  $("apiCopyBtn").onclick = () => navigator.clipboard.writeText($("apiServerAddr").value).catch(() => {});
  try { setOpen(localStorage.getItem("api-panel") === "1"); } catch { setOpen(false); }
  setInterval(poll, 2000);
  poll();
}

function setOpen(value) {
  open = value;
  $("apiPanel").classList.toggle("open", open);
  $("apiToggle").textContent = open ? "» Hide API" : "«";
  try { localStorage.setItem("api-panel", open ? "1" : "0"); } catch { /* not remembered */ }
}

async function poll() {
  if ($("view-chat").classList.contains("hidden")) return;
  let data;
  try {
    data = await api("/api/requests");
    $("apiServerAddr").value = data.url.replace(/\/$/, "") + "/v1";
    items = data.items;
  } catch (e) { $("apiMini").replaceChildren(h("div", { class: "muted small" }, e.message)); return; }
  const speeds = items.filter((i) => i.tokens_per_second != null);
  const last = speeds[0]?.tokens_per_second;
  const flying = items.filter((i) => i.state === "running").length;
  const errors = items.filter((i) => i.state === "error").length;
  const sum = (k) => items.reduce((t, i) => t + (i[k] || 0), 0);
  const times = items.filter((i) => i.seconds != null).map((i) => i.seconds);
  const tokens = sum("prompt_tokens") + sum("output_tokens");
  const compact = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : String(n));
  const avg = times.length ? (times.reduce((a, b) => a + b) / times.length).toFixed(1) + " s" : "–";
  const sp = data.spec || {};
  const specTile = () => !sp.on ? tile("Spec", "off") : tile("Spec pass", sp.rate == null ? "–" : Math.round(sp.rate * 100) + "%",
    sp.drafted ? `${compact(sp.accepted)} of ${compact(sp.drafted)} drafted · ${(sp.types || []).join(", ")}` : (sp.types || []).join(", ") + " · nothing drafted yet");
  $("apiMini").replaceChildren(tile("tok/s", num(last)), specTile(), tile("In flight", String(flying)), tile("Errors", String(errors)),
    tile("Requests", String(items.length)), tile("Tokens", compact(tokens), `${compact(sum("prompt_tokens"))} in · ${compact(sum("output_tokens"))} out`),
    tile("Avg time", avg));
  $("apiCounters").replaceChildren(tile("In flight", String(flying)), tile("Requests", String(items.length)), tile("Errors", String(errors)),
    tile("Avg time", times.length ? (times.reduce((a, b) => a + b) / times.length).toFixed(1) + " s" : "–"),
    tile("Speed", num(last, " tok/s")), specTile(), tile("Tokens", num(sum("prompt_tokens") + sum("output_tokens")), `${num(sum("prompt_tokens"))} in · ${num(sum("output_tokens"))} out`));
  await load();
  list();
}

async function load() {
  const i = items.find((x) => x.id === selected);
  if (!i) return;
  if (full.id === i.id && full.state === i.state && i.state !== "running") return;
  try { full = { id: i.id, state: i.state, ...(await api("/api/requests/one?id=" + i.id)) }; } catch { /* next poll */ }
}

function list() {
  const rows = items.filter((i) => (filter === "all" || i.state === filter) && (!query || (i.prompt || "").toLowerCase().includes(query)));
  $("apiList").replaceChildren(...rows.map((i) => h("div", { class: "api-row" + (i.id === selected ? " selected" : ""), onclick: async () => { selected = i.id; await load(); list(); } },
    h("div", { class: "api-line" }, h("span", {}, h("i", { class: "dot " + (i.state === "completed" ? "ready" : i.state === "running" ? "starting" : "error") }), " ", i.endpoint.replace("/v1", "")),
      h("span", { class: "muted small" }, ago(i.started))),
    h("div", { class: "api-line muted small" }, h("span", {}, i.model || ""), h("span", {}, [num(i.seconds, " s"), num(i.tokens_per_second, " tok/s")].join(" · "))),
    h("div", { class: "api-preview muted small" }, i.reply || i.prompt || ""))));
  if (!rows.length) $("apiList").replaceChildren(h("div", { class: "muted small" }, "No requests yet."));
  detail(items.find((i) => i.id === selected));
}

function detail(i) {
  const mine = i && full.id === i.id ? full : { sent: "", reply: "" };
  const key = i ? `${i.id}:${i.state}:${mine.sent.length}:${mine.reply.length}` : "";
  if (key === shown && $("apiDetail").childElementCount) return;      // keep scroll position
  shown = key;
  if (!i) return $("apiDetail").replaceChildren(h("div", { class: "muted small" }, "Select a request to see details."));
  const grid = (...tiles) => h("div", { class: "tiles" }, tiles);
  const block = (title, text) => (text ? [h("h3", {}, title), h("pre", {}, text)] : []);
  $("apiDetail").replaceChildren(h("div", { class: "badge" }, i.state), h("h2", {}, `POST ${i.endpoint}`), h("div", { class: "muted small" }, i.model || ""),
    ...block("Everything sent to the model", mine.sent), ...block("Reply", mine.reply),
    h("h3", {}, "Timing"), grid(tile("Started", new Date(i.started * 1000).toLocaleTimeString()), tile("Total time", num(i.seconds, " s")),
      tile("First token", num(i.first, " s")), tile("Prompt speed", num(i.prompt_speed, " tok/s")), tile("Generation speed", num(i.tokens_per_second, " tok/s"))),
    h("h3", {}, "Tokens"), grid(tile("Input", num(i.prompt_tokens)), tile("Output", num(i.output_tokens)), tile("Stop reason", i.stop || "–")));
}
