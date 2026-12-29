// A link to a website opens in his usual browser, not in Edge, which only draws this window (web/api_open.py). Also with the middle button.
import { api } from "./api.js";

export function start() {
  const go = (e) => {
    const a = e.target.closest?.("a[href]");
    if (!a || e.defaultPrevented || !/^https?:$/.test(a.protocol) || a.origin === location.origin || e.type === "auxclick" && e.button !== 1) return;
    e.preventDefault();
    api("/api/open", { url: a.href }).catch(() => window.open(a.href, "_blank", "noopener"));
  };
  document.addEventListener("click", go);
  document.addEventListener("auxclick", go);
}
/** The same for a button. */
export const openOut = (url) => api("/api/open", { url }).catch(() => window.open(url, "_blank", "noopener"));
