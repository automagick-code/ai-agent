// What stands BEHIND a page: the data it fetches while it loads, as the developer tools of the browser show it. The same line as for a press of the mouse (chrome.debugger), no port and no second browser.
// Only for a tab the app opened. Headers, cookies and what was sent are never looked at; what comes back is cleaned of keys in the app (core/behind.py).
const DATALIKE = /json|graphql/i, DATAMOST = 4_000_000, DATAONE = 1_500_000;

async function overhear(tab) {
  if (known(tab).his) throw new Error("his tab");
  const url = (await chrome.tabs.get(tab)).url, rows = new Map(), bodies = [];
  let all = 0;
  const hear = (from, method, p) => {
    if (from.tabId !== tab || from.sessionId) return;
    if (method === "Network.responseReceived" && ["XHR", "Fetch"].includes(p.type) && DATALIKE.test(p.response.mimeType || "")) rows.set(p.requestId, { url: p.response.url, status: p.response.status, text: "" });
    const row = method === "Network.loadingFinished" && rows.get(p.requestId);
    if (row) bodies.push(say(tab, "Network.getResponseBody", { requestId: p.requestId }).then((got) => {
      const text = got.base64Encoded ? "" : String(got.body || "");
      if (all >= DATAMOST || !text) return;
      row.cut = text.length > DATAONE; row.text = text.slice(0, DATAONE); all += row.text.length;
    }).catch(() => {}));
  };
  await attach(tab);
  chrome.debugger.onEvent.addListener(hear);
  try {
    await say(tab, "Page.enable");
    await say(tab, "Network.enable", { maxTotalBufferSize: 30_000_000, maxResourceBufferSize: 6_000_000 });
    if (url.includes("#")) { await chrome.tabs.update(tab, { url: "about:blank" }); await wait(200); }      // else only the place on the page changes
    await chrome.tabs.update(tab, { url });                                // asked for anew like an address that is typed, never a form sent twice
    await settle(tab, 15000, 6000);
    await Promise.race([Promise.all(bodies), wait(4000)]);
  } finally {
    chrome.debugger.onEvent.removeListener(hear);
    await say(tab, "Network.disable").catch(() => {});
    await chrome.debugger.detach({ tabId: tab }).catch(() => {});
  }
  return { rows: [...rows.values()].filter((r) => r.text).slice(0, 60), inside: await run(tab, "data") || [], ...(await state(tab)) };
}
