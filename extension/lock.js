// The lock on the line to the app (core/ext_lock.py is the other side). pair.json holds a code that is good once; out of it and two thrown numbers both sides make a secret, which stays in this extension's own storage.
// Every question carries a sign made with it, and an answer without the right sign is thrown away: a program that only sits on the app's address can not give orders here.
const line = { port: 0, secret: "" };
const hex = (bytes) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
const thrown = () => hex(crypto.getRandomValues(new Uint8Array(16)));

async function sign(secret, ...parts) {
  const text = new TextEncoder(), key = await crypto.subtle.importKey("raw", text.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, text.encode(parts.join("\n"))));
}

const send = (path, text, headers = {}) => fetch(`http://127.0.0.1:${line.port}/ext/${path}`, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: text });
const file = () => fetch(chrome.runtime.getURL("pair.json"), { cache: "no-store" }).then((r) => r.json()).catch(() => ({}));

/** With a code in the folder: a new secret. The app proves that it knows the code too, before anything is kept. */
async function pair() {
  const { code, port } = await file();
  if (port) line.port = port;
  if (!code) return false;
  const nonce = thrown(), r = await send("pair", JSON.stringify({ nonce, proof: await sign(code, "pair", nonce) }));
  if (!r.ok) return false;
  const got = await r.json(), secret = await sign(code, "secret", nonce, String(got.nonce));
  if (got.proof !== await sign(secret, "app", nonce)) return false;
  line.secret = secret;
  await chrome.storage.local.set({ secret });
  return true;
}

async function post(path, body, again = true) {
  if (!line.secret) line.secret = (await chrome.storage.local.get("secret")).secret || "";
  if (!line.port) line.port = (await file()).port || 0;
  if (!line.secret && !await pair()) throw new Error("not joined yet");
  const text = JSON.stringify(body), nonce = thrown(), time = String(Date.now());
  const r = await send(path, text, { "X-Ext-Time": time, "X-Ext-Nonce": nonce, "X-Ext-Sign": await sign(line.secret, "ask", `/ext/${path}`, time, nonce, text) });
  if (r.status === 403 && again && await pair()) return post(path, body, false);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const got = await r.text();
  if (r.headers.get("X-App-Sign") !== await sign(line.secret, "answer", nonce, got)) throw new Error("this is not the app");
  return JSON.parse(got);
}
