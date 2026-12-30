// Cookies of websites HE closes (his word 12-29 23:18; core/site_mine.py decides, for each website). Only while he has switched it on in the app; private windows are never looked at.
// The app gets the name of a website whose last tab is closed, and whether the NAMES of its cookies look like a login. What stands in a cookie, on a page or in a password box is never read or sent.
let mines = false, minePut = Promise.resolve();
const MAYBE = /(?:^|[_.\-])(?:auth|login|logged|signin|signed|remember|user|userid|uid|account|jwt|sso|sapisid|access|refresh|token|c_user|li_at|xs)(?:$|[_.\-\d])|^[a-z_]*(?:auth|login|loggedin|sapisid)[a-z_]*$/i;
/** open: tab -> the websites it was on; hosts: website -> the addresses he was on; due: website -> { at, how, site }. Kept where it outlives this script. */
const mineKept = async () => ({ open: {}, hosts: {}, due: {}, ...(await chrome.storage.local.get("mine")).mine });
const mineChange = (work) => (minePut = minePut.then(async () => { const m = await mineKept(); const out = await work(m); await chrome.storage.local.set({ mine: m }); return out; }).catch(() => {}));

async function mineOn(on) {
  if (on !== mines) {
    mines = on;
    const there = (await chrome.scripting.getRegisteredContentScripts({ ids: ["signed"] }).catch(() => [])).length;
    if (on && !there) await chrome.scripting.registerContentScripts([{ id: "signed", matches: ["http://*/*", "https://*/*"], js: ["signed.js"], runAt: "document_idle", persistAcrossSessions: false }]);
    if (!on && there) await chrome.scripting.unregisterContentScripts({ ids: ["signed"] });
    if (on) await mineLook(); else await mineChange((m) => { m.open = {}; m.hosts = {}; m.due = {}; });
  }
  if (on) await mineSweep();
}
/** What is open now; websites that were open before and are not any more (the browser was closed) are done with. */
const mineLook = async () => {
  const now = {}, before = (await mineKept()).open;
  for (const t of await chrome.tabs.query({})) { const h = t.incognito || tabs.has(t.id) ? "" : hostOf(t.url || ""); if (h) now[t.id] = before[t.id]?.includes(h) ? before[t.id] : [h]; }
  await mineChange((m) => { m.open = now; for (const h of Object.values(now).flat()) m.hosts[h] = 1; });
  const still = Object.values(now).flat();
  for (const h of new Set(Object.values(before).flat())) if (!still.includes(h)) await mineLeft(h);
};
/** Every website a tab was on belongs to it until the tab itself is closed: from the shop to the payment and back, nothing may go meanwhile. */
chrome.webNavigation.onCommitted.addListener(async (e) => {
  if (!mines || e.frameId !== 0 || tabs.has(e.tabId)) return;
  const t = await chrome.tabs.get(e.tabId).catch(() => null), host = hostOf(e.url);
  if (!t || !host || t.incognito || Object.hasOwn(await ours.get(), e.tabId)) return;
  await mineChange((m) => { const had = m.open[e.tabId] ||= []; if (!had.includes(host)) had.push(host); m.hosts[host] = 1; });
});
chrome.tabs.onRemoved.addListener(async (tab) => {
  if (!mines) return;
  let was = [];
  await mineChange((m) => { was = m.open[tab] || []; delete m.open[tab]; });
  for (const h of was) await mineLeft(h);
});
const mineUsed = async (site) => Object.values((await mineKept()).open).flat().some((h) => inside(h, site)) || (await chrome.tabs.query({})).some((t) => !t.incognito && inside(hostOf(t.url || t.pendingUrl || ""), site));

async function mineLeft(host) {
  const wide = host.split(".").slice(-2).join("."), names = (await every()).filter((c) => ofSite(c, host) || host.endsWith(c.domain.replace(/^\./, "")) || ofSite(c, wide)).map((c) => c.name);
  const got = await post("closed", { site: host, maybe: names.some((n) => MAYBE.test(n)) }).catch(() => null);
  if (!got?.site || got.how === "keep" || await mineUsed(got.site)) return;
  await mineChange((m) => { m.due[got.site] = { at: Date.now() + got.wait * 1000, how: got.how }; });
  setTimeout(() => mineSweep().catch(() => {}), got.wait * 1000 + 200);
}

async function mineSweep() {
  const { due } = await mineKept();
  for (const [site, d] of Object.entries(due)) {
    if (d.at > Date.now()) continue;
    const mine = await mineChange((m) => { const there = Object.hasOwn(m.due, site); delete m.due[site]; return there; });
    if (!mine || await mineUsed(site)) continue;
    const now = (await every()).filter((c) => ofSite(c, site)), hosts = Object.keys((await mineKept()).hosts).filter((h) => inside(h, site));
    const again = await post("closed", { site, maybe: now.some((c) => MAYBE.test(c.name)) }).catch(() => null);      // he may have changed it, or signed in meanwhile
    if (!again || again.how === "keep") continue;
    if (again.how === "clean") {
      for (const c of now) await chrome.cookies.remove({ url: `http${c.secure ? "s" : ""}://${c.domain.replace(/^\./, "")}${c.path}`, name: c.name, storeId: c.storeId, ...(c.partitionKey ? { partitionKey: c.partitionKey } : {}) }).catch(() => {});
      if (hosts.length) await chrome.browsingData.remove({ origins: hosts.flatMap((h) => [`https://${h}`, `http://${h}`]) }, { localStorage: true, indexedDB: true, cacheStorage: true, serviceWorkers: true, fileSystems: true }).catch(() => {});
      await mineChange((m) => { for (const h of hosts) delete m.hosts[h]; });
    }
    post("emptied", { site, cookies: now.length, how: again.how }).catch(() => {});
  }
}
/** signed.js: he is signed in there. The website is the one the browser names. */
chrome.runtime.onMessage.addListener((m, from) => {
  if (!mines || from.id !== chrome.runtime.id || m?.signed !== true || !from.tab || from.tab.incognito) return;
  const site = hostOf(from.url || "");
  if (site) post("signed", { site }).catch(() => {});
});
