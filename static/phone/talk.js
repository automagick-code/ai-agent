// The chat on the phone: what was said, what it does now, its questions with yes and no, and the box to write in.
import { get, h, post } from "./api.js";
import { render } from "./md.js";
import { chats, menu } from "./more.js";

let mark = "", app = null, again = null, d = null, rows = new Map(), last = 0, run = 0, files = [], els = {};
export const stop = () => { run++; };
const time = (at) => new Date(at * 1000).toLocaleString([], new Date(at * 1000).toDateString() === new Date().toDateString() ? { hour: "2-digit", minute: "2-digit" } : { weekday: "short", hour: "2-digit", minute: "2-digit" });
export const tell = (text, bad = false) => { els.said.textContent = text; els.said.className = bad ? "said bad" : "said"; };

export async function begin(where, unpaired) {
  app = where; again = unpaired; build();
  tell("Connecting\u2026");
  live(++run);
}

function build() {
  els = { title: h("button", { class: "title", onclick: () => chats(take) }, "Symphony"), list: h("main", { "aria-live": "polite" }), said: h("p", { class: "said", role: "status" }), files: h("div", { class: "files" }),
    box: h("textarea", { rows: "1", placeholder: "Message", "aria-label": "Message", enterkeyhint: "enter", oninput: grow }), send: h("button", { class: "round go", "aria-label": "Send", onclick: say }, "\u2191"), halt: h("button", { class: "round halt hidden", "aria-label": "Stop", onclick: halt }, "\u25a0"),
    pick: h("input", { type: "file", accept: "image/*", multiple: true, class: "hidden", onchange: (e) => { bring([...e.target.files]); e.target.value = ""; } }) };
  app.replaceChildren(h("header", {}, h("button", { class: "round", "aria-label": "Chats", onclick: () => chats(take) }, "\u2630"), els.title, h("button", { class: "round", "aria-label": "More", onclick: () => menu(take, again) }, "\u22ef")),
    els.list, h("footer", {}, els.said, els.files, h("div", { class: "write" }, h("button", { class: "round", "aria-label": "Photo", onclick: () => els.pick.click() }, "+"), els.pick, els.box, els.halt, els.send)));
}
function grow() { els.box.style.height = "auto"; els.box.style.height = `${Math.min(els.box.scrollHeight, innerHeight * .4)}px`; }

/** The whole of a chat, or what is new in it. */
export function take(got, whole = true) {
  const low = els.list.scrollHeight - els.list.scrollTop - els.list.clientHeight < 80;
  if (whole || got.chat !== d?.chat) { rows = new Map(); els.list.replaceChildren(); }
  d = got; last = got.last ?? last;
  els.title.textContent = got.title;
  for (const r of got.rows) put(r);
  now(got.live);
  if (whole || low) els.list.scrollTop = els.list.scrollHeight;
}

function put(r) {
  const key = r.n || `s${r.at}${r.who}`, el = h("article", { class: r.who === "me" ? "me" : "it" });
  if (r.who === "me") el.append(...(r.text ? [h("div", {}, r.text)] : []), ...(r.files || []).map((f) => h("small", {}, `Photo: ${f}`))); else el.append(...render(r.text || "", { chat: true }));
  if (r.file) el.append(h("button", { class: "file", onclick: () => save(r.file) }, `\u2193 ${r.file.name}`, h("small", {}, ` ${(r.file.size / 1e6).toFixed(1)} MB`)));
  if (r.ask) el.append(r.said === undefined ? h("div", { class: "ask" }, h("button", { class: "yes", onclick: (e) => answer(e, r.ask, true) }, "Yes"), h("button", { class: "no", onclick: (e) => answer(e, r.ask, false) }, "No")) : h("small", {}, r.said ? "You said yes" : "You said no"));
  el.append(h("time", {}, time(r.at)));
  rows.has(key) ? rows.get(key).replaceWith(el) : els.list.append(el);
  rows.set(key, el);
}

