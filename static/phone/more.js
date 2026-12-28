// The sheets that come up from below: the chats, the jobs, what was done today, and forgetting this PC.
import { forget, get, h, post } from "./api.js";
import { render } from "./md.js";

function sheet(title, ...inside) {
  const close = () => back.remove(), said = h("p", { class: "bad", role: "alert" }), body = h("div", { class: "body" }, inside), back = h("div", { class: "back", onclick: (e) => e.target === back && close() }, h("section", { role: "dialog", "aria-label": title }, h("div", { class: "head" }, h("h2", {}, title), h("button", { class: "round", "aria-label": "Close", onclick: close }, "\u00d7")), said, body));
  document.body.append(back);
  return { close, fill: (...x) => body.replaceChildren(...x.flat()), bad: (e) => { said.textContent = e.message; } };
}
const line = (text, small, onclick, more = "") => h("button", { class: `line ${more}`, onclick }, h("span", {}, text), small ? h("small", {}, small) : "");
const ago = (at) => { const m = (Date.now() / 1000 - at) / 60; return !at ? "" : m < 60 ? `${Math.max(1, Math.round(m))} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : new Date(at * 1000).toLocaleDateString([], { month: "short", day: "numeric" }); };

export async function chats(take) {
  const s = sheet("Chats", "Loading\u2026"), go = (path, body) => async () => { try { take(await post(path, body)); s.close(); } catch (e) { s.bad(e); } };
  try { const got = await get("/chats"); s.fill(line("New chat", "", go("/new"), "new"), got.chats.map((c) => line(c.title, ago(c.at), go("/open", { chat: c.id }), c.id === got.now ? "lit" : ""))); } catch (e) { s.bad(e); }
}

export function menu(take, unpaired) {
  const s = sheet("More", line("Jobs", "Start a timed job or a job flow", () => { s.close(); jobs(); }), line("Today", "What was done today", () => { s.close(); today(); }),
    line("Unpair this phone", "Symphony and this phone forget each other", async () => { if (!confirm("Unpair this phone? You need a new code from the PC to come back.")) return; try { await post("/leave"); } catch { /* the PC is off: this side forgets all the same */ } await forget(); s.close(); unpaired(); }));
}

async function jobs() {
  const s = sheet("Jobs", "Loading\u2026"), go = (body) => async () => { try { const { said } = await post("/job", body); if (said) s.fill(h("p", {}, said)); else s.close(); } catch (e) { s.bad(e); } };
  try {
    const got = await get("/jobs");
    s.fill(got.flows.length ? h("h3", {}, "Job flows") : "", got.flows.map((f) => line(f.name, f.about, go({ flow: f.name }))), got.timed.length ? h("h3", {}, "Timed jobs: start now") : "", got.timed.map((t) => line(t.what, t.says + (t.on ? "" : ", off"), go({ timed: t.id }))), got.flows.length + got.timed.length ? "" : h("p", {}, "None yet. Make them on the PC under Jobs."));
  } catch (e) { s.bad(e); }
}
async function today() { const s = sheet("Today", "Loading\u2026"); try { s.fill(...render((await get("/today")).text, { chat: true })); } catch (e) { s.bad(e); } }
