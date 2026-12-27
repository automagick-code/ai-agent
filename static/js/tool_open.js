// One tool, opened: his own words for it, the job flow it follows, what stands on its cards, and for tools the agent made their command or script (core/tool_words.py, cards.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { flowPick } from "./flow_pick.js";

const area = (value, rows, label) => { const t = h("textarea", { rows, "aria-label": label, spellcheck: "false", style: "width:100%" }); t.value = value || ""; return t; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const list = (t) => t.value.split("\n").map((x) => x.trim()).filter(Boolean);

/** openCard: the old view with every version, for going back. */
export async function openTool(t, done, openCard, remove = null) {
  const box = h("dialog", { class: "mem-dialog" }), note = h("p", { class: "warn hidden", role: "status" });
  const tell = (text) => { note.textContent = text; note.classList.toggle("hidden", !text); };
  let words, cards;
  try { [{ words }, cards] = await Promise.all([api("/api/tool-words"), Promise.all(t.cards.map((c) => api("/api/tools/card?id=" + c.id)))]); } catch (e) { return alertBox(e.message); }
  const mine = area(words[t.name], 3, "Your own words for this tool"), flow = h("div", {});
  mine.placeholder = "For example: search in German first. Never open more than three pages.";
  const drawFlow = () => flow.replaceChildren(flowPick(`tool:${t.name}`, drawFlow, tell));
  drawFlow();
  const keepWords = async () => { try { await api("/api/tool-words", { name: t.name, text: mine.value }); tell("Kept. New chats read it."); } catch (e) { tell(e.message); } };
  const card = (c, of) => {
    const d = c.card, about = d.about == null ? null : h("input", { value: d.about, "aria-label": "What it does", style: "width:100%" }), command = d.command == null ? null : area(d.command, 3, "Command"), code = c.code == null ? null : area(c.code, 16, "Script");
    const rules = area((d.rules || []).join("\n"), 3, "Rules"), works = area((d.examples || []).join("\n"), 2, "Calls that work"), fixes = [...(d.fixes || [])], gone = new Set();
    const fix = (x, n) => { const line = h("div", { class: "mem-row small" }, h("span", {}, "Wrong: ", h("code", {}, x.find), "  Right: ", h("code", {}, x.put || "(left out)")), button("Take out", () => { gone.add(n); line.remove(); })); return line; };
    const keep = async () => {
      const now = { ...d, ...(about ? { about: about.value } : {}), ...(command ? { command: command.value } : {}), ...(d.rules || list(rules).length ? { rules: list(rules) } : {}), ...(d.examples || list(works).length ? { examples: list(works) } : {}), ...(d.fixes ? { fixes: fixes.filter((_x, n) => !gone.has(n)) } : {}) };
      try { await api("/api/tools/card", { id: c.id, card: now, ...(code ? { code: code.value } : {}) }); box.close(); done(); } catch (e) { tell(e.message); }
    };
    const part = (title, el) => el ? h("label", { class: "small" }, h("b", {}, title), el) : "";
    return h("div", { class: "perm-card pad" }, h("div", {}, h("b", {}, `Card for ${of.where}`), h("span", { class: "muted small" }, `  version ${c.version}${c.status === "trial" ? `, on trial: ${c.good} good, ${c.bad} bad` : ""}`)),
      part("What it does", about), part("Command", command), part("Script (Python)", code), part("Rules, one in a line", rules), part("Calls that work, one in a line", works), fixes.length ? h("div", {}, h("b", { class: "small" }, "Corrections it learned"), fixes.map(fix)) : "",
      h("div", { class: "row" }, button("Save this card", keep, "primary"), button("Older versions", () => { box.close(); openCard(c.id, done); }), button("Remove the card", async () => { if (await ask(`Remove the card of ${t.name}?`)) { await api("/api/tools/card", { id: c.id, op: "remove" }).catch((e) => tell(e.message)); box.close(); done(); } })));
  };
  box.append(h("div", { class: "row" }, h("h2", { class: "grow" }, t.name), remove ? button("Remove this tool", async () => { if (await remove()) box.close(); }) : "", button("Close", () => box.close())), h("p", { class: "muted small" }, t.about), note,
    h("div", { class: "perm-card pad" }, h("b", {}, "Your own words for it"), h("div", { class: "muted small" }, "The model reads them behind the tool's description in every new chat."), mine, h("div", { class: "row wrap" }, button("Keep", keepWords, "primary"), flow)),
    ...(cards.length ? cards.map((c, n) => card(c, t.cards[n])) : [h("p", { class: "muted small" }, "No card yet. One is made when the app or the model learns something about this tool, or when you add a rule at the bottom of the page Tools.")]));
  box.onclose = () => box.remove();
  document.body.append(box);
  box.showModal();
}
function alertBox(text) { return ask(text, "OK"); }
