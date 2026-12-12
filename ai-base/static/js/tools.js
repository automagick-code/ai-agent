// Tools page: Allow / Ask / Off for each action, and which folders the file tools may use.
import { api, h } from "./api.js";

const ITEMS = [
  ["read", "Read files", "List, read and search."],
  ["change", "Change files", "Create and edit. Old versions are kept in ai-base\\logs\\backup."],
  ["delete", "Delete", "Goes to the Recycle Bin. Also covers terminal commands that delete."],
  ["run", "Terminal commands", "Run programs, Git, scripts. A command can reach outside your folders."],
  ["web", "Web", "Search and read pages."],
];
const MODES = [["allow", "Allow"], ["ask", "Ask"], ["off", "Off"]];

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
  const rows = ITEMS.map(([id, title, help]) => h("div", { class: "perm-row" },
    h("div", {}, h("b", {}, title), h("div", { class: "muted small" }, help)),
    h("div", { class: "pill-group" }, MODES.map(([mode, label]) => h("button", {
      type: "button", class: "pill" + (data.permissions[id] === mode ? " selected" : ""),
      onclick: () => save({ permissions: { [id]: mode } }),
    }, label)))));
  const anyBox = h("input", { type: "checkbox" });
  anyBox.checked = data.any_folder;
  anyBox.onchange = () => save({ any_folder: anyBox.checked });
  const folders = h("textarea", { class: "tool-folder", rows: "4" });
  folders.value = data.folders.join("\n");
  folders.onchange = () => save({ folders: folders.value.split("\n") });
  page.replaceChildren(h("h1", {}, "Permissions"), message, h("div", { class: "perm-card" }, rows),
    h("p", { class: "muted small" }, "Clearly dangerous commands always ask. This catches mistakes, not every trick."),
    h("h1", {}, "Folders"),
    h("div", { class: "perm-card" },
      h("label", { class: "tool-row" }, anyBox, " Any folder on this PC"),
      h("div", { class: "muted small" }, "Or list them, one full path per line. The first is where it starts."),
      folders));
}
