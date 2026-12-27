// The lower half of a tool's own page (tool_page.js): his own words for it, the job flow it follows, what stands on its cards, and for tools the agent made their command or script (core/tool_words.py, cards.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { flowPick } from "./flow_pick.js";
import { head } from "./opts.js";

const area = (value, rows, label) => { const t = h("textarea", { rows, "aria-label": label, spellcheck: "false", style: "width:100%" }); t.value = value || ""; return t; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const list = (t) => t.value.split("\n").map((x) => x.trim()).filter(Boolean);

/** Drawn once and kept while the page is open, so that nothing he types is lost when a switch above it moves. openCard: the old view with every version, for going back. */
export function toolCards(t, done, openCard) {
  const box = h("div", {}), note = h("p", { class: "warn hidden", role: "status" });
  const tell = (text) => { note.textContent = text; note.classList.toggle("hidden", !text); };
  Promise.all([api("/api/tool-words"), Promise.all(t.cards.map((c) => api("/api/tools/card?id=" + c.id)))]).then(([w, cards]) => fill(w.words, cards)).catch((e) => { box.append(note); tell(e.message); });
  const fill = (words, cards) => {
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
      try { await api("/api/tools/card", { id: c.id, card: now, ...(code ? { code: code.value } : {}) }); done(); } catch (e) { tell(e.message); }
    };
    const part = (title, el) => el ? h("label", { class: "small" }, h("b", {}, title), el) : "";
    return h("div", { class: "perm-card pad" }, h("div", {}, h("b", {}, `Card for ${of.where}`), h("span", { class: "muted small" }, `  version ${c.version}${c.status === "trial" ? `, on trial: ${c.good} good, ${c.bad} bad` : ""}`)),
      part("What it does", about), part("Command", command), part("Script (Python)", code), part("Rules, one in a line", rules), part("Calls that work, one in a line", works), fixes.length ? h("div", {}, h("b", { class: "small" }, "Corrections it learned"), fixes.map(fix)) : "",
      h("div", { class: "row" }, button("Save this card", keep, "primary"), button("Older versions", () => { openCard(c.id, done); }), button("Remove the card", async () => { if (await ask(`Remove the card of ${t.name}?`)) { await api("/api/tools/card", { id: c.id, op: "remove" }).catch((e) => tell(e.message)); done(); } })));
  };
  box.append(note, head("Your own words for it", "", "The model reads them behind the tool's description in every new chat."),
    h("div", { class: "perm-card pad" }, mine, h("div", { class: "row wrap" }, button("Keep", keepWords, "primary"), flow)),
    ...(cards.length ? [head("What it learned about it", ""), ...cards.map((c, n) => card(c, t.cards[n]))] : []));
  };
  return box;
}
