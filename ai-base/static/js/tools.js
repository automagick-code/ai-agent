// Tools page: what the Agent chat may do, and the one folder it may touch.
import { api, h } from "./api.js";

const ITEMS = [
  ["read", "Read files", "List, read and search files in the work folder."],
  ["write", "Change files", "Create and edit files in the work folder. Old versions are kept in .backup."],
  ["web", "Web", "Search the web and read pages."],
];

export function init() {}

export async function onShow() {
  try { draw(await api("/api/agent/options")); } catch (e) { draw(null, e.message); }
}

function draw(data, error = "") {
  const page = document.querySelector("#view-tools .page");
  const message = h("p", { class: "warn" + (error ? "" : " hidden") }, error);
  if (!data) return page.replaceChildren(message);
  const save = async (body) => {
    try { draw(await api("/api/agent/options", body)); } catch (e) { draw(data, e.message); }
  };
  const rows = ITEMS.map(([id, title, help]) => {
    const box = h("input", { type: "checkbox" });
    box.checked = data.tools.includes(id);
    box.onchange = () => save({ tools: box.checked ? [...data.tools, id] : data.tools.filter((t) => t !== id) });
    return h("label", { class: "tool-row" }, box, h("b", {}, " " + title), h("span", { class: "muted" }, " " + help));
  });
  const folder = h("input", { class: "tool-folder", type: "text", value: data.work_folder });
  folder.onchange = () => save({ work_folder: folder.value });
  page.replaceChildren(h("h1", {}, "Agent tools"), message, ...rows,
    h("label", { class: "tool-row" }, h("b", {}, "Work folder"), folder),
    h("p", { class: "muted small" }, "These apply to the Agent chat. The llama.cpp chat has its own tool switches."));
}
