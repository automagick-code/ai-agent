// The tool "sandbox": is there something it can run in, and what is missing (core/box.py).
import { api, h } from "./api.js";

let box = null;
export const forgetBox = () => { box = null; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

/** Under the switches of the sandbox: is there something it can run in? */
export function boxState(redraw, settings) {                // settings: its card with the switches; what it needs stands in the same card (12-27 08:41)
  if (!box) { api("/api/box").then((got) => { box = got; redraw(); }).catch(() => {}); return settings.filter(Boolean).pop(); }
  const again = async () => { box = await api("/api/box?fresh=1"); redraw(); }, act = (what) => async () => { try { box = await api("/api/box", { do: what }); } catch (e) { box = { ...box, said: e.message }; } redraw(); };
  if (box.busy) setTimeout(again, 3000);
  const line = (name, why, more) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, name), h("div", { class: "muted small" }, why || "Ready.")), h("span", { class: "answer-wrap" }, why ? more : ""));
  const card = settings.filter(Boolean).pop();
  card.append(line("Linux, through Docker", box.busy || box.linux, box.tool ? (box.busy ? "" : button("Get the image", act("pull"), "primary")) : h("a", { class: "btn small primary", href: "https://www.docker.com/products/docker-desktop/", target: "_blank", rel: "noopener" }, "Page of Docker Desktop")),
    line("Windows, through Windows Sandbox", box.windows, button("Open Windows' list", act("features"), "primary")), box.said ? h("div", { class: "warn small" }, box.said) : "", h("div", { class: "row" }, button("Look again", again)));
  return card;
}
