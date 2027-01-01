// What stands BEHIND a page: the data it fetches, as the developer tools of the browser show it. The same line as for a press of the mouse (chrome.debugger), no port and no second browser.
// It listens while the page loads and while a button is pressed (his word 12-31 20:07: on every page), so nothing is loaded twice. Headers, cookies and what was sent are never looked at; what comes back is cleaned of keys in the app (core/behind.py).
const DATALIKE = /json|graphql/i, DATAMOST = 3_000_000, DATAONE = 1_500_000;

/** Begins to listen in a tab the app is attached to. Gives a function that ends it and brings what was heard. */
async function listenIn(tab) {
  const rows = new Map(), bodies = [];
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
  chrome.debugger.onEvent.addListener(hear);
  await say(tab, "Network.enable", { maxTotalBufferSize: 30_000_000, maxResourceBufferSize: 6_000_000 }).catch(() => {});
  return async () => {
    await Promise.race([Promise.all(bodies), wait(3000)]);
    chrome.debugger.onEvent.removeListener(hear);
    await say(tab, "Network.disable").catch(() => {});
    return [...rows.values()].filter((r) => r.text).slice(0, 60);
  };
}
/** go(): what makes the page load. Is the line taken (F12 is open), the page loads all the same, and "deaf" says why nothing was heard. */
async function heard(tab, go) {
  let end = null, deaf = "";
  try { await attach(tab); await say(tab, "Page.enable"); end = await listenIn(tab); } catch (e) { deaf = String(e?.message || e).slice(0, 200); }
  try { await go(); } finally {
    if (end) { const rows = await end().catch(() => []); await chrome.debugger.detach({ tabId: tab }).catch(() => {}); return { rows, inside: tabs.has(tab) ? await run(tab, "data").catch(() => []) || [] : [], deaf }; }
  }
  return { rows: [], inside: await run(tab, "data").catch(() => []) || [], deaf };
}

/** Asked for by itself: the page is loaded anew while it listens. */
async function overhear(tab) {
  if (known(tab).his) throw new Error("his tab");
  const url = (await chrome.tabs.get(tab)).url;
  if (url.includes("#")) { await chrome.tabs.update(tab, { url: "about:blank" }); await wait(200); }        // else only the place on the page changes
  const got = await heard(tab, async () => { await chrome.tabs.update(tab, { url }); await settle(tab, 15000, 6000); });      // like an address that is typed, never a form sent twice
  if (got.deaf) throw new Error(got.deaf);
  return { ...got, ...(await state(tab)) };
}
