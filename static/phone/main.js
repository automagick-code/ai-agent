// The page on the phone (core/reach/way_page.py). Paired: the chat. Not yet: the code.
import { h, pair, paired } from "./api.js";
import { begin, stop } from "./talk.js";

const app = document.getElementById("app");

export async function show() {
  if (await paired()) return begin(app, show);
  stop();
  const box = h("input", { id: "code", autocomplete: "off", autocapitalize: "characters", spellcheck: "false", inputmode: "text", placeholder: "Code", "aria-label": "Code from the PC" }), said = h("p", { class: "bad", role: "alert" });
  const go = async (code) => {
    if (!code.trim()) return;
    button.disabled = true; said.textContent = "";
    try { await pair(code); history.replaceState(null, "", "/"); await show(); } catch (e) { said.textContent = e.message; button.disabled = false; }
  };
  const button = h("button", { class: "main" }, "Pair this phone");
  app.replaceChildren(h("form", { class: "pair", onsubmit: (e) => { e.preventDefault(); go(box.value); } }, h("img", { src: "/icon-192.png", alt: "", width: "72", height: "72" }), h("h1", {}, "Symphony"),
    h("p", {}, "On your PC: Security, Trusted connections, Phone page, \"Make the code\". Point the camera at the picture, or type the code here."), box, button, said));
  const code = decodeURIComponent(location.hash.slice(1));
  if (code) { history.replaceState(null, "", "/"); box.value = code; go(code); } else box.focus();
}
show();
