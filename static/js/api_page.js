// The model server: a few numbers under the chats; a click opens every request, nearly full screen.
import { api, h, $ } from "./api.js";
import * as meter from "./ctxmeter.js";
import { now as running } from "./working.js";

const FILTERS = [["all", "All"], ["running", "In flight"], ["completed", "Completed"], ["error", "Errors"], ["cancelled", "Cancelled"]];
let full = { sent: "", reply: "" };
let items = [], tests = true, filter = "all", query = "", selected = null, shown = "";

const num = (v, unit = "") => (v == null ? "–" : v.toLocaleString() + unit);
const ago = (t) => { const s = Math.max(0, Math.round(Date.now() / 1000 - t)); return s < 90 ? s + "s ago" : Math.round(s / 60) + "m ago"; };
const tile = (label, value, sub) => h("div", { class: "tile" }, h("div", { class: "muted small" }, label), h("b", {}, value),
  sub ? h("div", { class: "muted small" }, sub) : "");

/** Who asked, and which part of the app (core/asker.py). */
const asks = (i) => [i.who || "Symphony", i.part].filter(Boolean).join(" \u00b7 ");
const plain = (i) => i.endpoint === "/v1/chat/completions";      // nearly all are: only another one is worth naming

export function init() {
  $("apiMini").onclick = () => { $("apiPanel").showModal(); poll(); };
  $("apiClose").onclick = () => $("apiPanel").close();
  $("apiSearchBox").oninput = () => { query = $("apiSearchBox").value.toLowerCase(); list(); };
  $("apiFilterPills").replaceChildren(...FILTERS.map(([id, label]) => h("button", {
    type: "button", class: "pill" + (id === filter ? " selected" : ""), "data-filter": id,
    onclick: () => { filter = id; document.querySelectorAll("#apiFilterPills .pill").forEach((b) => b.classList.toggle("selected", b.dataset.filter === id)); list(); },
  }, label)), h("label", { class: "api-tests" }, h("input", { type: "checkbox", checked: tests, onchange: (e) => { tests = e.target.checked; list(); } }), " Show tests"));
  $("apiCopyBtn").onclick = () => navigator.clipboard.writeText($("apiServerAddr").value).catch(() => {});
  setInterval(poll, 2000);
  poll();
}

async function poll() {
  if (document.hidden) return;
  let data;
  try {
    data = await api("/api/requests");
    $("apiServerAddr").value = data.url.replace(/\/$/, "") + "/v1";
    items = data.items;
  } catch { return; }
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
  const mini = (label, value, about, more = "") => h("span", { class: more, title: about }, h("b", {}, value), label && " " + label);
  const fly = Math.max(flying, running.flying), whose = [...new Set(items.filter((i) => i.state === "running").map((i) => i.who || "Symphony"))].join(", ");
  $("apiMini").replaceChildren(meter.line(mini), h("span", { class: "room fly" + (fly ? " on" : ""), title: fly ? "The model works at this right now" : "The model has nothing to do right now" }, h("i", { class: "dot" }), fly ? ` ${fly} in flight${whose ? `: ${whose}` : ""}` : " idle"),
    mini("t/s", last == null ? "–" : String(Math.round(last)), fly ? "Speed of the last finished reply, tokens a second" : "Nothing runs now. This was the speed of the last reply, tokens a second", fly ? "" : "old"),
    mini("Spec", sp.on && sp.rate != null ? Math.round(sp.rate * 100) + "%" : "–", "How many of the tokens guessed ahead were right"),
    mini("Req", String(items.length), "Requests" + (flying ? `, ${flying} running` : "")), mini("Err", String(errors), "Errors", errors ? "bad" : ""),
    mini("tok", compact(tokens), `Tokens: ${compact(sum("prompt_tokens"))} in, ${compact(sum("output_tokens"))} out`), mini("avg", avg.replace(" ", ""), "Time of a request, on average"));
  if (!$("apiPanel").open) return;
  $("apiCounters").replaceChildren(tile("In flight", String(flying)), tile("Requests", String(items.length)), tile("Errors", String(errors)),
    tile("Avg time", times.length ? (times.reduce((a, b) => a + b) / times.length).toFixed(1) + " s" : "–"),
    tile("Last speed", num(last, " tok/s"), flying ? "" : "nothing runs now"), specTile(), tile("Tokens", num(sum("prompt_tokens") + sum("output_tokens")), `${num(sum("prompt_tokens"))} in · ${num(sum("output_tokens"))} out`));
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
  const rows = items.filter((i) => (tests || i.who !== "Test") && (filter === "all" || i.state === filter) && (!query || (i.prompt || "").toLowerCase().includes(query) || asks(i).toLowerCase().includes(query)));
  $("apiList").replaceChildren(...rows.map((i) => h("div", { class: "api-row" + (i.id === selected ? " selected" : ""), onclick: async () => { selected = i.id; await load(); list(); } },
    h("div", { class: "api-line" }, h("span", {}, h("i", { class: "dot " + (i.state === "completed" ? "ready" : i.state === "running" ? "starting" : "error") }), " ", h("b", {}, asks(i)), plain(i) ? "" : h("span", { class: "muted small" }, " " + i.endpoint.replace("/v1", ""))),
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
  $("apiDetail").replaceChildren(h("div", { class: "badge" }, i.state), h("h2", {}, asks(i)), h("div", { class: "muted small" }, [`POST ${i.endpoint}`, i.model].filter(Boolean).join(" \u00b7 ")),
    ...block("Everything sent to the model", mine.sent), ...block("Reply", mine.reply),
    h("h3", {}, "Timing"), grid(tile("Started", new Date(i.started * 1000).toLocaleTimeString()), tile("Total time", num(i.seconds, " s")),
      tile("First token", num(i.first, " s")), tile("Prompt speed", num(i.prompt_speed, " tok/s")), tile("Generation speed", num(i.tokens_per_second, " tok/s"))),
    h("h3", {}, "Tokens"), grid(tile("Input", num(i.prompt_tokens)), tile("Output", num(i.output_tokens)), tile("Stop reason", i.stop || "–")));
}
