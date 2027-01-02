// Page Activity, "What is red": one line for each reason, and when it is red (core/activity_rules.py, chosen).
import { api, h } from "./api.js";
import { head, info } from "./opts.js";

const CHOICES = [["always", "Always"], ["unasked", "Only when I did not ask for it"], ["never", "Never"]];
let rows = null, box = null;

export function redList(tell) {
  box = h("div", {});
  const load = async () => { try { rows = (await api("/api/activity?red=1")).red; draw(tell, load); } catch (e) { tell(e.message, true); } };
  if (rows) draw(tell, load); else load();
  return [head("What is red", "", "Red never means that something is wrong, only that you may want to look. What you allowed with a click on Allow is never red. \"Only when I did not ask for it\": you were away, and neither your message nor the job flow or timed job names it."), h("details", { class: "perm-card" }, h("summary", {}, "Choose for each kind of thing"), box)];
}

function draw(tell, load) {
  const pick = async (code, how) => { try { await api("/api/activity", { red: { code, how } }); await load(); } catch (e) { tell(e.message, true); } };
  box.replaceChildren(...rows.map((r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), info(`${r.say}. Here you choose when this stands in red.`)), h("span", { class: "answer-wrap" }, r.how !== r.usual ? h("button", { type: "button", class: "link undo-dot", title: "Back to the default", "aria-label": "Back to the default", onclick: () => pick(r.code, "") }, "\u21ba") : "",
    h("select", { "aria-label": `Red: ${r.say}`, onchange: (e) => pick(r.code, e.target.value) }, CHOICES.map(([v, t]) => h("option", { value: v, selected: v === r.how }, t)))))));
}
