// API page: request list with counters, filter pills, search, detail panel.
import { api, $ } from "./api.js";

const SERVER_ADDR = "http://127.0.0.1:8137/v1";
const FILTERS = [
  { label: "All", value: "all" },
  { label: "In flight", value: "running" },
  { label: "Completed", value: "completed" },
  { label: "Errors", value: "error" },
  { label: "Cancelled", value: "cancelled" },
];

let currentFilter = "all";
let searchQuery = "";
let selectedId = null;
let pollTimer = null;

export function init(showView) {
  // Filter pills
  const pillContainer = $("apiFilterPills");
  FILTERS.forEach((f) => {
    const btn = document.createElement("button");
    btn.className = "pill";
    btn.textContent = f.label;
    btn.dataset.filter = f.value;
    btn.onclick = () => {
      currentFilter = f.value;
      document.querySelectorAll("#apiFilterPills .pill").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      renderList();
    };
    pillContainer.appendChild(btn);
  });

  // Search box
  $("apiSearchBox").oninput = () => {
    searchQuery = $("apiSearchBox").value.toLowerCase();
    renderList();
  };

  // Copy button
  $("apiCopyBtn").onclick = async () => {
    try {
      await navigator.clipboard.writeText(SERVER_ADDR);
      $("apiCopyBtn").textContent = "Copied!";
      setTimeout(() => { $("apiCopyBtn").textContent = "Copy"; }, 1500);
    } catch {
      $("apiCopyBtn").textContent = "Failed";
      setTimeout(() => { $("apiCopyBtn").textContent = "Copy"; }, 1500);
    }
  };
}

export async function onShow() {
  try {
    const data = await api("/api/requests");
    $("apiServerAddr").value = data.url + "/v1";
    renderCounters(data.items);
    renderList();
    startPolling();
  } catch (e) {
    $("apiDetail").textContent = e.message;
  }
}

export function onState() {}

export function onHide() {
  stopPolling();
}

function startPolling() {
  stopPolling();
  pollTimer = setInterval(poll, 2000);
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
}

async function poll() {
  try {
    const data = await api("/api/requests");
    renderCounters(data.items);
    renderList();
  } catch { /* ignore */ }
}

function renderCounters(items) {
  const total = items.length;
  let inProgress = 0, errors = 0;
  let totalSpeed = 0, speedCount = 0;
  items.forEach((i) => {
    if (i.state === "running") inProgress++;
    if (i.state === "error") errors++;
    if (i.tokens_per_second != null) { totalSpeed += i.tokens_per_second; speedCount++; }
  });
  const avg = speedCount ? (totalSpeed / speedCount).toFixed(1) : "–";
  $("apiCounters").innerHTML =
    `<span class="badge">Total ${total}</span>` +
    `<span class="badge">In flight ${inProgress}</span>` +
    `<span class="badge">Errors ${errors}</span>` +
    `<span class="badge">Avg tok/s ${avg}</span>`;
}

function getFiltered() {
  let items = [];
  try {
    const data = api("/api/requests");
    if (data && data.items) items = data.items;
  } catch { /* use cached render */ }
  // Filter by state
  if (currentFilter !== "all") {
    items = items.filter((i) => i.state === currentFilter);
  }
  // Filter by search
  if (searchQuery) {
    items = items.filter((i) => (i.prompt || "").toLowerCase().includes(searchQuery));
  }
  return items;
}

function renderList() {
  let items = [];
  try { const d = api("/api/requests"); if (d && d.items) items = d.items; } catch {}
  if (currentFilter !== "all") items = items.filter((i) => i.state === currentFilter);
  if (searchQuery) items = items.filter((i) => (i.prompt || "").toLowerCase().includes(searchQuery));

  const listEl = $("apiList");
  listEl.innerHTML = "";
  if (items.length === 0) {
    listEl.textContent = "No requests";
    return;
  }
  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "api-row" + (item.id === selectedId ? " selected" : "");
    const timeAgo = Math.round(Date.now() / 1000 - item.started);

    // Left side: endpoint, time ago
    const left = document.createElement("div");
    left.className = "api-row-left";
    const ep = document.createElement("span");
    ep.textContent = item.endpoint.replace("/v1/", "");
    left.appendChild(ep);
    const ago = document.createElement("span");
    ago.className = "muted small";
    ago.textContent = `${timeAgo}s ago`;
    left.appendChild(ago);

    // Right side: duration, tok/s, prompt preview
    const right = document.createElement("div");
    right.className = "api-row-right";
    if (item.seconds != null) {
      const dur = document.createElement("span");
      dur.className = "muted small";
      dur.textContent = `${item.seconds}s`;
      right.appendChild(dur);
    }
    if (item.tokens_per_second != null) {
      const spd = document.createElement("span");
      spd.className = "muted small";
      spd.textContent = `${item.tokens_per_second} tok/s`;
      right.appendChild(spd);
    }
    const promptPreview = document.createElement("span");
    promptPreview.className = "small";
    promptPreview.textContent = (item.prompt || "").slice(0, 60);
    right.appendChild(promptPreview);

    row.appendChild(left);
    row.appendChild(right);
    row.onclick = () => selectItem(item);
    listEl.appendChild(row);
  });
}

function selectItem(item) {
  selectedId = item.id;
  renderList(); // update selection highlight
  const detail = $("apiDetail");
  let html = "";
  html += `<p><strong>State:</strong> ${item.state}</p>`;
  html += `<p><strong>Status:</strong> ${item.status ?? "–"}</p>`;
  html += `<p><strong>Time:</strong> ${item.seconds ?? "–"}s</p>`;
  html += `<p><strong>Prompt tokens:</strong> ${item.prompt_tokens ?? "–"}</p>`;
  html += `<p><strong>Output tokens:</strong> ${item.output_tokens ?? "–"}</p>`;
  if (item.tokens_per_second != null) {
    html += `<p><strong>Tok/s:</strong> ${item.tokens_per_second}</p>`;
  }
  if (item.stop) {
    html += `<p><strong>Stop reason:</strong> ${item.stop}</p>`;
  }
  html += `<p><strong>Prompt:</strong></p><pre style="max-height:200px;margin-top:4px">${escapeHtml(item.prompt || "")}</pre>`;
  detail.innerHTML = html;
}

function escapeHtml(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
