// The page as a picture with numbers on it. They are drawn on the picture here, not on the page: the page does not change and does not notice.
const WIDEST = 1280;

async function numbered(tab, jpeg) {
  const marks = await run(tab, "marks"), [wide] = await run(tab, "inner");
  const image = await createImageBitmap(await (await fetch("data:image/jpeg;base64," + jpeg)).blob());
  const to = Math.min(1, WIDEST / image.width), w = Math.round(image.width * to), h_ = Math.round(image.height * to), size = w / wide;
  const sheet = new OffscreenCanvas(w, h_), pen = sheet.getContext("2d");
  pen.drawImage(image, 0, 0, w, h_);
  pen.font = "bold 12px sans-serif"; pen.textBaseline = "top";
  const put = [];
  for (const m of marks) {
    const [x, y, mw, mh] = m.rect.map((v) => v * size), text = String(m.n), tw = pen.measureText(text).width + 6;
    pen.strokeStyle = "#e11d8f"; pen.lineWidth = 1.5; pen.strokeRect(x, y, mw, mh);
    let tx = Math.max(0, Math.min(x - 2, w - tw)), ty = Math.max(0, y - 9);
    for (let i = 0; i < 4 && put.some(([a, b, c]) => tx < a + c && a < tx + tw && Math.abs(ty - b) < 14); i++) ty += 14;      // one label does not cover another
    put.push([tx, ty, tw]);
    pen.fillStyle = "#e11d8f"; pen.fillRect(tx, ty, tw, 14); pen.fillStyle = "#fff"; pen.fillText(text, tx + 3, ty + 1);
  }
  const bytes = new Uint8Array(await (await sheet.convertToBlob({ type: "image/jpeg", quality: 0.82 })).arrayBuffer());
  let out = ""; for (let i = 0; i < bytes.length; i += 30000) out += String.fromCharCode(...bytes.subarray(i, i + 30000));
  return { data: btoa(out), marks: marks.map((m) => [m.n, m.kind, m.name]) };
}

/** The frames in a page that somebody could read (forms, tables, shops inside a page): which, and then the words of those the app picked. */
async function frames(tab, pick) {
  known(tab);
  const all = ((await chrome.webNavigation.getAllFrames({ tabId: tab })) || []).filter((f) => f.parentFrameId === 0 && f.frameId !== 0 && /^https?:/.test(f.url));
  if (!pick) return all.slice(0, 40).map((f) => [f.frameId, f.url]);
  const out = [];
  for (const f of all.filter((x) => pick.some(([id, url]) => id === x.frameId && url === x.url))) try {
    const target = { tabId: tab, frameIds: [f.frameId] };
    await chrome.scripting.executeScript({ target, files: ["fields.js", "page.js"] });
    const [got] = await chrome.scripting.executeScript({ target, func: () => globalThis.__own.plain() });
    if (got?.result) out.push([f.url, got.result]);
  } catch { /* it went away meanwhile */ }
  return out;
}
