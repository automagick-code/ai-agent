// Models page entry point. Delegates left column to hub_list.js, right to hub_detail.js.
import { api, h, $ } from "./api.js";
import * as hubList from "./hub_list.js";
import * as hubDetail from "./hub_detail.js";

let st = null;

export function init(showView) {
  $("rescan").onclick = () => refresh(true);
  $("logRefresh").onclick = showLog;
  $("logBox").addEventListener("toggle", () => $("logBox").open && showLog());
  hubList.init();
}

export function onShow() {
  refresh(false);
}

export function onState(s) {
  const changed = !st || st.server.key !== s.server.key || st.server.state !== s.server.state;
  st = s;
  hubList.setServerState(s);
  hubDetail.setServerState(s);
  if (scan && changed) hubList.renderList();
  if ($("logBox").open && s.server.state === "starting") showLog();
}

let scan = null;

async function refresh(force) {
  try {
    scan = await api("/api/models?refresh=" + (force ? 1 : 0));
    hubList.setScan(scan);
    hubDetail.setScan(scan);
    hubList.renderList();
  } catch (e) {
    $("hubList").replaceChildren(h("div", { class: "hub-row empty-msg" }, e.message));
  }
}

export function showDetail(key) {
  if (!scan || !key) return;
  // Check if this key is an installed model or a downloaded repo string
  const m = scan.models.find((mod) => mod.id === key);
  hubDetail.showDetail(m || key);
}

async function showLog() {
  try { $("logText").textContent = (await api("/api/log")).log || "(log is empty)"; } catch { /* ignore */ }
}
