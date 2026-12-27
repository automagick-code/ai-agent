// Page "Your browser": the switch, how the extension gets into his browser, his one list of websites, and what is remembered for forms.
import { api, h } from "./api.js";

let st = null, fresh = { name: "", what: "use" };
export const forgetBrowser = () => { st = null; };
const WHAT = [["use", "may work there"], ["login", "may work there and sign in"], ["never", "never"]];

/** settings: the rows of the switch, drawn by tools.js like every other setting. */
export function browserTab(redraw, tell, settings, forms) {
  const top = [h("p", { class: "muted small" }, "The model works in the browser you use every day, in tabs of its own (the green group \"Agent\"), with your logins and extensions. You can watch. For a new website it asks in the chat, or you just tell it there; this page is only to look and to change your mind."), ...settings];
  const load = () => api("/api/browser").then((d) => { st = d; redraw(); if (!d.there) return api("/api/browser", { connect: true }); }).catch((e) => tell(e.message, true));
  if (!st) { load(); return [...top, h("p", { class: "muted small" }, "Loading…")]; }
  const send = async (body) => { try { st = await api("/api/browser", body); if (st.said) tell(st.said); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  const button = (label, onclick, first) => h("button", { type: "button", class: "btn small" + (first ? " primary" : ""), onclick }, label);
  const pick = (value, onchange, more = []) => h("select", { "aria-label": "What the model may do there", onchange: (e) => onchange(e.target.value) }, [...WHAT, ...more].map(([id, text]) => h("option", { value: id, selected: id === value }, text)));
  const line = st.there ? h("p", { class: "small" }, `● Connected to ${st.browser || "your browser"}.`) : h("div", { class: "perm-card" }, h("b", {}, "Put the extension into your browser (once)"),
    h("ol", { class: "small" }, h("li", {}, "In your browser open the page with your extensions: menu, Extensions, Manage extensions."), h("li", {}, "Switch on \"Developer mode\" (top right)."), h("li", {}, "Press \"Load unpacked\" and pick this folder: ", h("code", {}, st.folder))),
    h("div", { class: "row" }, button("Copy the folder's name", () => navigator.clipboard.writeText(st.folder).then(() => tell("Copied.")), true), button("Look again", load)),
    h("p", { class: "muted small" }, "It works in Chrome, Edge and Brave. The browser warns that it can read websites: it only talks to this app on this PC, and the app only lets the model onto websites you said yes to. Was it connected before? Then your browser is just closed."));
  const name = h("input", { value: fresh.name, "aria-label": "Website", placeholder: "Website, such as example.com", autocomplete: "off", oninput: (e) => { fresh.name = e.target.value; } });
  const rules = st.rules.map((r) => h("div", { class: "mem-row small" }, h("b", {}, r.name), pick(r.what, (what) => send({ rule: { name: r.name, what } }), [["", "take off the list"]])));
  return [...top, line,
    h("h3", {}, "Your list"), h("p", { class: "muted small" }, "One list for the whole app. For a website that is not here it asks you in the chat; your yes puts it here."),
    h("div", { class: "perm-card" }, rules.length ? rules : h("div", { class: "muted small" }, "Empty. You may want to put your bank here as \"never\"."),
      h("div", { class: "row", style: "flex-wrap:wrap" }, name, pick(fresh.what, (what) => { fresh.what = what; }), button("Add", async () => { if (await send({ rule: fresh })) { fresh = { name: "", what: "use" }; redraw(); } }, true))),
    ...forms,
    st.known.length ? h("div", { class: "perm-card" }, h("div", { class: "row" }, h("b", {}, "What it remembers"), button("Forget all", () => confirm("Forget everything that is kept for forms?") && send({ forget: "all" }))),
      st.known.map((k) => h("div", { class: "mem-row small" }, h("span", {}, h("b", {}, k.label + ": "), k.value, k.sites.length ? h("span", { class: "muted" }, "  " + k.sites.slice(-3).join(", ")) : ""),
        h("button", { type: "button", class: "link", title: "Forget this one", "aria-label": `Forget ${k.value}`, onclick: () => send({ forget: { what: k.what, value: k.value } }) }, "\u2715")))) : "",
    st.list ? h("div", { class: "row" }, h("span", { class: "muted small" }, "The browser's own list: " + st.list), button("Look again now", () => send({ look: true }))) : ""];
}
