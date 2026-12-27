// Page General, block "Backup" (core/backup.py, core/restore.py): one .zip in a folder he picks, and putting it back at the next start.
import { api, h } from "./api.js";
import { head, row, st, settingRow } from "./opts.js";
import { ask } from "./dialog.js";
import { restart } from "./restart.js";

const ABOUT = { settings: "Switches, permissions, model settings, roles, job flows, lessons, the tools the agent made, keys and passwords.", chats: "All chats with their steps, thinking and plans, notes, timers, and the list of projects.", undo: "The copies for Undo, and the files it deleted.", projects: "The files of your jobs. Models among them are left out." };
let box = null, d = null, sizes = null, found = null, make = new Set(["settings", "chats"]), back = new Set(), file = "", said = "", told = null, timer = 0;
const size = (n) => (n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : n > 1e6 ? (n / 1e6).toFixed(0) + " MB" : Math.ceil(n / 1e3) + " KB");
const button = (label, onclick, more = "", off = false) => h("button", { type: "button", class: "btn small " + more, disabled: off, onclick }, label);

export function hideBackup() { clearTimeout(timer); timer = 0; box = null; found = null; said = ""; told = null; }
export function drawBackup(where) {
  const first = box !== where;
  box = where;
  if (!first) return draw();
  draw();
  look();
  api("/api/backup/sizes").then((r) => { sizes = r.sizes; draw(); }).catch(() => {});
}
/** While something is worked on, the page asks every second. */
async function look() {
  clearTimeout(timer);
  const busy = d?.now.on;
  try { d = await api("/api/backup"); } catch { /* the app restarts */ }
  if (!box) return;
  if (busy && !d?.now.on) found = null;
  draw();
  if (d?.now.on) timer = setTimeout(look, 1000);
}
async function send(body) {
  said = "";
  try { const got = await api("/api/backup", body); d = got; if (got.found) { found = got.found; back = new Set(Object.keys(found.parts)); } } catch (e) { said = e.message; }
  draw();
  if (d?.now.on) timer = setTimeout(look, 700);
}
async function pick(what, use) {
  try { const { path } = await api(`/api/pick-${what}`, {}); if (path) use(path); } catch (e) { if (!/cancelled/.test(e.message)) { said = e.message; draw(); } }
}
const tick = (set, id, label, note, about, off = false) => row(label, about, h("span", { class: "answer-wrap" }, h("span", { class: "muted small" }, note), h("input", { type: "checkbox", class: "switch", role: "switch", "aria-label": label, checked: set.has(id), disabled: off, onchange: (e) => { if (e.target.checked) set.add(id); else set.delete(id); draw(); } })));
const pathRow = (title, help, value, what, use, hint) => {
  const text = h("input", { type: "text", value, placeholder: hint, "aria-label": title, class: "backup-path", onchange: (e) => use(e.target.value.trim()) });
  return row(title, help, h("span", { class: "answer-wrap wide" }, text, button(what === "file" ? "Choose the file\u2026" : "Choose\u2026", () => pick(what, use))));
};

