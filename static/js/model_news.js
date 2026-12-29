// Page Models, Model management: a newer file of a model he has (web/api_model_news.py): what its maker says about it, fetch and test, use the old one again, delete the old one.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { row, settingRow, st } from "./opts.js";

let d = null, said = "", timer = 0;
export const forgetNews = () => { d = null; said = ""; clearTimeout(timer); };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

export function newsTab(redraw, tell, changed) {
  const load = async () => { try { d = await api("/api/models/news"); } catch (e) { tell(e.message, true); } redraw(); };
  const setting = st.data.groups.flatMap((g) => g.items).find((x) => x.id === "race.newer");
  if (!d) { load(); return [h("div", { class: "perm-card" }, settingRow(setting))]; }
  clearTimeout(timer);
  if (d.looking || d.rows.some((r) => ["getting", "testing"].includes(r.state))) timer = setTimeout(() => document.contains(document.querySelector("[data-news]")) && load(), d.looking ? 2000 : 6000);
  const send = async (body) => { said = ""; try { d = await api("/api/models/news", body); if (body.delete_old || body.back) changed(); } catch (e) { said = e.message; } redraw(); };
  const now = (r) => ({
    getting: `Downloading beside your old one: ${d.total ? `${Math.round(100 * d.done / d.total)}%` : "begins"}`, testing: `Being tested while you are away, with your settings. ${d.left} tests to go.`,
    found: `New file${r.date ? ` of ${r.date}` : ""}, ${r.gb} GB.${r.title ? ` Its maker wrote: "${r.title}".` : ""}${r.go ? " Is fetched and tested when you are away." : ""}`,
    in: r.back ? r.text : `The new file is in use: ${r.text}.`, worse: r.text }[r.state]);
  const doing = (r) => ({ getting: [button("Stop", () => send({ stop: r.key }))], testing: [button("Stop", async () => await ask(`Stop with the new file of ${r.label}?`) && send({ stop: r.key }))],
    found: [r.go ? button("Not now", () => send({ get: r.key, on: false })) : button("Fetch and test", () => send({ get: r.key })), button("No", () => send({ no: r.key }))],
    in: r.old ? [r.back ? "" : button("Go back", () => send({ back: r.key })), button(`Delete the ${r.back ? "new" : "old"} file`, async () => await ask(`Delete the file of ${r.label} that is not used?\n\n${r.old_gb} GB get free. It can't be undone.`, "Delete") && send({ delete_old: r.key }))] : [button("OK", () => send({ no: r.key }))],
    worse: [button("Try again", () => send({ get: r.key })), button("OK", () => send({ no: r.key }))] }[r.state] || []);
  const line = (r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("a", { href: `https://huggingface.co/${r.repo}`, target: "_blank", rel: "noreferrer" }, h("b", {}, r.label)), h("div", { class: "muted small" }, now(r), r.state === "found" && r.text ? ` ${r.text}` : "", r.more ? " There is an even newer file; decide about the old one first." : ""),
    r.state === "found" ? h("div", { class: "muted small" }, r.said?.length ? ["Its page says: ", r.said.map((x) => `\u201c${x}\u201d`).join(" ")] : "Its page does not say what is better.") : ""), h("span", { class: "answer-wrap" }, doing(r)));
  const when = d.looked ? `Last looked ${new Date(d.looked * 1000).toLocaleDateString([], { month: "short", day: "numeric" })}. ${d.said}` : "Not looked yet.";
  return [h("div", { class: "perm-card", "data-news": "" }, settingRow(setting), d.rows.map(line), row("Look now", when, button(d.looking ? "Looking\u2026" : "Look now", () => send({ look: true }))), said ? h("p", { class: "warn", role: "status" }, said) : "")];
}
