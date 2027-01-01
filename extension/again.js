// THE BROWSER WAS STARTED ANEW, and it brings back the tabs of last time under new numbers. Nobody knew the app's own among them any more, so they stayed open for good (his word 01-01 06:55: three from last night).
// So the address of each own tab is written down. After a start, a tab with such an address is the app's again, but only where no tab of his can be meant: in the green group "Agent", or in a window in which nothing else stands.
const places = { get: async () => (await chrome.storage.local.get("places")).places || {}, put: (all) => chrome.storage.local.set({ places: all }) };
let placing = Promise.resolve();
const placed = (work) => (placing = placing.then(async () => { const all = await places.get(); if (await work(all) !== false) await places.put(all); }).catch(() => {}));
const web = (url) => /^https?:/.test(url || "");

/** From time to time: where do the own tabs stand now? mine: numbers of the own tabs. What went with its window a while ago is forgotten; was it the whole browser, nobody gets here. */
const notePlaces = (mine) => placed(async (all) => {
  const was = JSON.stringify(all);
  for (const id of Object.keys(all)) if (all[id].gone ? Date.now() - all[id].gone > 60000 : !mine.includes(Number(id))) delete all[id];
  for (const id of mine) { const t = await chrome.tabs.get(id).catch(() => null); if (t && web(t.url) && !t.incognito) all[id] = { url: t.url }; }
  return JSON.stringify(all) === was ? false : true;
});
chrome.tabs.onUpdated.addListener((id, info) => { if (web(info.url)) placed((all) => { if (!all[id]) return false; all[id] = { url: info.url }; }); });
chrome.tabs.onRemoved.addListener((id, how) => placed((all) => { if (!all[id]) return false; if (how.isWindowClosing) all[id].gone = Date.now(); else delete all[id]; }));

/** After a start of the browser. right: numbers that still hold. own(ids): these are the app's again. */
async function bringBack(right, own) {
  let want = [];
  await placed((all) => { for (const k of Object.keys(all)) if (!right.includes(Number(k))) { want.push(all[k].url); delete all[k]; } });
  for (let n = 0; want.length && n < 8; n += 1) {                          // the tabs come back little by little
    const all = await chrome.tabs.query({}), groups = new Set((await chrome.tabGroups.query({ title: "Agent", color: "green" })).map((g) => g.id)), urls = new Set(want);
    const at = (t) => t.pendingUrl || t.url, alone = (t) => all.every((x) => x.windowId !== t.windowId || urls.has(at(x))), found = [];
    for (const url of urls) {
      const hits = all.filter((t) => at(t) === url && !t.pinned && !right.includes(t.id) && (groups.has(t.groupId) || alone(t))), number = want.filter((x) => x === url).length;
      if (hits.length && hits.length <= number) found.push(...hits);       // more of them than there were: one is his, so none is taken
    }
    if (found.length) { await own(found.map((t) => t.id)); for (const t of found) want.splice(want.indexOf(at(t)), 1); }
    await new Promise((done) => setTimeout(done, 1500));
  }
}
