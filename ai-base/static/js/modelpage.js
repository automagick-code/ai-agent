// "Read the model's page": the run settings found on Hugging Face, each with its line. Nothing changes until Apply.
import { api, h } from "./api.js";

export async function readPage(quant, note, button, ask = false) {
  note("");
  const label = button.textContent;
  button.disabled = true;
  button.textContent = ask ? "Asking the model…" : "Reading the page…";
  let r;
  try { r = await api("/api/modelpage", { quant, ask }); } catch (e) { return note(e.message); }
  finally { button.disabled = false; button.textContent = label; }
  const boxes = [];
  const groups = r.configs.map((c) => {
    const mine = [];
    const rows = c.proposals.map((p, i) => {
      const said = p.why + "  · line " + (p.source.split("line ")[1] || "?");
      const again = i && c.proposals[i - 1].why === p.why;                     // several values from one line: show it once
      const box = h("input", { type: "checkbox" });
      box.checked = p.tick;
      boxes.push({ p, box });
      mine.push(box);
      box.onchange = () => { if (box.checked) boxes.forEach((b) => { if (b.box !== box && b.p.key === p.key) b.box.checked = false; }); };   // one value per setting
      return h("label", { class: "sug-row" }, box, h("div", {}, h("b", {}, `${p.label}: ${p.shown}`), again ? "" : h("div", { class: "muted small" }, said)));
    });
    const rest = c.settings.filter((s) => s.state !== "offered");
    return h("div", { class: "card-box" }, h("b", {}, c.title), " ", h("span", { class: "muted small" }, `${c.label} · ${c.page}` + (c.kind === "benchmark" ? " · used to measure a score, not a recommendation" : "")
      + (c.picked ? " · picked by the model" : "")), " ",
      rows.length > 1 ? h("button", { class: "link", type: "button", onclick: () => mine.forEach((b) => { b.checked = true; b.onchange(); }) }, "Tick this set") : "", rows,
      rest.length ? h("details", {}, h("summary", { class: "muted small" }, `Not offered (${rest.length})`), rest.map((s) => h("div", { class: "muted small" },
        `${s.flag} ${s.value ?? ""}: ${s.state}. Line ${s.number}: “${s.line.slice(0, 200)}”`))) : "");
  });
  const dialog = h("dialog", { class: "dialog sug-dialog" }, h("h2", {}, "Settings on the model's page"),
    h("div", { class: "muted small" }, `Read: ${r.pages.map((p) => `${p.repo} (${p.label})`).join(", ")}. Tick what you want; a page often has several sets, for thinking on or off. `
      + "Context and memory settings are for the author's PC: the speed test finds yours."),
    r.note ? h("p", { class: "warn" }, r.note) : "", r.why ? h("p", { class: "small" }, "The model says: " + r.why) : "",
    groups.length ? groups : h("p", {}, "No run settings are written on this page."),
    h("div", { class: "row end" }, h("button", { class: "btn", type: "button", onclick: () => dialog.close() }, boxes.length ? "Cancel" : "Close"),
      boxes.length && !ask ? h("button", { class: "btn", type: "button", onclick: () => { dialog.close(); readPage(quant, note, button, true); } }, "Let the loaded model choose") : "",
      boxes.length ? h("button", { class: "btn primary", type: "button", onclick: async () => {
        const items = boxes.filter((b) => b.box.checked).map((b) => b.p);
        dialog.close();
        if (!items.length) return;
        try { await api("/api/configure/apply", { quant, items }); note(`Applied ${items.length} settings. Load the model again to use them.`); } catch (e) { note(e.message); }
      } }, "Apply selected") : ""));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