function working() {
  const n = d.now;
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, n.kind === "restore" ? "Getting it ready" : "Making the backup"), h("div", { class: "muted small backup-now", role: "status" }, n.stop ? "Stopping\u2026" : n.text), h("div", { class: "meter" }, h("i", { style: `width:${n.of ? Math.round(n.done / n.of * 100) : 2}%` }))), button("Stop", () => send({ stop: true }), "", n.stop));
}
function waiting() {
  const w = d.waits, names = w.parts.map((p) => d.names[p]).join(", ");
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, "Ready to be put back"), h("div", { class: "muted small" }, `${names}, from ${w.made}. It happens at the next start. What you do until then is not in it.`), w.safety ? h("div", { class: "muted small" }, `As it is now, kept in ${w.safety}`) : ""),
    button("Don't", () => send({ cancel: true })), button("Restart now", () => restart("Putting the backup back"), "primary"));
}
function inside() {
  const f = found, n = back.size, notes = [
    f.locked && "This backup comes from another PC or another Windows user. Windows locked the keys and passwords in it for that user, so they have to be typed again here.",
    f.moved && "Everything stood in other folders then. Paths in settings, plans and projects are turned into the ones of today.",
    f.newer && "It was made by a newer Symphony than this one. Better update first.",
    f.left_out_count > 0 && `${f.left_out_count} files were left out when it was made: ${f.left_out.slice(0, 3).join("; ")}`,
    back.has("projects") && f.projects.length > 0 && `Only these project folders are replaced: ${f.projects.slice(0, 12).join(", ")}${f.projects.length > 12 ? ` and ${f.projects.length - 12} more` : ""}. Others stay.`].filter(Boolean);
  const go = async () => { if (await ask("Put this back?\nWhat is ticked takes the place of what is there now. A safety backup of the present state is made first, and nothing changes before the next start.", "Get it ready")) send({ restore: f.file, parts: [...back] }); };
  return [row(`Backup of ${f.made}`, `Symphony ${f.version}`, button("Another file", () => { found = null; file = ""; draw(); })), ...Object.entries(f.parts).map(([p, x]) => tick(back, p, d.names[p], `${x.files} files, ${size(x.size)}`, ABOUT[p])),
    notes.length ? h("div", { class: "muted small pad-y" }, notes.map((t) => h("div", {}, t))) : "", h("div", { class: "row pad-y" }, button("Put it back\u2026", go, "primary", !n || d.now.on))];
}

function draw() {
  if (!box || !d || !st.data) return;
  const typed = box.contains(document.activeElement) && document.activeElement.type === "text" ? [document.activeElement.ariaLabel, document.activeElement.value] : null;      // a redraw takes nothing he is typing
  const busy = d.now.on, auto = st.data.groups.find((g) => g.id === "backup")?.items || [], on = auto.find((s) => s.id === "backup.auto")?.value, r = d.restored;
  const wrong = said || d.wrong, folder = (path) => { if (path) send({ folder: path }); };
  box.replaceChildren(head("Backup", "", "One .zip with everything of yours, so you can take the app off, delete its folder, and have it all back. Models, llama.cpp and logs are never in it; they can be fetched again. Keys and passwords are locked by Windows for your user on this PC: on another PC or for another user they have to be typed again. Two things stand readable in it: keys for web searches and what you gave MCP servers. So keep the file where only you get at it."),
    wrong ? h("p", { class: "warn", role: "status" }, wrong) : d.said ? h("p", { class: "note", role: "status" }, d.said) : "",
    r && !wrong && Date.now() / 1000 - r.at < 7 * 86400 ? h("div", { class: "muted small pad-y" }, r.locked ? "It came from another PC or user: type your keys and passwords again. " : "", r.safety ? ["Not what you wanted? The state before is in ", h("button", { type: "button", class: "link", onclick: () => { file = r.safety; send({ look: file }); } }, r.safety)] : "") : "",
    h("div", { class: "perm-card" }, pathRow("Where to", "Best on another drive, a stick or a network folder.", d.folder, "folder", folder, "A folder outside of the app"),
      Object.entries(d.names).map(([p, name]) => tick(make, p, name, sizes ? `${sizes[p].files} files, ${size(sizes[p].size)}` : "\u2026", ABOUT[p], busy)),
      busy && d.now.kind !== "restore" ? working() : h("div", { class: "row pad-y" }, button("Back up now", () => send({ make: [...make] }), "primary", busy || !d.folder || !make.size), h("span", { class: "muted small" }, d.last ? `Last one with settings and chats: ${new Date(d.last * 1000).toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : "None yet.")),
      auto.filter((s) => on || s.id === "backup.auto").map(settingRow), on && !d.folder ? h("div", { class: "warn small" }, "Choose a folder above, else nothing is backed up.") : ""),
    h("div", { class: "perm-card" }, busy && d.now.kind === "restore" ? working() : d.waits ? waiting() : found ? inside() : pathRow("Put a backup back", "Point at a file: you see what is inside, and tick what you want. Settings and chats can each go back alone. Only use files you made yourself.", file, "file", (path) => { file = path; if (path) send({ look: path }); }, "The .zip file")));
  const again = typed && box.querySelector(`[aria-label="${typed[0]}"]`);
  if (again) { again.value = typed[1]; again.focus(); }
  const news = wrong || d.said;
  if (told !== null && news && news !== told) box.scrollIntoView({ block: "start" });      // the line on top may be out of sight
  told = news || "";
}
