// THE MANUAL (his word 12-30 21:10): all pages in one window with a search, like a man page; the ? on a page of the settings opens it at the right place. The texts: help/*.md, the list of settings: core/help_pages.py.
import { api, h } from "./api.js";
import { render } from "./md.js";

const ALL = "all-settings";
let data = null;
const text = (p) => `${p.title}\n${p.text}`.toLowerCase();

/** opens: the name of a page of the settings, "chat", or the id of a page of the help. */
export async function open(opens = "") {
  try { data = await api("/api/help"); } catch (e) { return alert(e.message); }
  document.querySelector("dialog.help")?.close();
  const list = h("nav", { class: "help-list", "aria-label": "Pages of the help" }), body = h("article", { class: "help-text md", tabindex: "0" });
  const find = h("input", { type: "search", class: "chat-find", placeholder: "Search the help", "aria-label": "Search the help and all settings" });
  const box = h("dialog", { class: "dialog storage-window help", "aria-label": "Help" }, h("div", { class: "row window-head" }, h("h1", {}, "Help"), find, h("button", { type: "button", class: "btn small", onclick: () => box.close() }, "Close")), h("div", { class: "help-body" }, list, body));
  let at = data.pages.find((p) => p.opens === opens || p.id === opens)?.id;
  const known = Boolean(at) || !opens || opens === ALL;
  at ||= opens === ALL || !known ? ALL : data.pages[0].id;
  const words = () => find.value.toLowerCase().split(/\s+/).filter(Boolean), hit = (t) => words().every((w) => t.includes(w));
  const rows = () => data.settings.filter((s) => hit(`${s.group} ${s.label} ${s.help}`.toLowerCase()));
  const settings = () => {
    const found = rows(), groups = [...new Set(found.map((s) => s.group))];
    return [h("h2", {}, "All settings"), h("p", { class: "muted" }, `Made by Symphony itself, so it is always right. ${data.settings.filter((s) => s.changed).length} of ${data.settings.length} are not as usual here; they are marked.`),
      groups.flatMap((g) => [h("h3", {}, g), h("dl", { class: "help-settings" }, found.filter((s) => s.group === g).flatMap((s) => [h("dt", { class: s.changed ? "changed" : "" }, h("b", {}, s.label), h("span", {}, ` ${s.now}`), s.changed ? h("span", { class: "muted" }, ` (usual: ${s.usual})`) : ""), h("dd", {}, s.help)]))])];
  };
  const draw = () => {
    const pages = data.pages.filter((p) => hit(text(p)));
    if (words().length && at !== ALL && !pages.some((p) => p.id === at)) at = pages[0]?.id || ALL;
    list.replaceChildren(...[...pages, { id: ALL, title: `All settings${words().length ? ` (${rows().length})` : ""}` }].map((p) => h("button", { type: "button", class: "nav-item" + (p.id === at ? " active" : ""), "aria-current": p.id === at ? "page" : "false", onclick: () => { at = p.id; draw(); body.scrollTop = 0; } }, p.title)));
    const page = data.pages.find((p) => p.id === at);
    body.replaceChildren(...(page ? render(page.text) : [known ? "" : h("p", { class: "help-note" }, `There is no page about "${opens}" yet. Its settings stand below.`), settings()]).flat(3).filter(Boolean));
    if (words().length) { const first = [...body.querySelectorAll("h2, h3, p, li, td, dt, dd")].find((e) => e.textContent.toLowerCase().includes(words()[0])); first?.scrollIntoView({ block: "center" }); }
  };
  find.oninput = draw;
  box.addEventListener("close", () => box.remove());
  document.body.append(box); draw(); box.showModal(); find.focus();
}

/** The small button beside the name of a page. */
export const mark = (opens) => h("button", { type: "button", class: "help-mark", title: "Help for this page", "aria-label": `Help: ${opens}`, onclick: () => open(opens) }, "?");
