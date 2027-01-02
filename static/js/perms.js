// Page "Permissions", one page for all of it (his word, 12-27): what the model may do, what waits for his answer, what can be undone, important files. How long copies are kept stands under General, Storage.
import { api, h } from "./api.js";
import { askText } from "./dialog.js";
import { info, redraw, tell, st, row, head, toggle, answer, saveOld, settingRow, control } from "./opts.js";
import { sendRow } from "./send_out.js";
import { actRow } from "./act_row.js";
import { listTab } from "./tools_lists.js";

const SMART = "answers.smart";
const item = (id) => st.data.groups.flatMap((g) => g.items).find((x) => x.id === id), rows = (...ids) => ids.map((id) => settingRow(item(id)));
const open = new Set();                                // what he has clicked open; stays so while the app runs
const flip = (id) => { if (open.has(id)) open.delete(id); else open.add(id); redraw(); };
const name = (id, text) => h("button", { type: "button", class: "link tool-name", "aria-expanded": String(open.has(id)), onclick: () => flip(id) }, `${open.has(id) ? "\u25be" : "\u25b8"} ${text}`);
/** A switch of Undo below the row it belongs to. A click on its name opens the rest of it. */
function undoRow(id, rest = []) {
  const s = item(id), on = open.has(id);
  return h("div", { class: "with-sub" }, h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, rest.length ? name(id, s.label) : h("b", {}, s.label), info(s.help)), h("span", { class: "answer-wrap" }, control(s))), on && rest.length ? h("div", { class: "sub-rows" }, rows(...rest)) : "");
}
const UNDO = { change: ["keep.change", ["keep.skip"]], delete: ["keep.gone", ["keep.delete"]] };

/** Looked for only when it is opened: that takes seconds. */
function importantList() {
  const list = h("div", { class: "muted small" }, "Looking...");
  const box = h("details", {}, h("summary", {}, "Show the important files the app found"), list);
  box.ontoggle = async () => {
    if (!box.open) return;
    try {
      const { important } = await api("/api/tools/important");
      list.replaceChildren(...(important.length ? important.map((x) => h("div", { class: "mem-row small" }, h("span", {}, x.path), h("span", { class: "muted" }, x.why))) : ["None found."]));
    } catch (e) { list.textContent = e.message; }
  };
  return box;
}

