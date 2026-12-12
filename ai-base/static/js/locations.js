// "File locations": every folder and file path llama-server can use, in one box. Saved for all models.
import { api, h } from "./api.js";

export async function showLocations(group, changed) {
  const data = await api("/api/config/values?quant=_all");
  const saved = Object.fromEntries(data.values.map((v) => [v.id, v.app_raw]));
  const error = h("p", { class: "warn" });
  const rows = group.settings.map((entry) => {
    const box = h("input", { class: "ms-input", type: "text", "aria-label": entry.label, placeholder: "Default: " + entry.default_text });
    box.value = saved[entry.id] ?? "";
    const store = async () => {
      const value = box.value.trim().replace(/^"|"$/g, "");
      try {
        await api(value ? "/api/config/value" : "/api/config/clear", { scope: "app", id: entry.id, value });
        error.textContent = "";
        await changed();
      } catch (e) { error.textContent = e.message; }
    };
    box.onchange = store;
    const browse = h("button", { class: "btn small", type: "button", onclick: async () => {
      try {
        const { path } = await api(entry.pick === "folder" ? "/api/pick-folder" : "/api/pick-file", {});
        box.value = path;
        await store();
      } catch (e) { error.textContent = e.message; }
    } }, "Browse…");
    return h("div", { class: "loc-row" }, h("b", {}, entry.label), box, browse, h("div", { class: "muted small" }, entry.help));
  });
  const dialog = h("dialog", { class: "dialog sug-dialog" }, h("h2", {}, "File locations"),
    h("div", { class: "muted small" }, "Leave a box empty to use the default."), rows, error,
    h("div", { class: "row end" }, h("button", { class: "btn primary", type: "button", onclick: () => dialog.close() }, "Done")));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
