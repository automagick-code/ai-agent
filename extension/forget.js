// Cleaning up after a website (his word 12-29 00:59; core/site_forget.py says where and how long): when no tab of the app is on it any more, what the website put into the browser during that visit goes.
// Of cookies only the names are looked at, never what stands in them, and they stay in here. A website he has open himself is left alone.
let forgets = false, visits = null;                                         // site -> { how, wait, before: [names], hosts: [], due }
const load = async () => (visits ||= (await chrome.storage.local.get("visits")).visits || {});
const store = () => chrome.storage.local.set({ visits });
const nameOf = (c) => [c.domain, c.path, c.name, c.partitionKey?.topLevelSite || ""].join("|");
const every = async () => { const plain = await chrome.cookies.getAll({}), split = await chrome.cookies.getAll({ partitionKey: {} }).catch(() => []); return [...new Map([...plain, ...split].map((c) => [nameOf(c), c])).values()]; };
const inside = (host, site) => host === site || host.endsWith("." + site);
const hostOf = (url) => { try { return /^https?:/.test(url) ? new URL(url).hostname : ""; } catch { return ""; } };
const ofSite = (c, site) => inside(c.domain.replace(/^\./, ""), site) || inside(hostOf(c.partitionKey?.topLevelSite || ""), site);
const his = async (site) => (await chrome.tabs.query({})).some((t) => !tabs.has(t.id) && !t.incognito && inside(hostOf(t.url || t.pendingUrl || ""), site));

/** Before a page loads: which cookies are there already? */
async function look(k) {
  k.names = null;
  if (forgets && k && !k.his && !k.priv) k.names = (await every()).map((c) => [{ domain: c.domain, partitionKey: c.partitionKey }, nameOf(c)]);
}
chrome.webNavigation.onBeforeNavigate.addListener((e) => {
  const k = tabs.get(e.tabId);
  if (!k || e.frameId !== 0) return;
  if (k.looked) k.looked = false; else k.looks = look(k).catch(() => {});   // looked: DO.open did it, before it sent the tab there
});

chrome.webNavigation.onCommitted.addListener((e) => { const k = tabs.get(e.tabId); if (k && e.frameId === 0 && !k.his && !k.priv) k.moves = (k.moves || Promise.resolve()).then(() => moved(k, hostOf(e.url))).catch(() => {}); });
async function moved(k, host) {
  if (host === k.host) return;
  k.host = host;
  const got = host && forgets ? await post("forget", { site: host }) : null, was = k.visit;
  await k.looks;
  k.visit = got && (k.names || got.how === "all") && got.how !== "no" ? got.site : "";
  if (k.visit) {
    const all = await load(), v = all[k.visit];
    if (v) { v.due = 0; v.how = got.how; v.wait = got.wait; if (!v.hosts.includes(host)) v.hosts.push(host); }
    else all[k.visit] = { how: got.how, wait: got.wait, hosts: [host], due: 0, before: (k.names || []).filter(([c]) => ofSite(c, k.visit)).map(([, name]) => name) };
    if (await his(k.visit)) all[k.visit].his = true;
    await store();
  }
  if (was && was !== k.visit) await left(was);
}

/** A tab of the app is off this website. The last one: the clock runs. */
async function left(site) {
  const v = (await load())[site];
  if (!v || [...tabs.values()].some((k) => k.visit === site)) return;
  v.due = Date.now() + v.wait * 1000;
  await store();
  setTimeout(sweep, v.wait * 1000 + 100);                                    // did the browser put this script to sleep: loop() looks too
}
const gone = (k) => { if (k?.visit) (k.moves || Promise.resolve()).then(() => left(k.visit)); };

async function sweep() {
  for (const [site, v] of Object.entries(await load())) {
    if (!v.due && ![...tabs.values()].some((k) => k.visit === site)) v.due = Date.now() + v.wait * 1000;      // the tab was lost sight of
    if (!v.due || v.due > Date.now()) continue;
    delete visits[site];
    await store();
    if (v.his || await his(site)) { post("cleaned", { site, his: true }).catch(() => {}); continue; }
    const now = (await every()).filter((c) => ofSite(c, site) && (v.how === "all" || !v.before.includes(nameOf(c))));
    for (const c of now) await chrome.cookies.remove({ url: `http${c.secure ? "s" : ""}://${c.domain.replace(/^\./, "")}${c.path}`, name: c.name, storeId: c.storeId, ...(c.partitionKey ? { partitionKey: c.partitionKey } : {}) }).catch(() => {});
    const whole = v.how === "all" || !v.before.length;                      // it was there before: what else it keeps can not be told apart, so that stays
    if (whole) await chrome.browsingData.remove({ origins: v.hosts.flatMap((h) => [`https://${h}`, `http://${h}`]) }, { localStorage: true, indexedDB: true, cacheStorage: true, serviceWorkers: true, fileSystems: true }).catch(() => {});
    post("cleaned", { site, cookies: now.length, whole }).catch(() => {});
  }
}
