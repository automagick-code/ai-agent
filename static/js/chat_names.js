// Names for chats (core/chat_name.py): the model names a chat once it is clear what it is for, and looks again when it went on. A double click on the name, or F2, lets him name it himself; that one stays.
import { api } from "./api.js";
import { askText } from "./dialog.js";

const AGAIN = [4, 12, 30], OLD = 2;                      // looked at again after so many messages of his; so many older chats get a name after an answer
const words = (c) => c.messages.filter((m) => m.role === "user" && m.content).map((m) => String(m.content));
/** Is it still the first words he said? */
const first = (c) => { const t = words(c)[0] || ""; return c.title === "Picture" || c.title === t.slice(0, 40) || c.title === t.slice(0, 40).trim(); };
const due = (c) => { const n = words(c).length; return c.id !== "timers" && !c.job && c.name !== "his" && n > 0 && (first(c) && (c.name || 0) < n || AGAIN.some((x) => n >= x && (c.name || 0) < x)); };
let busy = false;

async function one(c, runs = false) {
  const said = words(c), answer = [...c.messages].reverse().find((m) => m.role === "assistant" && m.content)?.content || "";
  const got = await api("/api/chats/name", { chat: c.id, runs, said: said.map((s) => s.slice(0, 600)), answer: String(answer).slice(0, 600), now: first(c) ? "" : c.title });
  if (got.off) return false;
  if (c.name === "his") return false;                    // he named it meanwhile
  c.name = said.length;
  if (got.name) c.title = got.name;
  return Boolean(got.name);
}

/** After an answer: this chat, and a few of the older ones that still have their first words as a name. */
export async function look(c, all, done, runs = false) {
  if (busy) return;
  busy = true;
  try {
    let any = due(c) && await one(c, runs);
    if (any) done();
    any = false;
    for (const x of all.filter((x) => x !== c && !x.name && first(x) && due(x)).slice(0, OLD)) any = await one(x) || any;
    if (any) done();
  } catch { /* the first words stay, and it is tried again after the next answer */ } finally { busy = false; }
}

/** He names it himself. */
export async function rename(c, done, runs = false) {
  const name = await askText("A name for this chat. Empty: the model names it again.", c.title);
  if (name === null || name === undefined || name === false) return;
  const text = String(name).trim().slice(0, 80);
  if (text) { c.title = text; c.name = "his"; api("/api/chats/name", { chat: c.id, his: text, runs }).catch(() => {}); } else { c.title = (words(c)[0] || "New chat").slice(0, 40); delete c.name; }
  done();
}
