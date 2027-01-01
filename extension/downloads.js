// DOWNLOADS that one of the app's own tabs starts (his words 01-01 14:21 and 14:50): held before they are kept, told to the app, and brought only after his yes. His own downloads are never touched.
const held = new Map();                                                    // download -> { suggest, at, tab, row }
const fileHost = (url) => { try { return new URL(url).hostname; } catch { return ""; } };

/** Which tab of the app did this come from? Only while it works, or a moment after a press there; the page it came from has to be that of the tab. */
async function fromWhere(d) {
  if (d.byExtensionId || Date.now() - working > 15000) return 0;
  for (const [id, k] of [...tabs].reverse()) {
    if (k.his) continue;
    const t = await chrome.tabs.get(id).catch(() => null), at = [fileHost(t?.url), fileHost(t?.pendingUrl), k.goes].filter(Boolean);
    if (at.includes(fileHost(d.referrer)) || at.includes(fileHost(d.url)) || (d.url.startsWith("blob:") && at.includes(fileHost(d.url.slice(5))))) return id;
  }
  return 0;
}

chrome.downloads.onDeterminingFilename.addListener((d, suggest) => {
  fromWhere(d).then(async (tab) => {
    if (!tab) return suggest();
    const t = await chrome.tabs.get(tab).catch(() => null);
    held.set(d.id, { suggest, at: Date.now(), tab, row: { id: d.id, url: d.finalUrl || d.url, name: d.filename.split(/[\\/]/).pop(), mime: d.mime || "", size: d.totalBytes > 0 ? d.totalBytes : d.fileSize > 0 ? d.fileSize : 0, page: t?.url || d.referrer || "", title: t?.title || "" } });
  }).catch(() => suggest());
  return true;                                                             // the browser waits for the name, so nothing lies in his folder yet
});

/** Nobody wanted it: after ten minutes it goes. */
async function dropOld() { for (const [id, h] of held) if (Date.now() - h.at > 600000) await letGo(id); }
async function letGo(id) { const h = held.get(id); held.delete(id); try { await chrome.downloads.cancel(id); } catch { /* over already */ } try { h?.suggest(); } catch { /* the same */ } await chrome.downloads.erase({ id }).catch(() => {}); return true; }

const waitingFor = (tab) => [...held.values()].filter((h) => h.tab === tab).map((h) => h.row);

/** After his yes: kept in the folder Symphony in his downloads, from where the app takes it into the project. */
async function bring({ id }) {
  const h = held.get(id);
  if (!h) throw new Error("nodownload");
  held.delete(id);
  h.suggest({ filename: `Symphony/${h.row.name.replace(/^\.+/, "_") || "download"}`, conflictAction: "uniquify" });
  let full = 0;                                                            // all of it is here, and the browser still does not finish it: it asks him
  for (const end = Date.now() + 110000; Date.now() < end;) {
    await wait(300);
    const [d] = await chrome.downloads.search({ id });
    if (!d) return { state: "gone" };
    if (d.state !== "in_progress") return { state: d.state, error: d.error || "", path: d.filename, size: d.fileSize, danger: d.danger };
    full = d.totalBytes > 0 && d.bytesReceived >= d.totalBytes ? full || Date.now() : 0;
    if (full && Date.now() - full > (["safe", "accepted", undefined].includes(d.danger) ? 20000 : 3000)) return { state: "asks", danger: d.danger, path: d.filename };
  }
  return { state: "slow" };
}
/** Is one that took long, or that the browser asked him about, there now? */
const arrived = async ({ id }) => { const [d] = await chrome.downloads.search({ id }); return d ? { state: d.state, error: d.error || "", path: d.filename, size: d.fileSize, danger: d.danger } : { state: "gone" }; };
