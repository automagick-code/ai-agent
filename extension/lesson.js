// Learning mode, the part outside of the page: in which tabs it is on, and what he showed goes to the app. It stays on when he goes to another page in that tab, until he presses Done.
const lessons = new Set();
async function teachIn(tab) {
  const target = { tabId: tab };
  await chrome.scripting.executeScript({ target, files: ["fields.js", "page.js", "parts.js", "teach.js"] });
}
chrome.webNavigation.onDOMContentLoaded.addListener((e) => { if (e.frameId === 0 && lessons.has(e.tabId)) teachIn(e.tabId).catch(() => {}); });
chrome.tabs.onRemoved.addListener((tab) => lessons.delete(tab));
chrome.runtime.onMessage.addListener((m, from, back) => {
  if (from.id !== chrome.runtime.id || !m?.taught || !from.tab || from.frameId !== 0 || !lessons.has(from.tab.id)) return;
  if (m.taught === "done") { lessons.delete(from.tab.id); return; }
  let site = ""; try { site = new URL(from.url).hostname; } catch { return; }
  post("taught", { ...m.taught, site }).then(back, () => back(null));
  return true;
});
/** tab: one of the app's, or a new one of his own for this address. */
async function lesson({ tab, url }) {
  if (url) { const made = await chrome.tabs.create({ active: true, url }); lessons.add(made.id); await chrome.windows.update(made.windowId, { focused: true }); return made.id; }
  known(tab); lessons.add(tab); await teachIn(tab);
  await DO.show({ tab });
  return tab;
}
