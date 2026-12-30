// Page "Permissions", one page for all of it (his word, 12-27): what the model may do, what waits for his answer, what can be undone, important files. How long copies are kept stands under General, Storage.
import { api, h } from "./api.js";
import { askText } from "./dialog.js";
import { info, redraw, tell, st, row, head, pills, answer, setAll, saveOld, settingRow, control, reset } from "./opts.js";
import { sendRow } from "./send_out.js";
import { actRow } from "./act_row.js";
import { listTab } from "./tools_lists.js";

const GROUPS = [["read", "Reading and searching"], ["change", "Changing files"], ["delete", "Deleting"], ["run", "Commands and programs"], ["web", "Web"]];
const MODES = [["allow", "On"], ["ask", "Ask"], ["off", "Off"]];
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
const UNDO = { change: ["keep.change", ["keep.skip", "keep.quiet"]], delete: ["keep.gone", ["keep.delete"]], run: ["keep.watch"] };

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
export function rulesTab() {
  const legend = h("span", {}, h("b", {}, "Yes"), ": runs, copies are kept. ", h("b", {}, "Think twice"), ": it is told why this is special and must give a reason; nobody has to click. ",
    h("b", {}, "Ask me"), ": a card in the chat. ", h("b", {}, "Put on my list"), ": it carries on with other work, you decide later. ", h("b", {}, "No"), ": refused, with the reason.");
  const cells = st.data.places.flatMap((p) => p.cells.map((c) => c.id));
  const table = h("div", { class: "place-table" },
    h("div", { class: "muted small" }, ""), ["Read", "Change", "Delete"].map((x) => h("div", { class: "muted small" }, x)),
    st.data.places.map((p) => [h("div", { class: "perm-text" }, INSIDE[p.label] ? name(p.label, p.label) : h("b", {}, p.label), info(p.help), p.cells.some((c) => c.value !== c.default) ? h("span", { class: "place-undo" }, reset(...p.cells.filter((c) => c.value !== c.default).map((c) => c.id))) : ""),
      ...p.cells.map((c, i) => h("div", {}, answer(c, `${p.label}: ${["read", "change", "delete"][i]}`, true))), open.has(p.label) && INSIDE[p.label] ? h("div", { class: "place-more" }, h("div", { class: "sub-rows" }, INSIDE[p.label]())) : ""]).flat().filter(Boolean));
  return [head("Asking you", ""), smartBox(), head("Unanswered questions", "", "In a chat it waits as long as set here. Then it goes on with the job without that step: nothing stands still any more. A timed job does not wait at all, because nobody is there. The step is written down below: a command or a file you can still allow (it runs that very moment) or refuse, and the model hears it with your next message. Steps with the mouse or in the browser only count for their moment and go after a day."), queue(), head("Try it", ""), tryBox(),
    head("Whole groups", ""), h("div", { class: "perm-card" }, GROUPS.flatMap(([id, title]) => [row(title, "", pills(MODES, st.old.permissions[id], (v) => saveOld({ permissions: { [id]: v } }))), UNDO[id] ? undoRow(...UNDO[id]) : ""])),
    head("One by one, click a name for its parts and your own lines", setAll(st.data.acts.map((a) => a.id).filter((id) => id !== "do.self")), legend), h("div", { class: "perm-card" }, st.data.acts.map((a) => a.id === "do.send" ? sendRow(a, redraw, tell) : actRow(a, redraw, tell))),
    head("Files, by where they are", setAll(cells), "The answers mean the same as above. The strictest row that fits counts."), h("div", { class: "perm-card" }, table),
    head("Your opened folders", ""), folders(), ...(document.body.dataset.copy === "workshop" ? [head("Test run", ""), h("div", { class: "perm-card" }, rows("keep.trial"))] : [])];
}
/** What belongs to a row of the table of files, opened by a click on its name. */
const INSIDE = { "Files it made itself": () => rows("keep.mine"), "Important files": () => [...st.data.groups.find((g) => g.id === "important").items.map(settingRow), importantList()] };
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