function now(l) {
  let el = document.getElementById("live");
  els.halt.classList.toggle("hidden", !l.working && !l.queue);
  if (!l.working && !l.queue) return el?.remove();
  el ||= h("article", { id: "live", class: "it live" });
  el.replaceChildren(...(l.text ? render(l.text, { chat: true }) : []), h("small", {}, h("i", { class: "dot" }), l.asks.length ? "Waits for your answer" : l.doing || "Working", l.queue ? `, ${l.queue} more waiting` : ""));
  els.list.append(el);
}

/** Asks for news again and again; each question is held on the PC until there is something. */
async function live(mine) {
  let wait = 500, whole = true;
  while (mine === run) {
    try {
      if (document.hidden) { await new Promise((r) => document.addEventListener("visibilitychange", r, { once: true })); whole = true; continue; }
      const got = await get(whole || !d ? "/chat" : `/news?after=${last}&stamp=${encodeURIComponent(d.stamp)}&chat=${encodeURIComponent(d.chat)}`);
      if (mine !== run) return;
      if (els.said.dataset.net) { tell(""); delete els.said.dataset.net; } else if (whole && els.said.textContent === "Connecting\u2026") tell("");
      const changed = !whole && got.chat !== d.chat;
      if (changed) { whole = true; continue; }
      take(got, whole); whole = false; wait = 500;
    } catch (e) {
      if (e.status === 401) return again();
      tell(e.message, true); els.said.dataset.net = "1"; whole = true;
      await new Promise((r) => setTimeout(r, wait)); wait = Math.min(wait * 2, 10000);
    }
  }
}

async function say() {
  const text = els.box.value.trim(), with_ = files;
  if (!text && !with_.length) return;
  els.send.disabled = true;
  mark ||= `${Date.now()}-${Math.random()}`;      // the same when he presses again after a lost answer: the PC then does not do it twice
  try { await post("/say", { text, files: with_.map((f) => f.id), mark }); mark = ""; els.box.value = ""; files = []; shown(); grow(); tell(""); els.list.scrollTop = els.list.scrollHeight; } catch (e) { tell(e.message, true); }      // nothing he wrote is lost
  els.send.disabled = false;
}
const halt = async () => { try { tell((await post("/stop")).said || ""); } catch (e) { tell(e.message, true); } };
async function answer(e, number, yes) { for (const b of e.target.parentNode.children) b.disabled = true; try { await post("/answer", { number, yes }); } catch (x) { tell(x.message, true); } }

/** Photos are made smaller first: 12 megapixels are of no use to the model and take long on the way. */
async function bring(list) {
  for (const f of list.slice(0, 6 - files.length)) {
    tell("Sending the photo\u2026");
    try {
      const pic = await createImageBitmap(f), by = Math.min(1, 1600 / Math.max(pic.width, pic.height)), c = h("canvas", { width: Math.round(pic.width * by), height: Math.round(pic.height * by) });
      c.getContext("2d").drawImage(pic, 0, 0, c.width, c.height);
      const blob = await new Promise((r) => c.toBlob(r, "image/jpeg", .88)), name = `${f.name.replace(/\.\w+$/, "").replace(/[^\w-]+/g, "_").slice(0, 60) || "photo"}.jpg`;
      files.push({ ...(await post(`/picture?name=${encodeURIComponent(name)}`, await blob.arrayBuffer())), name, url: URL.createObjectURL(blob) });
      tell("");
    } catch (e) { tell(e.message || "This picture can not be read.", true); }
  }
  shown();
}
function shown() { els.files.replaceChildren(...files.map((f, n) => h("button", { class: "thumb", "aria-label": `Leave out ${f.name}`, onclick: () => { files.splice(n, 1); shown(); } }, h("img", { src: f.url, alt: f.name }), "\u00d7"))); }
async function save(f) { try { const url = URL.createObjectURL(await get(`/file?id=${encodeURIComponent(f.id)}`)), a = h("a", { href: url, download: f.name }); a.click(); setTimeout(() => URL.revokeObjectURL(url), 60000); } catch (e) { tell(e.message, true); } }
