// LEARNING MODE: a small box on the page. He points at something, sees everything that is built the same way get a frame, and says what it is. Runs only after he or the model began it (core/site_parts.py), in a world the page can not reach; only his real clicks count.
(() => {
if (globalThis.__teach) { globalThis.__teach.show(); return; }
const own = globalThis.__own, host = document.createElement("symphony-teach"), root = host.attachShadow({ mode: "closed" });
host.style.cssText = "all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483647";
const make = (tag, props = {}, ...kids) => { const el = Object.assign(document.createElement(tag), props); el.append(...kids); return el; };
root.append(make("style", { textContent: `
  .box{position:fixed;right:16px;bottom:16px;width:330px;pointer-events:auto;background:#17181c;color:#eee;font:14px/1.45 system-ui,sans-serif;border:1px solid #3a3c45;border-radius:10px;padding:14px;box-shadow:0 6px 30px #000a}
  .box.left{right:auto;left:16px} b{font-size:15px} p{margin:6px 0;color:#bbb;overflow-wrap:anywhere} label{display:block;margin:8px 0 2px}
  input{width:100%;box-sizing:border-box;background:#0f1013;color:#eee;border:1px solid #3a3c45;border-radius:6px;padding:7px;font:inherit}
  .row{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px} button{background:#2a2c34;color:#eee;border:1px solid #3a3c45;border-radius:6px;padding:6px 10px;font:inherit;cursor:pointer} button.main{background:#34d399;color:#06281c;border-color:#34d399;font-weight:600} button:disabled{opacity:.45;cursor:default}
  .f{position:fixed;box-sizing:border-box;border:2px solid #34d399;border-radius:5px;background:#34d39918} .f.this{border-color:#e11d8f;background:#e11d8f22}` }));
const frames = make("div"), head = make("b", { textContent: "Show me what is what" }), text = make("p"), name = make("input", { placeholder: "thread, price, next page ..." }), does = make("input", { placeholder: "Click it to read the whole thread (can stay empty)" });
const form = make("div", {}, make("label", { textContent: "What is this?" }), name, make("label", { textContent: "What does it do?" }), does);
const b = (label, go, main) => { const el = make("button", { textContent: label, className: main ? "main" : "" }); el.addEventListener("click", (e) => { if (e.isTrusted) go(); }); return el; };
const save = b("Save", keep, true), bigger = b("Bigger", () => take(at?.parentElement, true)), smaller = b("Smaller", () => take(trail.pop())), other = b("Pick another", () => take(null));
const use = b("Use the page", () => { on = !on; take(null); }), side = b("\u21c4", () => box.classList.toggle("left")), done = b("Done", end);
const box = make("div", { className: "box" }, head, text, form, make("div", { className: "row" }, save, bigger, smaller, other), make("div", { className: "row" }, use, side, done));
root.append(frames, box); document.documentElement.append(host);
let on = true, at = null, trail = [], over = null, like = [], said = "";

function draw() {
  const list = at ? like : over ? [over] : [];
  frames.replaceChildren(...list.slice(0, 120).map((el) => { const r = el.getBoundingClientRect(), f = make("div", { className: el === (at || over) ? "f this" : "f" }); f.style.cssText = `left:${r.x}px;top:${r.y}px;width:${r.width}px;height:${r.height}px`; return f; }));
}
function words() {
  form.style.display = at ? "" : "none";
  for (const x of [save, bigger, smaller, other]) x.style.display = at ? "" : "none";
  save.disabled = !name.value.trim(); smaller.disabled = !trail.length; use.textContent = on ? "Use the page" : "Point again";
  text.textContent = at ? (like.length > 1 ? `${like.length} on this page are built like this. ` : "Only this one. ") + "Not the right size: Bigger or Smaller." : said || (on ? "Click on a thing on the page: a whole thread, a title, a price, a button. Nothing gets pressed while you point." : "The page works as usual now. Go where you want, then press \"Point again\".");
}
function take(el, up) {
  if (up && (!el || el === document.body || el === document.documentElement)) return;
  if (up) trail.push(at); else if (!el) trail = [];
  at = el || null; over = null; said = "";
  like = at ? own.alike(at) : []; if (at && !like.includes(at)) like = [at];
  words(); draw(); if (at) name.focus();
}
async function keep() {
  const p = own.pattern(at), part = { name: name.value.trim(), does: does.value.trim(), way: p?.way || [], example: p?.example || "" };
  if (!part.name || !part.way.length) return;
  save.disabled = true;
  const got = await chrome.runtime.sendMessage({ taught: part }).catch(() => null);
  if (!got?.ok) { text.textContent = got?.why || "It could not be saved. Is Symphony running?"; save.disabled = false; return; }
  const n = like.length; name.value = does.value = ""; take(null); said = `Saved: ${part.name}${n > 1 ? `, ${n} of them here` : ""}. Click on the next thing, or press Done.`; words();
}
function end() { off.abort(); host.remove(); delete globalThis.__teach; chrome.runtime.sendMessage({ taught: "done" }).catch(() => {}); }
const off = new AbortController(), listen = (what, go) => window.addEventListener(what, go, { capture: true, signal: off.signal });
const mine = (e) => e.composedPath().includes(host);
const under = (e) => { let el = document.elementFromPoint(e.clientX, e.clientY); while (el?.shadowRoot) { const in_ = el.shadowRoot.elementFromPoint(e.clientX, e.clientY); if (!in_ || in_ === el) break; el = in_; } return el; };
listen("mousemove", (e) => { if (on && !at && !mine(e)) { over = under(e); draw(); } });
for (const what of ["pointerdown", "mousedown", "pointerup", "mouseup", "click", "auxclick", "dblclick"]) listen(what, (e) => {
  if (!on || mine(e)) return;
  e.preventDefault(); e.stopImmediatePropagation();                        // nothing on the page is pressed while he points
  if (what === "click" && e.isTrusted) { trail = []; take(under(e)); }
});
listen("keydown", (e) => { if (e.key === "Escape" && at) { take(null); e.stopImmediatePropagation(); } });
box.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.isTrusted && e.target.localName === "input" && !save.disabled && at) keep(); });
for (const what of ["keydown", "keyup", "keypress", "input"]) host.addEventListener(what, (e) => e.stopPropagation());      // what he types here is no shortcut of the page
listen("scroll", draw); listen("resize", draw);
name.addEventListener("input", words);
globalThis.__teach = { show: () => { on = true; take(null); } };
words();
})();