// ---------- Permissions ----------
let kept = null, asked = false;
export const forgetKept = () => { kept = null; asked = false; };
const nameOf = (sw) => st.data.acts.find((a) => a.id === sw)?.label || st.data.places.find((p) => p.cells.some((c) => c.id === sw))?.label || (sw.startsWith("browser.") || sw === "login" ? "Websites" : sw === "mode.input" ? "Mouse and keyboard" : sw.startsWith("tool.") ? sw.slice(5) : "Web");
/** What he allowed for good from a question (core/grants.py). Websites and programs stand in their own lists. */
function keptBox() {
  if (!kept && !asked) { asked = true; api("/api/grants").then((d) => { kept = d.rows; redraw(); }).catch((e) => tell(e.message, true)); }
  const drop = async (id) => { try { kept = (await api("/api/grants", { drop: id })).rows; redraw(); } catch (e) { tell(e.message, true); } };
  const one = (r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.answer === "never" ? "Never ask: " : "", r.label), h("div", { class: "muted small" }, [nameOf(r.sw), r.of ? `only in the project ${r.of}` : "everywhere"].join(" \u00b7 "))), h("button", { type: "button", class: "btn small", onclick: () => drop(r.id) }, "Remove"));
  return h("details", { class: "perm-card", open: open.has("kept"), ontoggle: (e) => { if (e.target.open) open.add("kept"); else open.delete("kept"); } }, h("summary", {}, `What you allowed for good (${kept?.length || 0})`), kept?.length ? kept.map(one) : h("div", { class: "muted small pad-y" }, "Nothing yet. When it asks you, \"Always\" and \"In this project\" put exactly that here. It counts whatever the switch below says."),
    h("div", { class: "muted small pad-y" }, "Websites and programs you allowed stand in their lists: Computer use, Browser and Programs."));
}
export function rulesTab() {
  const table = h("div", { class: "place-table" },
    h("div", { class: "muted small" }, ""), ["Read", "Change", "Delete"].map((x) => h("div", { class: "muted small" }, x)),
    st.data.places.map((p) => [h("div", { class: "perm-text" }, INSIDE[p.label] ? name(p.label, p.label) : h("b", {}, p.label), info(p.help)),
      ...p.cells.map((c, i) => h("div", {}, answer(c, `${p.label}: ${["read", "change", "delete"][i]}`))), open.has(p.label) && INSIDE[p.label] ? h("div", { class: "place-more" }, h("div", { class: "sub-rows" }, INSIDE[p.label]())) : ""]).flat().filter(Boolean));
  const now = st.old.permissions, group = (id, title, help) => row(title, help, toggle(now[id] === "allow", (on) => saveOld({ permissions: { [id]: on ? "allow" : "ask" } }), title));
  return [head("Asking you", "", "On: it just does it. Off: it has to ask you. It is told first that you would rather not have it done, so it only asks when it matters. Then you choose: Once, In this project, Always, No, or Later. \"Always\" counts for exactly what it asked about, never for the whole row."), smartBox(), keptBox(),
    head("Left open", "", "No answer in time, or \"Later\": the job goes on without that step, and the question waits here and under \"Waiting for you\". Say yes there, also hours later, and it is done and the chat goes on. In a timed job nobody is there, so its questions come here at once."), queue(),
    head("What it may do", "", "Click a name for its parts and lines of your own."), h("div", { class: "perm-card" }, group("input", "Computer control", "Mouse and keyboard in programs with a window. Each program can have its own switch: Computer use, Programs."), group("web", "Web access", "Searching and reading the web. Websites it works on in your browser have their own switches: Computer use, Browser."), st.data.acts.map((a) => a.id === "do.send" ? sendRow(a, redraw, tell) : actRow(a, redraw, tell))),
    head("Files, by where they are", "", "The strictest row that fits counts."), h("div", { class: "perm-card" }, table),
    head("Undo", ""), h("div", { class: "perm-card" }, undoRow(...UNDO.change), undoRow(...UNDO.delete)),
    head("Open folders", ""), folders(), ...(document.body.dataset.copy === "workshop" ? [head("Test run", ""), h("div", { class: "perm-card" }, rows("keep.trial"))] : [])];
}
/** What belongs to a row of the table of files, opened by a click on its name. */
const INSIDE = { "Its files": () => rows("keep.mine"), "Important files": () => [...st.data.groups.find((g) => g.id === "important").items.map(settingRow), importantList()] };
/** How long a question waits, and those nobody has answered. */
function queue() {
  const held = st.data.held, n = held.items.filter((x) => x.state === "open").length;
  return h("div", { class: "perm-card" }, rows("answers.wait"), h("details", { open: open.has("queue"), ontoggle: (e) => { if (e.target.open) open.add("queue"); else open.delete("queue"); } }, h("summary", {}, `Steps it left out, for you to look at (${n})`), listTab(held, (now) => { st.data.held = now; redraw(); }, tell)));
}
/** The security bot (core/guard.py): its switch, and everything it decided. */
function smartBox() {
  const s = item(SMART), log = st.data.guard || [];
  const one = (x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text small" }, h("b", {}, x.go ? "Ran without asking you" : "You were asked"), h("span", { class: "muted" }, `  ${new Date(x.time * 1000).toLocaleString()} · decided by ${x.by}`),
    h("div", {}, `${x.name}: ${x.what}`), x.quote ? h("div", {}, `Your words: "${x.quote}"`) : "", h("div", { class: "muted" }, "Why: " + x.why)));
  return h("div", { class: "perm-card" }, settingRow(s), log.length ? h("details", {}, h("summary", {}, `What it decided (${log.length})`), log.map(one)) : "");
}
function tryBox() {
  const text = h("input", { class: "try-text", placeholder: "Try it: type a command or a full path. Nothing is run.", "aria-label": "Try a command or path" }), out = h("div", { class: "small" });
  const go = async () => {
    try {
      const r = await api("/api/tools/try", { text: text.value });
      out.replaceChildren(h("b", {}, r.answer || r.kind), r.ways ? `  read: ${r.ways.read} · change: ${r.ways.change} · delete: ${r.ways.delete}` : `  (would run in ${r.shell})`,
        ...r.why.map((w) => h("div", { class: "muted" }, w)), ...(r.lines || []).map((l) => h("div", { class: "muted" }, "↳ " + l)));
    } catch (e) { out.replaceChildren(e.message); }
  };
  text.onkeydown = (e) => { if (e.key === "Enter") go(); };
  return h("div", { class: "perm-card" }, h("div", { class: "row" }, text, h("button", { type: "button", class: "btn small", onclick: go }, "What would happen?")), out);
}
function folders() {
  const add = async () => {
    try {
      const { path } = await api("/api/pick-folder", {});
      if (path) saveOld({ folders: [...st.old.folders, path] });
    } catch (e) {
      if (e.message.startsWith("Folder selection was cancelled")) return;
      const typed = await askText("Folder (full path)");     // only used when the picker is not available
      if (typed) saveOld({ folders: [...st.old.folders, typed] });
    }
  };
  return h("div", { class: "perm-card" }, st.old.folders.map((f, i) => h("div", { class: "mem-row" }, h("span", {}, f, i === 0 ? " (starts here)" : ""),
    st.old.folders.length > 1 ? h("button", { class: "link", type: "button", title: "Remove", onclick: () => saveOld({ folders: st.old.folders.filter((x) => x !== f) }) }, "✕") : "")),
    h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: add }, "＋ Add folder…")));
}

