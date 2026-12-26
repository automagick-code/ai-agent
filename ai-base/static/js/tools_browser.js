// Tools page, tab "Browser": the switch, the kept passwords (names only, web/api_browser.py never sends one back) and the websites he said yes to.
import { api, h } from "./api.js";

let st = null;
const draft = { name: "", site: "", user: "", tick: true };          // never the password
export const forgetBrowser = () => { st = null; };

/** settings: the rows of the switch, drawn by tools.js like every other setting. */
export function browserTab(redraw, tell, settings) {
  const top = [h("p", { class: "muted small" }, "A browser window only for the model, with nothing of yours in it: no logins, no cards, no history. You see it while it works. Your own browser is never touched. You give permissions in the chat; here you see them and take them back."), h("div", { class: "perm-card" }, settings)];
  if (!st) {
    api("/api/browser").then((d) => { st = d; redraw(); }).catch((e) => tell(e.message, true));
    return [...top, h("p", { class: "muted small" }, "Loading…")];
  }
  const send = async (body) => {
    try { st = await api("/api/browser", body); tell(st.said || ""); return true; } catch (e) { tell(e.message, true); return false; }
  };
  const link = (text, onclick) => h("button", { type: "button", class: "link", onclick }, text);
  const one = (r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), h("div", { class: "muted small" }, `only on ${r.host}${r.user ? ` · user name ${r.user}` : ""} · added by ${r.by}`)),
    h("div", { class: "row" }, h("label", { class: "small" }, h("input", { type: "checkbox", checked: r.tick, onchange: (e) => send({ tick: { id: r.id, on: e.target.checked } }) }), " the app may type it for the model"),
      link("Remove", () => confirm(`Remove the password "${r.name}"? It cannot be brought back.` + (r.by === "the app" ? " The app made it, so nobody else knows it." : "")) && send({ remove: r.id }))));
  const sites = st.sites.flatMap((c) => c.sites.map((s) => h("div", { class: "mem-row small" }, h("span", {}, h("b", {}, s), "  in: " + c.title), h("button", { class: "link", type: "button", title: "Take the yes back", onclick: () => send({ site: { chat: c.chat, name: s } }) }, "✕"))));
  const site = h("input", { "aria-label": "Website to open", placeholder: "Website, such as example.com (may stay empty)", autocomplete: "off", style: "flex:1" });
  const hand = h("div", { class: "perm-card" }, h("b", {}, "Work in it yourself"), h("p", { class: "muted small" }, "Make an account or sign in there by hand, also when the website checks for humans. It stays signed in. When you send off a password, the app asks whether to keep the login for the agent. Meanwhile the model does nothing there. You can also say in the chat: open your browser at example.com."),
    h("div", { class: "row" }, site, h("button", { type: "button", class: "btn small primary", onclick: () => send({ hand: site.value.trim() }) }, "Open the agent's browser")));
  const ticked = st.rows.filter((r) => r.tick), resting = st.rows.filter((r) => !r.tick);
  return [...top,
    st.found ? h("p", { class: "muted small" }, `It uses the ${st.found} on this PC. `, st.open ? link("Close its window", () => send({ close: true })) : "") : h("p", { class: "warn small" }, "No Chrome, Edge or Brave was found on this PC, so it cannot work."),
    hand,
    st.wrong ? h("p", { class: "warn small" }, st.wrong) : "",
    h("h3", {}, "Passwords it may use"),
    h("p", { class: "muted small" }, "Locked by Windows, only for you on this PC. The model never sees a password, only its name. The app types it, and only on the website it belongs to. Without the tick it stays locked. "
      + "Nobody can read it here again, not even you: a password the app made you change with \"forgot password\" on the website."),
    h("div", { class: "perm-card" }, ticked.length || !resting.length ? (ticked.map(one).concat(ticked.length ? [] : [h("div", { class: "muted small" }, "None yet.")])) : h("div", { class: "muted small" }, "None has a tick yet. The model asks you in the chat when it needs one."),
      resting.length ? h("details", { open: resting.length < 6 }, h("summary", { class: "small" }, `Without a tick (${resting.length})`), resting.map(one)) : ""), addBox(send), detailsBox(send), importBox(send),
    h("h3", {}, "Websites you said yes to"), h("div", { class: "perm-card" }, sites.length ? sites : h("div", { class: "muted small" }, "None yet. The model asks in the chat; a yes counts for that chat.")),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: () => confirm("Log the agent's browser out everywhere and empty it? The kept passwords stay.") && send({ forget: true }) }, "Empty the agent's browser"))];
}

/** From his browser: only a file he exported himself. */
function importBox(send) {
  const button = (label, body, first) => h("button", { type: "button", class: "btn small" + (first ? " primary" : ""), onclick: () => send(body) }, label);
  return h("details", { class: "perm-card", open: Boolean(st.csv) }, h("summary", {}, "Extra: take over many passwords from your own browser with a file"),
    h("p", { class: "muted small" }, "In Chrome, Edge, Brave or Firefox open the password settings and choose \"Export passwords\". Then pick that .csv file here. They all come in without a tick."),
    h("div", { class: "row" }, button("Pick the file…", { import: true }, true)),
    st.csv ? h("div", { class: "warn small" }, `${st.csv} still lies on your PC. Anybody who opens it can read every password in it. `, button("Delete that file for good", { delete_csv: true })) : "");
}

function detailsBox(send) {
  const boxes = st.details.map((d) => [d.id, h("input", { value: d.value, "aria-label": d.label, placeholder: d.label, autocomplete: "off" })]);
  return h("details", { class: "perm-card" }, h("summary", {}, "Your details for forms (name, e-mail, address)"), h("p", { class: "muted small" }, "The app fills them into forms on websites you said yes to. The model can read them there. No card or identity numbers."),
    h("div", { class: "row", style: "flex-wrap:wrap" }, boxes.map(([, box]) => box)), h("div", { class: "row" }, h("button", { type: "button", class: "btn small primary", onclick: () => send({ details: Object.fromEntries(boxes.map(([id, box]) => [id, box.value])) }) }, "Keep them")));
}

function addBox(send) {
  const input = (key, label, placeholder) => h("input", { value: draft[key], "aria-label": label, placeholder, autocomplete: "off", oninput: (e) => { draft[key] = e.target.value; } });
  const secret = h("input", { type: "password", "aria-label": "Password", placeholder: "Password", autocomplete: "new-password" });
  const add = async () => {
    const password = secret.value;
    secret.value = "";
    if (await send({ add: { ...draft, password } })) Object.assign(draft, { name: "", site: "", user: "" });
  };
  return h("div", { class: "perm-card" }, h("b", {}, "Add a login"), h("div", { class: "row" }, input("name", "Name", "Name, such as: my forum"), input("site", "Website", "Website of the login page"), input("user", "User name", "User name (may be empty)"), secret),
    h("div", { class: "row" }, h("label", { class: "small" }, h("input", { type: "checkbox", checked: draft.tick, onchange: (e) => { draft.tick = e.target.checked; } }), " the app may type it for the model"), h("button", { type: "button", class: "btn small primary", onclick: add }, "Keep it")));
}
