// Only on the websites he keeps a password for in the app (page Passwords): a small key stands in the password box. Nothing happens until HE clicks it; then the app fills in the login it keeps for exactly this website.
(() => {
  if (globalThis.__fill || window !== top) return;
  globalThis.__fill = true;
  const marks = new Map(), seen = (el) => { const r = el.getBoundingClientRect(); return r.width > 60 && r.height > 14 && getComputedStyle(el).visibility !== "hidden"; };
  const put = (el, text) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, text); el.dispatchEvent(new InputEvent("input", { bubbles: true, composed: true, inputType: "insertText" })); el.dispatchEvent(new Event("change", { bubbles: true })); };
  /** The box for the name: the last text box before the password. */
  const nameBox = (pass) => [...(pass.form || document).querySelectorAll("input")].filter((f) => ["text", "email", "tel", ""].includes(f.type) && seen(f) && f.compareDocumentPosition(pass) & Node.DOCUMENT_POSITION_FOLLOWING).pop();
  const fill = (pass, login) => { const name = nameBox(pass); if (name && login.user) put(name, login.user); put(pass, login.text); };
  function mark(pass) {
    const host = document.createElement("div"), root = host.attachShadow({ mode: "closed" }), b = document.createElement("button"), list = document.createElement("div");
    host.style.cssText = "position:absolute;z-index:2147483647;width:0;height:0";
    b.type = "button"; b.textContent = "\u{1F511}"; b.title = "Symphony: fill in the login you keep for this website";
    b.style.cssText = "position:absolute;width:22px;height:22px;padding:0;border:0;border-radius:6px;background:#2a1c10;color:#fff;font-size:12px;line-height:22px;cursor:pointer";
    list.style.cssText = "position:absolute;top:26px;right:-22px;background:#171b22;border:1px solid #444;border-radius:8px;overflow:hidden;font:13px sans-serif";
    b.onclick = async (e) => {
      if (!e.isTrusted) return;                                            // only his own click, not one the page makes
      e.preventDefault(); e.stopPropagation(); list.replaceChildren();
      const got = await chrome.runtime.sendMessage({ login: true }).catch(() => null), rows = got?.logins || [];
      if (rows.length === 1) return fill(pass, rows[0]);
      list.append(...(rows.length ? rows.map((r) => { const x = document.createElement("button"); x.type = "button"; x.textContent = r.user || "without a name"; x.style.cssText = "display:block;padding:6px 12px;background:none;border:0;color:#eee;cursor:pointer;white-space:nowrap"; x.onclick = (c) => { if (c.isTrusted) { fill(pass, r); list.replaceChildren(); } }; return x; })
        : [Object.assign(document.createElement("div"), { textContent: "Symphony does not answer. Is it running?", style: "padding:6px 12px;color:#eee;white-space:nowrap" })]));
    };
    root.append(b, list); document.documentElement.append(host); marks.set(pass, host); place(pass);
  }
  function place(pass) { const host = marks.get(pass), r = pass.getBoundingClientRect(); host.style.display = pass.isConnected && seen(pass) ? "" : "none"; host.style.left = `${r.right + scrollX - 28}px`; host.style.top = `${r.top + scrollY + (r.height - 22) / 2}px`; }
  const look = () => { for (const p of document.querySelectorAll("input[type=password]")) if (!marks.has(p) && seen(p)) mark(p); for (const [p, host] of marks) if (p.isConnected) place(p); else { host.remove(); marks.delete(p); } };
  look(); setInterval(look, 800); addEventListener("scroll", look, { passive: true, capture: true }); addEventListener("resize", look);
})();
