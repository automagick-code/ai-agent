// Is he signed in here? Yes when the page offers to sign out, or when a password was sent. Only this yes goes out, never a word of the page and never what stands in a box.
(() => {
  if (globalThis.__signed || window !== top) return;
  globalThis.__signed = true;
  const OUT = /(?:^|[^a-z])(?:log|sign)[-_ ]?(?:out|off)(?:[^a-z]|$)|(?:log|sign)out/i, WORDS = /^\s*(?:log|sign)[ -]?(?:out|off)\s*$|^\s*(?:abmelden|ausloggen|se d\u00e9connecter|cerrar sesi\u00f3n)\s*$/i;
  let said = false;
  const say = () => { if (!said) { said = true; chrome.runtime.sendMessage({ signed: true }).catch(() => {}); } };
  const look = () => { if (said) return; for (const el of document.querySelectorAll("a[href], form[action], button, [role=menuitem]")) if (OUT.test((el.getAttribute("href") || el.getAttribute("action") || "").split("?")[0]) || (el.textContent || "").length < 40 && WORDS.test(el.textContent)) return say(); };
  const typed = () => [...document.querySelectorAll("input[type=password]")].some((x) => x.value);
  addEventListener("submit", () => { if (typed()) say(); }, true);
  addEventListener("keydown", (e) => { if (e.isTrusted && e.key === "Enter" && e.target?.type === "password" && e.target.value) say(); }, true);
  addEventListener("click", (e) => { if (e.isTrusted && e.target.closest?.("button, input[type=submit], [role=button]") && typed()) say(); }, true);
  look(); for (const ms of [2000, 6000, 15000]) setTimeout(look, ms);
})();
