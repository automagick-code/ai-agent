// Shared helpers: authenticated fetch, streaming reader, tiny DOM builder.
const token = document.querySelector('meta[name="token"]')?.content || "";

export const $ = (id) => document.getElementById(id);

export async function api(path, body) {
  const opt = { headers: { "X-Token": token } };
  if (body !== undefined) {
    opt.method = "POST";
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

// POST and read a server-sent stream; yields each JSON event.
export async function* sse(path, body, signal) {
  const r = await fetch(path, { method: "POST", signal, body: JSON.stringify(body),
    headers: { "X-Token": token, "Content-Type": "application/json" } });
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.error || `HTTP ${r.status}`);
  }
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      if (chunk.startsWith("data:")) {
        try { yield JSON.parse(chunk.slice(5)); } catch { /* ignore a bad chunk */ }
      }
    }
  }
}

/** The address of something an <img> loads by itself: it can not send the token along. */
export const link = (path) => `${path}&t=${encodeURIComponent(token)}`;

export function beaconClosed() {
  navigator.sendBeacon(`/api/closed?t=${encodeURIComponent(token)}`);
}

// h("div", {class: "x", onclick: fn}, child, "text") -> element. Text is never parsed as HTML.
export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

// The server keeps times in UTC ("2026-12-17T03:14:42Z"). On the page they are yours.
export const local = (iso) => iso ? new Date(iso).toLocaleString([], { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "";

export const fmt = (n) => Number(n).toLocaleString();
