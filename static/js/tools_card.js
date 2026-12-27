// One tool's card: what is on it, every version, roll back; and the small form to add a rule, fix or setting by hand.
import { api, h, local } from "./api.js";
import { ask } from "./dialog.js";

export async function openCard(id, done) {
  const card = await api("/api/tools/card?id=" + id);
  const note = h("p", { class: "warn hidden" });
  const box = h("dialog", { class: "mem-dialog" });
  const act = async (body) => {
    try { await api("/api/tools/card", { id, ...body }); box.close(); done(); } catch (e) { note.textContent = e.message; note.classList.remove("hidden"); }
  };
  const text = h("textarea", { rows: 14, spellcheck: "false", "aria-label": "The card" });
  text.value = JSON.stringify(card.card, null, 2);
  const save = () => { let made; try { made = JSON.parse(text.value); } catch (e) { note.textContent = "Not valid: " + e.message; note.classList.remove("hidden"); return; } act({ card: made }); };
  box.append(h("h2", {}, `${card.name}, version ${card.version}`),
    h("p", { class: "muted small" }, card.status === "trial" ? `On trial: ${card.good} good, ${card.bad} bad uses. Taken back by itself if the tool fails more often than before.` : "Kept."),
    note, text, h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: save }, "Save"),
      h("button", { type: "button", class: "btn small", onclick: () => act({ op: "back" }) }, "Roll back one version"),
      h("button", { type: "button", class: "btn small", onclick: async () => await ask(`Remove the card of ${card.name}?`) && act({ op: "remove" }) }, "Remove"),
      h("button", { type: "button", class: "btn small", onclick: () => box.close() }, "Close")),
    h("h2", {}, "History"), ...card.versions.map((v) => h("details", { class: "mem-hist" },
      h("summary", {}, `v${v.version} · ${v.status} · ${v.who} · ${local(v.created_at)} · ${v.what}`),
      v.why ? h("div", {}, "Why: " + v.why) : "", h("pre", {}, JSON.stringify(v.card, null, 2)),
      v.version !== card.version ? h("button", { type: "button", class: "btn small", onclick: () => act({ op: "back", version: v.version }) }, "Go back to this version") : "")));
  box.onclose = () => box.remove();
  document.body.append(box);
  box.showModal();
}

const KINDS = [["rule", "Rule"], ["example", "Example that works"], ["fix", "Automatic fix"], ["setting", "Run with"], ["recipe", "New recipe"]];
const FIELDS = {
  rule: [["text", "The rule, one sentence"]], example: [["text", "The call that works"]],
  fix: [["find", "Find, e.g.  | head -{n}"], ["put", "Put instead (empty = leave out)"], ["keep_first", "Show only the first … lines, e.g. {n}"], ["keep_last", "Show only the last … lines"]],
  setting: [["name", "cwd, seconds, PATH or a variable"], ["value", "Value"]],
  recipe: [["name", "Name, e.g. run_tests"], ["about", "What it does"], ["command", "Command, with {blanks} for what differs"]],
};

export function addForm(tools, send) {
  const box = h("div", {}), tool = h("select", { "aria-label": "Tool" }, tools.map((t) => h("option", { value: t.name, selected: t.name === "run_command" }, t.name)));
  const kind = h("select", { "aria-label": "What to add" }, KINDS.map(([id, label]) => h("option", { value: id }, label)));
  const fields = h("div", { class: "add-fields" });
  const draw = () => {
    tool.classList.toggle("hidden", kind.value === "recipe");
    fields.replaceChildren(...FIELDS[kind.value].map(([id, hint]) => h("input", { "data-id": id, placeholder: hint, "aria-label": hint })));
  };
  kind.onchange = draw;
  draw();
  const add = () => {
    const v = Object.fromEntries([...fields.children].map((x) => [x.dataset.id, x.value]));
    const what = kind.value;
    send(what === "recipe" ? { op: "make", ...v } : { op: "change", name: tool.value, what, text: v.text || "", value: v });
  };
  box.append(h("div", { class: "row add-row" }, kind, tool), fields, h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: add }, "Add")));
  return box;
}
