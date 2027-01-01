// WHAT IS RUNNING: the chats at work shine in the list, and what has no chat there (a timed job, a message from the phone) stands above it with a Stop (his word 12-31 20:28: "it keeps telling me a chat is still working, but I can't see it").
import { api, h, $ } from "./api.js";

let rows = [], hands = null, drawn = "", stopping = new Set();
export const now = { flying: 0, who: [] };
const SAY = { works: "working", turn: "waits for its turn", you: "waits for your answer", pc: "waits until you leave the mouse alone" }, KIND = { timer: "Timed job", phone: "From your phone", test: "Test", chat: "Chat" };
export const since = (s) => { const m = Math.floor((Date.now() / 1000 - s) / 60); return m < 1 ? "just now" : m < 90 ? `${m} min` : `${Math.round(m / 60)} h`; };
/** What a chat does now, "" = nothing. home: the chat of a timed job, in which its results stand. */
export const state = (chat) => rows.find((r) => r.chat === chat || r.home === chat)?.state || "";
const all = () => rows;
export { all as rows };
/** What it does, in words; one that waits says for what. */
export const does = (r) => (r.state === "wait" ? r.doing : SAY[r.state]);
export const told = (r) => `${KIND[r.kind]}, ${does(r)}, ${since(r.since)}`;

/** hands: has(chat): does it stand in the list? paint(): draw the list anew. came(row): a job begins. looked(): after each look. */
export function start(given) { hands = given; look(); setInterval(look, 2000); }

async function look() {
  if (document.hidden) return;
  let got;
  try { got = await api("/api/working"); } catch { return; }                 // the app is away: the page says so already
  Object.assign(now, { flying: got.flying, who: got.who });
  const before = JSON.stringify(rows.map((r) => [r.chat, r.state]));
  rows = got.rows;
  for (const r of rows) if (r.home?.startsWith("job-")) hands.came?.(r);
  for (const c of stopping) if (!rows.some((r) => r.chat === c)) stopping.delete(c);
  if (JSON.stringify(rows.map((r) => [r.chat, r.state])) !== before) hands.paint();
  hands.looked?.();
  paint();
}

function paint() {
  const alone = rows.filter((r) => !hands.has(r.chat) && !hands.has(r.home)), key = JSON.stringify([alone.map((r) => [r.chat, r.state, r.doing, since(r.since)]), [...stopping]]);
  if (key === drawn) return;
  drawn = key;
  $("workBox").replaceChildren(...alone.map((r) => h("div", { class: "work-row", title: [r.name, told(r), r.doing].filter(Boolean).join("\n") },
    h("div", { class: "work-text" }, h("div", { class: `work-name${r.state === "works" ? " shine" : ""}` }, r.name), h("div", { class: "work-say" }, stopping.has(r.chat) ? "stopping\u2026" : `${does(r)}, ${since(r.since)}`)),
    h("button", { type: "button", class: "del", title: "Stop it", "aria-label": `Stop ${r.name}`, onclick: async () => { stopping.add(r.chat); paint(); try { await api("/api/working", { stop: r.chat }); } catch { stopping.delete(r.chat); } look(); } }, "\u2715"))));
}
