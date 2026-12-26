// Tools page, tab "Browser": the switch, how the extension gets into his browser, his one list of websites, and his details for forms.
import { api, h } from "./api.js";

let st = null, fresh = { name: "", what: "use" };
export const forgetBrowser = () => { st = null; };
const WHAT = [["use", "may work there"], ["login", "may work there and sign in"], ["never", "never"]];

/** settings: the rows of the switch, drawn by tools.js like every other setting. */
export function browserTab(redraw, tell, settings) {
  const top = [h("p", { class: "muted small" }, "The model works in the browser you use every day, in tabs of its own (the green group \"Agent\"), with your logins and extensions. You can watch. For a new website it asks in the chat, or you just tell it there; this page is only to look and to change your mind."), h("div", { class: "perm-card" }, settings)];
  const load = () => api("/api/browser").then((d) => { st = d; redraw(); }).catch((e) => tell(e.message, true));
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
  const sites = st.sites.flatMap((c) => c.sites.map((s) => h("div", { class: "mem-row small" }, h("span", {}, h("b", {}, s.startsWith("login ") ? `${s.slice(6)}, signing in` : s), "  in: " + c.title),
    h("button", { class: "link", type: "button", title: "Take the yes back", onclick: () => send({ site: { chat: c.chat, name: s } }) }, "✕"))));
  const boxes = st.details.map((d) => [d.id, h("input", { value: d.value, "aria-label": d.label, placeholder: d.label, autocomplete: "off" })]);
  return [...top, line,
    h("h3", {}, "Your list"), h("p", { class: "muted small" }, "It counts for every chat. For a website that is not here it asks you in the chat."),
    h("div", { class: "perm-card" }, rules.length ? rules : h("div", { class: "muted small" }, "Empty. You may want to put your bank here as \"never\"."),
      h("div", { class: "row", style: "flex-wrap:wrap" }, name, pick(fresh.what, (what) => { fresh.what = what; }), button("Add", async () => { if (await send({ rule: fresh })) { fresh = { name: "", what: "use" }; redraw(); } }, true))),
    sites.length ? h("details", {}, h("summary", { class: "small" }, `What you said yes to in single chats (${sites.length})`), h("div", { class: "perm-card" }, sites)) : "",
    h("details", { class: "perm-card" }, h("summary", {}, "Your details for forms (name, e-mail, address)"), h("p", { class: "muted small" }, "Filled into forms on websites you said yes to. The model can read them there. No card or identity numbers."),
      h("div", { class: "row", style: "flex-wrap:wrap" }, boxes.map(([, box]) => box)), h("div", { class: "row" }, button("Keep them", () => send({ details: Object.fromEntries(boxes.map(([id, box]) => [id, box.value])) }), true)))];
}
