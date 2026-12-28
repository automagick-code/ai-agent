// The phone's side of core/reach/page_sign.py: pairing, and every call signed. The key can be used here but not read out, not even by this page.
const enc = new TextEncoder(), hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
const random = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));
const key_ = (text) => crypto.subtle.importKey("raw", enc.encode(text), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
const mac = async (key, ...parts) => hex(await crypto.subtle.sign("HMAC", key, enc.encode(parts.join("\n"))));

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el[k] = v; else if (k === "class") el.className = v; else if (k in el && typeof v === "boolean") el[k] = v; else el.setAttribute(k, v);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== ""));
  return el;
}

// ---------- the key, kept in the browser ----------
const db = () => new Promise((done, no) => { const r = indexedDB.open("symphony", 1); r.onupgradeneeded = () => r.result.createObjectStore("kept"); r.onsuccess = () => done(r.result); r.onerror = () => no(r.error); });
async function kept(mode, what) { const d = await db(); return new Promise((done, no) => { const t = d.transaction("kept", mode), r = what(t.objectStore("kept")); t.oncomplete = () => { d.close(); done(r?.result); }; t.onerror = () => { d.close(); no(t.error); }; }); }
let me = null, word = "";
export const paired = async () => (me ??= (await kept("readonly", (s) => s.get("me")).catch(() => null)) || null);
export async function forget() { me = null; await kept("readwrite", (s) => s.delete("me")).catch(() => {}); }

/** code: what the PC shows. It is never sent: only a proof that it is known here. */
export async function pair(code) {
  const say = code.toUpperCase().replace(/[^A-Z0-9]/g, ""), nonce = random(16), first = await key_(say);
  const got = await plain("POST", "/pair", { nonce, proof: await mac(first, "pair", nonce) });
  const key = await key_(await mac(first, "key", nonce, got.nonce));
  if (await mac(key, "hello", nonce) !== got.proof) throw new Error("That was not your PC. Nothing was kept.");
  me = { id: got.id, key };
  await kept("readwrite", (s) => s.put(me, "me"));
}

export class Fault extends Error { constructor(text, status) { super(text); this.status = status; } }
async function answer(r) {
  if (r.headers.get("Content-Type")?.startsWith("application/octet-stream")) return r.blob();
  const got = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Fault(got.error || `The PC said ${r.status}.`, r.status), { word: got.word });
  return got;
}
const send = async (method, path, body, heads = {}) => { let r; try { r = await fetch(path, { method, body, headers: heads, cache: "no-store" }); } catch { throw new Fault("The PC can not be reached. Is it on, and is Tailscale on here and there?", 0); } return answer(r); };
const plain = (method, path, body) => send(method, path, body === undefined ? undefined : JSON.stringify(body));

/** One signed call. body: an object, or the bytes of a picture. */
export async function call(method, path, body, again = true) {
  const who = await paired();
  if (!who) throw new Fault("Not paired.", 401);
  word ||= (await plain("GET", "/hello")).word;
  const bytes = method !== "POST" ? new Uint8Array() : body instanceof ArrayBuffer ? new Uint8Array(body) : enc.encode(JSON.stringify(body || {})), count = random(12);
  const sum = hex(await crypto.subtle.digest("SHA-256", bytes)), sign = await mac(who.key, method, path, word, count, sum);
  try { return await send(method, path, method === "POST" ? bytes : undefined, { "X-Phone": who.id, "X-Count": count, "X-Word": word, "X-Sign": sign }); } catch (e) {
    if (e.status === 409 && e.word && again) { word = e.word; return call(method, path, body, false); }      // Symphony was started anew
    if (e.status === 401) await forget();
    throw e;
  }
}
export const get = (path) => call("GET", path);
export const post = (path, body) => call("POST", path, body);
