// Tools page: Allow / Ask / Off for each action, and which folders the file tools may use.
import { api, h } from "./api.js";

const ITEMS = [
  ["read", "Read files", "List, read and search."],
  ["change", "Change files", "Create and edit files."],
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
  const coding = h("div", { class: "perm-row" },
    h("div", {}, h("b", {}, "Coding help"), h("div", { class: "muted small" },
      "A code map, lookups and live trace, with coding instructions. Auto: only when the work is code.")),
    h("div", { class: "pill-group" }, [["auto", "Auto"], ["on", "Always"], ["off", "Off"]].map(([mode, label]) => h("button", {
      type: "button", class: "pill" + (data.coding_help === mode ? " selected" : ""),
      onclick: () => save({ coding_help: mode }),
    }, label))));
  const checking = h("div", { class: "perm-row" },
    h("div", {}, h("b", {}, "Check changes"), h("div", { class: "muted small" },
      "Runs the project's tests before and after the model changes code. If it broke something, it has to fix it.")),
    h("div", { class: "pill-group" }, [[true, "On"], [false, "Off"]].map(([on, label]) => h("button", {
      type: "button", class: "pill" + (data.check_edits === on ? " selected" : ""),
      onclick: () => save({ check_edits: on }),
    }, label))));
  const anyBox = h("input", { type: "checkbox" });
  anyBox.checked = data.any_folder;
  anyBox.onchange = () => save({ any_folder: anyBox.checked });

  const add = async () => {
    try {
      const { path } = await api("/api/pick-folder", {});
      if (path) save({ folders: [...data.folders, path] });
    } catch (e) {
      if (e.message.startsWith("Folder selection was cancelled")) return;
      const typed = prompt("Folder (full path)");     // only used when the picker is not available
      if (typed) save({ folders: [...data.folders, typed] });
    }
  };
  const folders = data.folders.map((f, i) => h("div", { class: "mem-row" }, h("span", {}, f, i === 0 ? " (starts here)" : ""),
    data.folders.length > 1 ? h("button", { class: "link", type: "button", title: "Remove", onclick: () => save({ folders: data.folders.filter((x) => x !== f) }) }, "✕") : ""));
  page.replaceChildren(h("h1", {}, "Permissions"), message, h("div", { class: "perm-card" }, rows),
    h("p", { class: "muted small" }, "Clearly dangerous commands always ask. This catches mistakes, not every trick."),
    h("h1", {}, "Toolkits"), h("div", { class: "perm-card" }, coding, checking),
    h("h1", {}, "Folders"),
    h("div", { class: "perm-card" }, folders,
      h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: add }, "＋ Add folder…"),
        h("label", { class: "tool-row" }, anyBox, " Any folder on this PC"))));
}
