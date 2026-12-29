// Model Hub: the real page of a model, live. The page runs in the app's own hidden browser (core/hubview.py); here are its pictures, and mouse and
// keyboard go back to it while it has the focus. It rests as soon as it is out of sight.
import { openOut } from "./outward.js";
import { api, h } from "./api.js";

const HF = "https://huggingface.co/";
const viewer = Math.random().toString(36).slice(2);
const ICON = { back: "m15 18-6-6 6-6", forward: "m9 18 6-6-6-6", reload: "M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5", stop: "M18 6 6 18M6 6l12 12" };
let can = null;          // {ok, why}: is there a browser to show pages with?
let v = null;            // the panel on the screen

export async function possible() {
  if (!can?.ok) can = await api("/api/hub/page").catch((e) => ({ ok: false, why: e.message }));
  return can;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, x] of Object.entries({ viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round" })) svg.setAttribute(k, x);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICON[name]);
  svg.append(path);
  return svg;
}
const nav = (name, title) => h("button", { class: "pv-nav", type: "button", title, "aria-label": title, disabled: name !== "reload", onclick: () => go({ act: name === "reload" && v.st.loading ? "stop" : name }) }, icon(name));

// repo: owner/name. facts: short line at the right. settings(url, button): "Find settings", or null when there is no installed quant.
export function show(where, repo, facts, settings, back) {      // back: to the app's own page of the model
  close();
  const page = h("div", { class: "pv-page", tabindex: "0", role: "application", "aria-label": "Web page. Click into it to type." });
  const img = h("img", { alt: "", draggable: "false", class: "hidden" });
  const wait = h("div", { class: "pv-wait" }, "Opening the page…");
  const zoomed = h("div", { class: "pv-zoom hidden" });
  page.append(img, wait, zoomed);
  const me = v = { repo, page, img, wait, zoomed, url: HF + repo, zoom: 0, st: {}, guides: [], frame: 0, state: 0, on: false, opened: false, queue: [], sending: false, held: false,
    tabs: h("div", { class: "pv-tabs" }), facts, note: h("div", { class: "pv-note hidden" }), load: h("div", { class: "pv-load" }),
    back: nav("back", "Back"), forward: nav("forward", "Forward"), reload: nav("reload", "Reload"),
    address: h("input", { class: "pv-url", type: "text", spellcheck: "false", "aria-label": "Address" }) };
  me.address.value = me.url;
  me.address.onkeydown = (e) => { if (e.key === "Enter") { go({ url: me.address.value.trim() }); page.focus(); } if (e.key === "Escape") { me.address.value = me.st.url || me.url; page.focus(); } };
  me.address.onfocus = () => me.address.select();
  const find = h("button", { class: "btn", type: "button", disabled: !settings, title: settings ? "Reads this page, its tables and pictures, for run settings" : "Download a quant of this model first",
    onclick: () => settings(me.st.url || me.url, find) }, "Find settings here");
  where.classList.add("live");
  where.replaceChildren(h("div", { class: "pv" }, me.tabs, h("div", { class: "pv-bar" }, back ? h("button", { class: "btn small", type: "button", onclick: back }, "\u2190 Overview") : "", me.back, me.forward, me.reload, me.address, find,
    h("button", { class: "btn", type: "button", onclick: () => openOut(me.st.url || me.url) }, "Open in my browser ↗")), me.load, me.note, page));
  tabs();
  mouse(me);
  keys(me);
  me.sizes = new ResizeObserver(() => { clearTimeout(me.sizing); me.sizing = setTimeout(() => size(me), 120); });
  me.sizes.observe(page);
  me.sight = new IntersectionObserver((all) => { me.inSight = all[all.length - 1].isIntersecting; wake(me); });
  me.sight.observe(page);
}

export function close() {
  if (!v) return;
  const old = v;
  v = null;
  old.sizes.disconnect();
  old.sight.disconnect();
  if (old.opened) api("/api/hub/page/hide", { viewer }).catch(() => {});
}
document.addEventListener("visibilitychange", () => v && wake(v));

function wake(me) {
  const on = me === v && me.inSight && !document.hidden;
  if (on === me.on) return;
  me.on = on;
  if (on) run(me);
  else if (me.opened) api("/api/hub/page/hide", { viewer }).catch(() => {});
}

function note(me, text, button) {
  me.note.replaceChildren(text, button || "");
  me.note.classList.toggle("hidden", !text);
}

// The page is laid out as wide as the panel is in the app's own size; "scale" makes its pictures as sharp as this screen.
function measure(me) {
  const r = me.page.getBoundingClientRect();
  const own = Number(getComputedStyle(document.body).zoom) || 1;
  me.zoom ||= Math.min(1, Math.max(0.8, Math.round(r.width / own / 100) / 10));          // a narrow panel starts a little smaller, so the page keeps its shape
  const zoom = own * me.zoom;
  me.w = Math.max(300, Math.round(r.width / zoom));
  me.h = Math.max(200, Math.round(r.height / zoom));
  return { width: me.w, height: me.h, scale: r.width * window.devicePixelRatio / me.w };
}
function size(me) {
  if (me === v && me.opened && me.on) api("/api/hub/page/size", { viewer, ...measure(me) }).catch(() => {});
}

async function run(me) {
  if (me.running) return;
  me.running = true;
  let failed = 0;
  while (me === v && me.on) {
    try {
      if (!me.opened) {
        await new Promise((ok) => setTimeout(ok, 200));          // somebody clicking through the list does not open every page
        if (me !== v || !me.on) break;
        const at = await api("/api/hub/page/show", { viewer, url: me.st.url || me.url, ...measure(me) });
        Object.assign(me, { opened: true, frame: at.frame_n, state: 0 });
      }
      const got = await api("/api/hub/page/look", { viewer, frame: me.frame, state: me.state });
      if (me !== v) break;
      failed = 0;
      if (got.gone) {
        me.opened = false;
        if (!got.gone.includes("another window")) continue;
        me.on = false;
        note(me, got.gone, h("button", { class: "btn small", type: "button", onclick: () => { note(me, ""); wake(me); } }, "Show it here"));
        break;
      }
      me.frame = got.frame_n;
      me.state = got.state_n;
      if (got.state) told(me, got.state);
      if (got.frame) {
        me.img.src = "data:image/jpeg;base64," + got.frame.data;
        await me.img.decode().catch(() => {});
        me.img.classList.remove("hidden");
        me.wait.classList.add("hidden");
      }
    } catch (e) {
      me.opened = false;
      if (++failed > 1) {
        me.on = false;
        note(me, e.message, h("button", { class: "btn small", type: "button", onclick: () => { note(me, ""); wake(me); } }, "Try again"));
        break;
      }
    }
  }
  me.running = false;
  if (me === v && me.on) run(me);
}

function told(me, st) {
  me.st = st;
  if (document.activeElement !== me.address && st.url) me.address.value = st.url;
  me.back.disabled = !st.back;
  me.forward.disabled = !st.forward;
  me.load.classList.toggle("on", st.loading);
  me.reload.replaceChildren(icon(st.loading ? "stop" : "reload"));
  me.reload.title = st.loading ? "Stop" : "Reload";
  note(me, st.message);
  if (st.url?.startsWith(HF + me.repo) && st.guides.length) me.guides = st.guides.filter((g) => about(me.repo, g));
  if (st.copied) copy(me, st.copied);
  tabs();
}

// A guide counts when it names this model family ("qwen", "ornith"), not when it explains how to install something.
const about = (repo, g) => { const word = repo.split("/")[1].toLowerCase().match(/[a-z]{3,}/)?.[0]; return !!word && (g.url + " " + g.text).toLowerCase().includes(word); };

function tabs() {
  const now = (v.st.url || v.url).split(/[?#]/)[0].replace(/\/$/, ""), base = HF + v.repo;
  const all = [["Model page", base, now === base], ["Files", base + "/tree/main", /\/(tree|blob)\//.test(now) && now.startsWith(base + "/")], ["Discussions", base + "/discussions", now.startsWith(base + "/discussions")],
    ...v.guides.slice(0, 2).map((g) => ["Unsloth: " + (g.text || "guide"), g.url, now === g.url.replace(/\/$/, "")])];
  v.tabs.replaceChildren(...all.map(([name, url, on]) => h("button", { class: "pv-tab" + (on ? " on" : "") + (name.startsWith("Unsloth") ? " guide" : ""), type: "button", title: url, onclick: () => go({ url }) }, name)), h("span", { class: "pv-facts" }, v.facts || ""));
}

function go(what) {
  const me = v;
  if (me.opened) api("/api/hub/page/go", { viewer, ...what }).catch((e) => { note(me, e.message); });
  else if (what.url) me.st.url = what.url;
}

// --- input ---
function push(me, e) {
  const last = me.queue[me.queue.length - 1];
  if (last && e.t === "move" && last.t === "move") me.queue.pop();
  if (last && e.t === "wheel" && last.t === "wheel") { last.dx += e.dx; last.dy += e.dy; } else me.queue.push(e);
  send(me);
}
async function send(me) {
  if (me.sending) return;
  me.sending = true;
  while (me.queue.length && me === v && me.opened) {
    const events = me.queue.splice(0);
    try {
      const got = await api("/api/hub/page/input", { viewer, events });
      if (got.cursor) me.page.style.cursor = got.cursor;
    } catch { me.queue = []; }
    await new Promise((ok) => setTimeout(ok, 15));
  }
  me.sending = false;
}
const mods = (e) => (e.altKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.metaKey ? 4 : 0) | (e.shiftKey ? 8 : 0);

function mouse(me) {
  const { page } = me;
  const at = (e) => { const r = page.getBoundingClientRect(); return { x: (e.clientX - r.left) * me.w / r.width, y: (e.clientY - r.top) * me.h / r.height, m: mods(e) }; };
  const move = (e) => push(me, { t: "move", ...at(e), b: me.held ? "left" : "none", held: me.held });
  const up = (e) => {
    if (e.button !== 0) return;
    me.held = false;
    window.removeEventListener("mousemove", move);
    window.removeEventListener("mouseup", up);
    push(me, { t: "up", ...at(e), b: "left", n: e.detail || 1 });
  };
  page.onmousedown = (e) => {
    e.preventDefault();
    page.focus({ preventScroll: true });
    if (e.button === 3 || e.button === 4) return go({ act: e.button === 3 ? "back" : "forward" });
    if (e.button !== 0) return;
    me.held = true;
    window.addEventListener("mousemove", move);          // a selection may leave the panel
    window.addEventListener("mouseup", up);
    push(me, { t: "down", ...at(e), b: "left", held: true, n: e.detail || 1 });
  };
  page.onmousemove = (e) => { if (!me.held) move(e); };
  page.oncontextmenu = (e) => e.preventDefault();
  page.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (e.ctrlKey) return zoom(me, e.deltaY < 0 ? 0.1 : -0.1);
    const step = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? me.h : 1;
    push(me, { t: "wheel", ...at(e), dx: e.deltaX * step, dy: e.deltaY * step });
  }, { passive: false });
}

function zoom(me, by) {
  me.zoom = by ? Math.min(3, Math.max(0.5, Math.round((me.zoom + by) * 10) / 10)) : 1;
  me.zoomed.textContent = Math.round(me.zoom * 100) + "%";
  me.zoomed.classList.remove("hidden");
  clearTimeout(me.zooming);
  me.zooming = setTimeout(() => { me.zoomed.classList.add("hidden"); size(me); }, 400);
}

async function copy(me, text) {
  if (!text) return;
  try { await navigator.clipboard.writeText(text); me.zoomed.textContent = "Copied"; } catch { me.zoomed.textContent = "Your browser did not allow copying"; }
  me.zoomed.classList.remove("hidden");
  setTimeout(() => me.zoomed.classList.add("hidden"), 1200);
}

function keys(me) {
  const { page } = me;
  const key = (e, down) => {
    const typed = e.key.length === 1 && ((!e.ctrlKey && !e.altKey && !e.metaKey) || e.getModifierState("AltGraph"));
    push(me, { t: "key", down, key: e.key, code: e.code, vk: e.keyCode, m: typed ? mods(e) & 8 : mods(e), all: e.ctrlKey && e.code === "KeyA",
      text: typed ? e.key : e.key === "Enter" ? "\r" : "" });
  };
  page.onkeydown = async (e) => {
    const c = (e.ctrlKey || e.metaKey) && !e.altKey ? e.key.toLowerCase() : "";
    if (e.key === "Process" || e.key === "Dead" || e.isComposing) return;
    if (c === "v") return;                                       // the paste event below brings the text
    if (e.key === "F5" || c === "r") { e.preventDefault(); return go({ act: "reload" }); }
    if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); return go({ act: e.key === "ArrowLeft" ? "back" : "forward" }); }
    if (c === "0") { e.preventDefault(); return zoom(me, 0); }
    if (["t", "w", "n", "+", "-", "="].includes(c) || /^F\d+$/.test(e.key)) return;       // these belong to the app's own window
    e.preventDefault();
    if (c === "l") return me.address.focus();
    if (c === "c" || c === "x") {
      copy(me, (await api("/api/hub/page/selection", { viewer }).catch(() => ({}))).text);
      if (c === "x") for (const down of [true, false]) push(me, { t: "key", down, key: "Delete", code: "Delete", vk: 46, m: 0 });
      return;
    }
    key(e, true);
  };
  page.onkeyup = (e) => { if (!["Process", "Dead"].includes(e.key)) key(e, false); };
  page.onpaste = (e) => { e.preventDefault(); const text = e.clipboardData.getData("text/plain"); if (text) push(me, { t: "text", text }); };
}
