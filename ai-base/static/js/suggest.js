// "Suggest settings": shows what was found; nothing changes until Apply.
import { api, h } from "./api.js";

export async function suggest(quant, note, redraw, button) {
  note("");
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Reading the model's pages… this can take a few minutes";
  let r;
  try { r = await api("/api/configure", { quant }); } catch (e) { return note(e.message); }
  finally { button.disabled = false; button.textContent = label; }
  const boxes = r.proposals.map((p) => {
    const box = h("input", { type: "checkbox" });
    box.checked = p.tick;
    return { p, box, row: h("label", { class: "sug-row" }, box, h("div", {}, h("b", {}, `${p.label}: ${p.shown}`),
      h("div", { class: "muted small" }, p.why + "  · from " + p.source))) };
  });
  const f = r.facts;
  const dialog = h("dialog", { class: "dialog sug-dialog" }, h("h2", {}, "Suggested settings"),
    h("div", { class: "muted small" }, `Your PC: ${f.vram_gb} GB video memory, ${f.ram_gb} GB RAM. Model: ${f.model_gb ?? "?"} GB.`
      + (r.read.length ? ` Read: ${r.read.join(", ")}.` : "")),
    r.note ? h("p", { class: "warn" }, r.note) : "",
    boxes.length ? boxes.map((b) => b.row) : h("p", {}, "Nothing to change: the defaults are fine."),
    r.rejected.length ? h("details", {}, h("summary", { class: "muted small" }, `Left out (${r.rejected.length})`),
      r.rejected.map((x) => h("div", { class: "muted small" }, x))) : "",
    h("div", { class: "row end" }, h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, boxes.length ? "Cancel" : "Close"),
      boxes.length ? h("button", { class: "btn primary", type: "button", onclick: async () => {
        const items = boxes.filter((b) => b.box.checked).map((b) => b.p);
        dialog.close();
        try { await api("/api/configure/apply", { quant, items }); await redraw(); note(`Applied ${items.length} settings.`); }
        catch (e) { note(e.message); }
      } }, "Apply selected") : ""));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
