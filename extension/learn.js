// Only there when he switched on "Also what I type myself": name, e-mail, address ... from forms he fills in by hand go to the app on this PC, so that the model can fill them in for him later. Nothing else he types is looked at.
(() => {
  if (globalThis.__learn) return;
  globalThis.__learn = true;
  const flat = (t) => String(t || "").replace(/\s+/g, " ").trim();
  document.addEventListener("change", (e) => {
    const el = e.composedPath()[0];
    if (!e.isTrusted || !(el instanceof HTMLInputElement || el instanceof HTMLSelectElement) || el.type === "password") return;
    const said = flat([...(el.labels || [])].map((l) => l.innerText).join(" ")) || flat(el.getAttribute("aria-label") || el.placeholder);
    const what = globalThis.__field(el, said), value = flat(el instanceof HTMLSelectElement ? el.selectedOptions[0]?.text : el.value);
    if (what && value && value.length <= 120) chrome.runtime.sendMessage({ learned: { what, value } }).catch(() => {});
  }, true);
})();
