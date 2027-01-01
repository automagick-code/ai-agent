// The agent's hands in his own browser. It asks the app on this PC (127.0.0.1) what to do and does exactly that one thing, only in tabs the app opened or he pointed to.
// The app decides what is allowed (core/browse_gate.py). Nothing here reads a password, what stands in a cookie, or the history.
importScripts("lock.js");                                                  // post(): signed both ways
importScripts("forget.js");                                                // cleaning up after a website
importScripts("mine.js");                                                  // cookies of websites he closes himself

importScripts("behind.js");                                                // the data a page loads
importScripts("lesson.js");                                                // learning mode: he shows what is what
importScripts("again.js");                                                 // its own tabs, after the browser was started anew
importScripts("downloads.js");                                             // files its own tabs download
importScripts("sight.js");                                                 // a picture with numbers, and frames

const tabs = new Map();                                                    // tab -> { hosts, held, said, declined, yes }
// Which tabs are the app's own is kept where it outlives this script: the browser puts it to sleep, and an update loads it anew. Then nobody knew them any more and they stayed open (12-29).
const ours = { get: async () => (await chrome.storage.local.get("ours")).ours || {}, put: (all) => chrome.storage.local.set({ ours: all }) };
let queued = Promise.resolve();
const keepNote = (work) => (queued = queued.then(async () => { const all = await ours.get(); work(all); await ours.put(all); }).catch(() => {}));
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
let anew = false;
chrome.runtime.onStartup.addListener(() => { anew = true; });
/** Is this the first time this script runs since the browser was started (or since an update of the extension)? Then the numbers are looked at: one that still shows the address that was written down is right, the others are looked for (again.js). */
const started = (async () => {
  if ((await chrome.storage.session.get("here")).here) return;
  await chrome.storage.session.set({ here: true });
  await wait(400);                                                         // so that onStartup has had its say
  const all = await ours.get(), were = await places.get(), right = [];
  for (const id of Object.keys(all).map(Number)) { const t = await chrome.tabs.get(id).catch(() => null); if (t && (were[id] ? t.url === were[id].url : !anew)) right.push(id); }
  await keepNote((now) => { for (const id of Object.keys(now)) if (!right.includes(Number(id))) delete now[id]; });
  bringBack(right, (ids) => keepNote((now) => { for (const id of ids) now[id] = 0; })).catch(() => {});      // not waited for: the work goes on meanwhile
})().catch(() => {});
let running = false;
const noted = () => started.then(ours.get).then((all) => notePlaces(Object.keys(all).map(Number))).catch(() => {});

