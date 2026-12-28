// Model Hub page: tabs, search, folder, collapse. The list is hub_list.js, the right side hub_detail.js.
import { api, $ } from "./api.js";
import { askText } from "./dialog.js";
import { bar } from "./bars.js";
import * as list from "./hub_list.js";
import * as detail from "./hub_detail.js";

let timer = null;

export function init() {
  list.init(detail.show);
  detail.init(() => load(true));
  document.querySelectorAll(".hub-pills .step").forEach((b) => (b.onclick = () => {
    document.querySelectorAll(".hub-pills .step").forEach((x) => x.classList.toggle("selected", x === b));
    $("searchBox").value = "";
    $("searchBox").placeholder = b.dataset.tab === "installed" ? "Search…" : "Search Hugging Face…";
    list.setTab(b.dataset.tab);
  }));
  $("searchBox").oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => list.search($("searchBox").value.trim()), 350);
  };
  bar({ el: $("hubLeft"), grip: $("hubCollapse"), key: "bar-hub", side: "left", usual: 270, least: 150, most: () => 560, name: "the list of models" });
  $("hubFolder").onclick = pickFolder;
}

async function pickFolder() {
  try {
    let path;
    try { path = (await api("/api/pick-folder", {})).path; }
    catch (e) {
      if (!e.message.startsWith("Type")) return; // cancelled
      path = await askText("Models folder (full path)", $("hubFolder").title);
    }
    if (!path) return;
    await api("/api/models-dir", { path });
    await load(true);
  } catch (e) { detail.message(e.message); }
}

async function load(refresh) {
  try {
    const [scan, dir] = await Promise.all([api("/api/models?refresh=" + (refresh ? 1 : 0)), api("/api/models-dir")]);
    $("hubFolder").textContent = "Folder: " + dir.path;
    $("hubFolder").title = dir.path;
    list.setScan(scan);
    detail.setScan(scan);
  } catch (e) { detail.message(e.message); }
}

export async function onShow() {
  await load(false);                                  // what is known at once; the disk is looked through behind it
  detail.watch();
  load(true);
}

export function onState(s) {
  list.setServer(s.server);
  detail.setServer(s.server);
}