async function loop() {
  if (running) return;
  running = true;
  await started;
  const brand = (navigator.userAgentData?.brands || []).map((b) => b.brand).filter((b) => !/not.?a.?brand|chromium/i.test(b))[0] || "a browser";
  for (let misses = 0; misses < 4;) {
    try {
      const job = await post("poll", { version: chrome.runtime.getManifest().version, browser: brand });
      misses = 0;
      await chrome.runtime.getPlatformInfo();                              // a sign of life, else the browser puts this script to sleep
      if (job.reload) { chrome.runtime.reload(); return; }
      learn(Boolean(job.learn));
      forgets = job.forget === true;
      sweep().catch(() => {});
      noted();
      dropOld().catch(() => {});
      mineOn(job.mine === true).catch(() => {});
      keys(job.logins || []);
      if (job.id) work(job);
    } catch { misses += 1; await wait(3000); }                             // the app is not running
  }
  running = false;
}
chrome.alarms.create("wake", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(loop);
chrome.runtime.onStartup.addListener(loop);
chrome.runtime.onInstalled.addListener(loop);
loop();

async function work(job) {
  let out;
  try {
    if (!Object.hasOwn(DO, job.do)) throw new Error("unknown");
    out = { id: job.id, ok: true, value: await DO[job.do](job.args || {}) };
  } catch (e) { out = { id: job.id, ok: false, error: String(e?.message || e).slice(0, 300) }; }
  try { await post("answer", out); } catch { /* the app is gone, it will ask again */ }
  noted();
}

// ---------- what he fills into forms himself: only when he switched it on in the app ----------
let learns = null;
async function learn(on) {
  if (learns === on) return;
  learns = on;
  const there = await chrome.scripting.getRegisteredContentScripts({ ids: ["learn"] }).catch(() => []);
  if (on && !there.length) await chrome.scripting.registerContentScripts([{ id: "learn", matches: ["http://*/*", "https://*/*"], js: ["fields.js", "learn.js"], runAt: "document_start", persistAcrossSessions: false }]);
  if (!on && there.length) await chrome.scripting.unregisterContentScripts({ ids: ["learn"] });
}
let keyed = null;
/** Where a password is kept: the small key stands in the password box there (fill.js). */
async function keys(sites) {
  const now = JSON.stringify(sites);
  if (keyed === now) return;
  keyed = now;
  if ((await chrome.scripting.getRegisteredContentScripts({ ids: ["fill"] }).catch(() => [])).length) await chrome.scripting.unregisterContentScripts({ ids: ["fill"] });
  if (sites.length) await chrome.scripting.registerContentScripts([{ id: "fill", matches: sites.flatMap((s) => [`https://${s}/*`, `https://*.${s}/*`]), js: ["fill.js"], runAt: "document_idle", persistAcrossSessions: false }]);
}
chrome.runtime.onMessage.addListener((m, from, back) => {                  // his click on the key: the website is the one the browser names, not one the page says
  if (from.id !== chrome.runtime.id || !m?.login || !from.tab || from.frameId !== 0) return;
  let site = ""; try { const u = new URL(from.url); if (u.protocol !== "https:") return; site = u.hostname; } catch { return; }
  post("login", { site }).then(back, () => back(null));
  return true;
});
chrome.runtime.onMessage.addListener((m, from) => {                        // only from learn.js: a website has no way in here
  if (learns !== true || from.id !== chrome.runtime.id || !m?.learned || !from.tab || from.tab.incognito) return;
  let site = ""; try { site = new URL(from.url).hostname; } catch { return; }
  post("learned", { ...m.learned, site }).catch(() => {});
});

// ---------- one tab ----------
const known = (tab) => { if (!tabs.has(tab)) throw new Error("closed"); return tabs.get(tab); };

/** The tab can only show the websites on the list: anything else is stopped before it loads, also when a page sends on to it. */
async function fence(tab, hosts) {
  known(tab).hosts = hosts;
  if (!Array.isArray(hosts)) {                                              // everywhere but where he said never
    await chrome.declarativeNetRequest.updateSessionRules({ removeRuleIds: [tab], addRules: hosts.never.length ? [{ id: tab, priority: 1, action: { type: "block" },
      condition: { tabIds: [tab], resourceTypes: ["main_frame"], requestDomains: hosts.never, ...(hosts.but.length ? { excludedRequestDomains: hosts.but } : {}) } }] : [] });
    return;
  }
  await chrome.declarativeNetRequest.updateSessionRules({ removeRuleIds: [tab], addRules: [{ id: tab, priority: 1, action: { type: "block" },
    condition: { tabIds: [tab], resourceTypes: ["main_frame"], ...(hosts.length ? { excludedRequestDomains: hosts } : {}) } }] });
}

chrome.webNavigation.onErrorOccurred.addListener((e) => { if (e.frameId === 0 && tabs.has(e.tabId) && /BLOCKED_BY_CLIENT/.test(e.error)) tabs.get(e.tabId).held = e.url; });
/** The app's lists of bad websites are far too long for a rule of the browser. So the app is asked each time one of its tabs goes somewhere, also when a page sends on; if it must not be there the tab leaves at once. */
function ask(e) {
  const k = tabs.get(e.tabId);
  if (!k || k.his || e.frameId !== 0) return;
  const site = k.goes = /^https?:/.test(e.url) ? new URL(e.url).hostname : "";
  if (!site || !k.hosts || Array.isArray(k.hosts)) return;                  // only his own list counts: the rule above holds it already
  k.asks = Promise.all([k.asks, post("site", { site }).then(async (got) => {
    if (!got?.stop || k.goes !== site || !tabs.has(e.tabId)) return;
    k.held = e.url;
    await leave(e.tabId);
  }).catch(() => {})]);
}
chrome.webNavigation.onBeforeNavigate.addListener(ask);
chrome.webNavigation.onCommitted.addListener(ask);
const leave = (tab) => chrome.tabs.update(tab, { url: "about:blank" });
/** A page opened a tab by itself while the app worked in it: it belongs to that work. A tab he opens with a click of his own does not. */
let working = 0;
const unseen = async (tab) => { const t = await chrome.tabs.get(tab).catch(() => null); return Boolean(t) && !(t.active && (await chrome.windows.get(t.windowId)).focused); };      // he is not at this page, so no click of his opened anything
const child = async (tab, from) => { if (from === undefined || !working || Date.now() - working > 5000 && !(await unseen(from)) || tabs.get(from)?.his) return; keepNote((all) => { if (tabs.has(from)) all[tab] = from; else if (Object.hasOwn(all, from)) all[tab] = all[from] || from; }); };      // also one that such a tab opened in its turn
chrome.tabs.onCreated.addListener((t) => child(t.id, t.openerTabId));
chrome.webNavigation.onCreatedNavigationTarget.addListener((e) => child(e.tabId, e.sourceTabId));      // 12-31: a tab opened by a script often names no opener, so it was never closed
chrome.tabs.onRemoved.addListener((tab) => { keepNote((all) => { delete all[tab]; }); const k = tabs.get(tab); if (tabs.delete(tab)) gone(k), chrome.declarativeNetRequest.updateSessionRules({ removeRuleIds: [tab] }); });

/** One of the functions of page.js, in a world of its own that the page's scripts can not reach. */
async function run(tab, op, args = []) {
  known(tab);
  await chrome.scripting.executeScript({ target: { tabId: tab }, files: ["fields.js", "page.js"] });
  const [got] = await chrome.scripting.executeScript({ target: { tabId: tab }, func: (o, a) => globalThis.__own[o](...a), args: [op, args] });
  return got?.result ?? null;
}

async function state(tab) {
  await Promise.race([known(tab).asks, wait(4000)]);
  const t = await chrome.tabs.get(tab), f = await chrome.webNavigation.getFrame({ tabId: tab, frameId: 0 }).catch(() => null), k = known(tab);
  const out = { tab, url: f?.url || t.url || "", doc: f?.documentId || "", failed: Boolean(f?.errorOccurred), held: k.held || "", said: k.said || [], declined: k.declined || "", files: waitingFor(tab) };
  k.held = ""; k.said = []; k.declined = "";
  return out;
}

/** patient: so long it goes on waiting while the page still shows that it is loading, or shows hardly anything (12-31: pages that come in late were read too early). */
async function settle(tab, most = 12000, patient = 1500) {
  const begun = Date.now(), end = begun + most; let before = null;
  await wait(300);
  while (Date.now() < end) {
    let now = null;
    if ((await chrome.tabs.get(tab)).status === "complete") { try { now = JSON.stringify(await run(tab, "size")); } catch { if (known(tab).held) return; } }
    if (now && now === before) {
      const late = Date.now() - begun < patient ? await run(tab, "late").catch(() => "") : "";
      if (!late || late === "thin" && Date.now() - begun > 3000) return;
    }
    before = now;
    await wait(400);
  }
}

// ---------- a real press, as a hand does it: the browser only hands its kept password to a page after one ----------
const say = (tab, method, params) => chrome.debugger.sendCommand({ tabId: tab }, method, params);
/** A page nobody sees now (a tab behind, a window that others cover) is not drawn, and then a press of the mouse waits forever and never arrives (12-29: newegg, "Condition"). While the app works in it, it counts as seen; nothing comes to the front. */
async function attach(tab) {
  await chrome.debugger.attach({ tabId: tab }, "1.3");
  await say(tab, "Emulation.setFocusEmulationEnabled", { enabled: true }).catch(() => {});
}
/** Longer than that: the way of the mouse is not taken here, the page presses it itself. */
const soon = (work, ms = 2500) => Promise.race([work, wait(ms).then(() => { throw new Error("slow"); })]);
chrome.debugger.onEvent.addListener((from, method, p) => {
  const k = tabs.get(from.tabId);
  if (!k || method !== "Page.javascriptDialogOpening") return;
  const yes = p.type === "alert" || p.type === "beforeunload" || p.type === "confirm" && k.yes;
  (k.said ||= []).push([p.type, String(p.message || "").slice(0, 300), yes]);
  if (p.type === "confirm" && !yes) k.declined = String(p.message || "a question of the page").slice(0, 300);
  say(from.tabId, "Page.handleJavaScriptDialog", { accept: yes }).catch(() => {});
});

/** The window the app made for its pages, when it is still there. */
async function ownWindow(priv = false) {
  for (const k of [...tabs.values()].reverse()) if (k.window && Boolean(k.priv) === priv) try { return (await chrome.windows.get(k.window)).id; } catch { /* he closed it */ }
  return 0;
}

const DO = {
  async open({ tab, url, hosts, place, priv, hear }) {
    const first = place === "front" && (!tab || !tabs.has(tab));                                 // place: tab (behind), window (one of its own, not in front), front
    if (priv) { if (!(await chrome.extension.isAllowedIncognitoAccess())) throw new Error("noprivate"); place = "window"; }      // a private window: its cookies are gone when its last tab closes
    if (!tab || !tabs.has(tab)) {
      const windows = await chrome.windows.getAll({ windowTypes: ["normal"] });
      const mine = place === "window" ? await ownWindow(Boolean(priv)) : 0;
      const made = place === "window" ? (mine ? await chrome.tabs.create({ active: true, url: "about:blank", windowId: mine }) : (await chrome.windows.create({ focused: false, incognito: Boolean(priv), url: "about:blank", width: 1200, height: 900 })).tabs[0]) : windows.length ? await chrome.tabs.create({ active: place === "front", url: "about:blank", windowId: (windows.find((w) => w.focused && !w.incognito) || windows.find((w) => !w.incognito) || windows[0]).id }) : (await chrome.windows.create({ focused: false, url: "about:blank" })).tabs[0];
      tab = made.id;
      tabs.set(tab, { window: place === "window" ? made.windowId : 0, priv: Boolean(priv) });
      await keepNote((all) => { all[made.id] = 0; });
      if (place !== "window") try {                                        // a group would pull it into the window he works in
        const old = (await chrome.tabGroups.query({ title: "Agent", windowId: made.windowId }))[0];
        const group = await chrome.tabs.group({ tabIds: tab, ...(old ? { groupId: old.id } : {}) });
        if (!old) await chrome.tabGroups.update(group, { title: "Agent", color: "green" });
      } catch { /* only for the eye */ }
    }
    await fence(tab, hosts);
    if (forgets) { await look(known(tab)).catch(() => {}); known(tab).looked = true; }
    const load = async () => { await chrome.tabs.update(tab, { url });
    if (first) { const t = await chrome.tabs.get(tab); await chrome.windows.update(t.windowId, { focused: true, ...((await chrome.windows.get(t.windowId)).state === "minimized" ? { state: "normal" } : {}) }).catch(() => {}); }      // the window too, not only the tab in it (12-31)
    await settle(tab, 14000, 7000); };
    const got = hear ? await heard(tab, load) : await load();
    if (tabs.has(tab)) tabs.get(tab).looked = false;
    return { ...(await state(tab)), ...(got ? { heard: got } : {}) };
  },
  async allow({ tab, hosts }) { if (!known(tab).his) await fence(tab, hosts); return true; },
  async front() {                                                          // the tab he has in front of him: only its address and title
    const [t] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    return t ? { tab: t.id, url: t.url || "", title: t.title || "", hidden: t.incognito } : null;
  },
  async take({ tab, url }) {                                               // his own tab, after his yes; it is not fenced, he goes on using it
    const t = await chrome.tabs.get(tab);
    if (t.url !== url || t.incognito) throw new Error("changed");
    if (!tabs.has(tab)) tabs.set(tab, { his: true });
    return state(tab);
  },
  async shot({ tab, number }) {                                            // the visible part of the page, as he sees it; number: only that button (core/did.py)
    const clip = number ? await run(tab, "box", [number]) : null;
    if (number && !clip) return "";
    try {
      await attach(tab);
      try { const got = await Promise.race([say(tab, "Page.captureScreenshot", { format: "jpeg", quality: 80, ...(clip ? { clip: { ...clip, scale: 1 } } : {}) }), wait(8000)]); if (got?.data) return got.data; }
      finally { await chrome.debugger.detach({ tabId: tab }).catch(() => {}); }
    } catch { /* another program is looking at this tab: the other way */ }
    if (number) return "";
    const t = await chrome.tabs.get(tab);
    return t.active ? (await chrome.tabs.captureVisibleTab(t.windowId, { format: "jpeg", quality: 80 })).split(",")[1] : "";
  },
  async sight({ tab }) {                                                    // the same with numbers on it (sight.js)
    const jpeg = await DO.shot({ tab });
    return jpeg ? numbered(tab, jpeg) : null;
  },
  async parts({ tab, op, arg }) { known(tab); await chrome.scripting.executeScript({ target: { tabId: tab }, files: ["fields.js", "page.js", "parts.js"] }); return run(tab, op, [arg]); },
  async lesson(args) { return lesson(args); },
  async frames({ tab, pick }) { return frames(tab, pick); },
  async behind({ tab }) { return overhear(tab); },
  async scroll({ tab, amount }) { await run(tab, "scroll", [amount]); await settle(tab, 5000, 2500); return run(tab, "where"); },
  async state({ tab }) { return state(tab); },
  async run({ tab, op, args }) { return run(tab, op, args); },
  async click({ tab, number, key, asked, hand, hear }) {                          // hand: like a hand does it: the way there, another spot than the middle, how long the button is held (core/manner.py)
    const off = hand ? [hand.dx, hand.dy] : [0, 0], at = await run(tab, "aim", [number, key, ...off]), k = known(tab);
    if (at.how !== "ok") return { how: at.how };
    k.yes = Boolean(asked);
    working = Date.now();
    let real = false, end = null;
    try {
      await attach(tab);
      await say(tab, "Page.enable");
      if (hear) end = await listenIn(tab);
      const spot = { x: at.x, y: at.y, button: "left", clickCount: 1 };
      for (const [x, y, ms] of hand?.way || []) { await soon(say(tab, "Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none" })); await wait(ms); }
      await soon(say(tab, "Input.dispatchMouseEvent", { type: "mouseMoved", x: at.x, y: at.y, button: "none" }));      // tried before the press: does the mouse arrive at all?
      if (at.free && await run(tab, "still", [number, key, ...off])) {             // nothing slid over it meanwhile
        real = true;
        await say(tab, "Input.dispatchMouseEvent", { ...spot, type: "mousePressed" });
        if (hand) await wait(hand.hold);
        say(tab, "Input.dispatchMouseEvent", { ...spot, type: "mouseReleased" }).catch(() => {});
      }
    } catch { /* another program is looking at this tab: pressed the plain way */ }
    working = Date.now();
    const how = real ? "ok" : await run(tab, "click", [number, key, asked]);
    if (how === "ok") await settle(tab);
    const rows = end ? await end().catch(() => []) : null;
    try { await chrome.debugger.detach({ tabId: tab }); } catch { /* gone already */ }
    k.yes = false;
    return { how, ...(await state(tab)), ...(rows ? { heard: { rows, inside: await run(tab, "data").catch(() => []) || [] } } : {}) };
  },
  async type({ tab, number, text, rests, first, last }) {                   // letter by letter; the app sends it in pieces, so that he can stop it
    if (first) { const how = await run(tab, "begin", [number]); if (how !== "ok") return how; try { await attach(tab); } catch { return "plain"; } }
    let how = "ok";
    try {
      for (let i = 0; i < text.length; i++) {
        if (!await run(tab, "typing", [number])) { how = "lost"; break; }      // the page took the cursor away: nothing goes into another box
        const c = text[i];
        if (c >= " " && c <= "~") { await say(tab, "Input.dispatchKeyEvent", { type: "keyDown", text: c, unmodifiedText: c, key: c }); await say(tab, "Input.dispatchKeyEvent", { type: "keyUp", key: c }); } else await say(tab, "Input.insertText", { text: c });
        await wait(rests[i]);
      }
    } catch { how = "lost"; }
    if (last || how !== "ok") try { await chrome.debugger.detach({ tabId: tab }); } catch { /* gone already */ }
    return how;
  },
  async secret({ tab, number, text, host, both }) {                         // a password he keeps in the app: only into password boxes, only on the website it belongs to
    const boxes = both ? (await run(tab, "passes", [number])).map(([n]) => n) : [number], f = await chrome.webNavigation.getFrame({ tabId: tab, frameId: 0 });
    if (new URL(f.url).hostname !== host) throw new Error("changed");
    let done = 0, hand = false;
    try { await attach(tab); hand = true; } catch { /* another program is looking at this tab */ }
    for (const n of boxes.slice(0, 4)) {
      if (await run(tab, "ready", [n]) !== "ok") continue;
      if (hand) await say(tab, "Input.insertText", { text }).catch(() => {});
      if (await run(tab, "holds", [n]) === text.length || await run(tab, "putSecret", [n, text]) === "ok") done += 1;
    }
    try { if (hand) await chrome.debugger.detach({ tabId: tab }); } catch { /* gone already */ }
    return done;
  },
  async leave({ tab }) { if (!known(tab).his) await leave(tab); return true; },
  async download(args) { return bring(args); },
  async arrived(args) { return arrived(args); },
  async back({ tab }) { try { await chrome.tabs.goBack(tab); } catch { throw new Error("first"); } await settle(tab); return state(tab); },
  async show({ tab }) { const t = await chrome.tabs.update(tab, { active: true }); await chrome.windows.update(t.windowId, { drawAttention: true }); return true; },
  async tidy({ keep, most, away }) {                                             // the app's own tabs that no work needs now; one he is looking at stays. most: never more than so many, the ones websites opened go first, the oldest before the others
    await queued;
    const all = await ours.get(), gone_ = [], opened = [];                 // opened: by a website, in work that still goes on
    for (const id of Object.keys(all).map(Number)) {
      if (keep.includes(id)) continue;
      if (keep.includes(all[id])) { opened.push(id); continue; }
      const t = await chrome.tabs.get(id).catch(() => null);
      if (!t) { gone_.push(id); continue; }
      if (!away && t.active && (await chrome.windows.get(t.windowId)).focused) continue;      // away: nobody touched the PC for a while, so nobody looks at it (01-01: three were there in the morning)
      tabs.delete(id); gone_.push(id);
      await chrome.tabs.remove(id).catch(() => {});
    }
    for (let over = most === undefined ? 0 : keep.length + opened.length - most; over > 0 && opened.length; over -= 1) {
      const id = opened.sort((a, b) => a - b).shift(), t = await chrome.tabs.get(id).catch(() => null);
      if (!away && t && t.active && (await chrome.windows.get(t.windowId)).focused) continue;
      tabs.delete(id); gone_.push(id);
      await chrome.tabs.remove(id).catch(() => {});
    }
    await keepNote((now) => { for (const id of gone_) delete now[id]; });
    return gone_.length;
  },
  async close({ tab }) { const k = tabs.get(tab); if (!k) { if (Object.hasOwn(await ours.get(), tab)) await chrome.tabs.remove(tab).catch(() => {}); return true; } tabs.delete(tab); gone(k); await chrome.declarativeNetRequest.updateSessionRules({ removeRuleIds: [tab] }); if (!k.his) await chrome.tabs.remove(tab); return true; },
};
