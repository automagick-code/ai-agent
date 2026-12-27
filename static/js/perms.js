// Pages "Permissions": what the model may do, what may leave the PC, copies and important files.
import { api, h } from "./api.js";
import { askText } from "./dialog.js";
import { info, redraw, tell, st, row, head, pills, answer, setAll, saveOld, settingRow, groups, reset } from "./opts.js";
import { sendRow } from "./send_out.js";
import { actRow } from "./act_row.js";
import { trashTab } from "./tools_lists.js";

const GROUPS = [["read", "Reading and searching"], ["change", "Changing files"], ["delete", "Deleting"], ["run", "Commands and programs"], ["web", "Web"]];
const MODES = [["allow", "On"], ["ask", "Ask"], ["off", "Off"]];
const SMART = "answers.smart";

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
    st.data.places.map((p) => [h("div", { class: "perm-text" }, h("b", {}, p.label), info(p.help), p.cells.some((c) => c.value !== c.default) ? h("span", { class: "place-undo" }, reset(...p.cells.filter((c) => c.value !== c.default).map((c) => c.id))) : ""),
      ...p.cells.map((c, i) => h("div", {}, answer(c, `${p.label}: ${["read", "change", "delete"][i]}`, true)))]).flat());
  return [head("Asking you", ""), smartBox(), head("Try it", ""), tryBox(),
    head("Whole groups", ""), h("div", { class: "perm-card" }, GROUPS.map(([id, title]) => row(title, "", pills(MODES, st.old.permissions[id], (v) => saveOld({ permissions: { [id]: v } }))))),
    head("One by one, click a name for its parts and your own lines", setAll(st.data.acts.map((a) => a.id).filter((id) => id !== "do.self")), legend), h("div", { class: "perm-card" }, st.data.acts.map((a) => a.id === "do.send" ? sendRow(a, redraw, tell) : actRow(a, redraw, tell))),
    head("Files, by where they are", setAll(cells), "The answers mean the same as above. The strictest row that fits counts."), h("div", { class: "perm-card" }, table),
    head("Your opened folders", ""), folders()];
}
/** The security bot (core/guard.py): its switch, and everything it decided. */
function smartBox() {
  const s = st.data.groups.flatMap((g) => g.items).find((x) => x.id === SMART), log = st.data.guard || [];
  const one = (x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text small" }, h("b", {}, x.go ? "Ran without asking you" : "You were asked"), h("span", { class: "muted" }, `  ${new Date(x.time * 1000).toLocaleString()} · decided by ${x.by}`),
    h("div", {}, `${x.name}: ${x.what}`), x.quote ? h("div", {}, `Your words: "${x.quote}"`) : "", h("div", { class: "muted" }, "Why: " + x.why)));
  return h("div", { class: "perm-card" }, settingRow(s), settingRow(st.data.groups.find((g) => g.id === "answers").items.find((x) => x.id === "answers.wait")), log.length ? h("details", {}, h("summary", {}, `What it decided (${log.length})`), log.map(one)) : "");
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


/** The list of the files belongs into the same card. */
const withList = (parts) => { parts.at(-1).append(importantList()); return parts; };
export const copiesTab = (tell) => [head("Undo", ""), ...groups(["keep"], document.body.dataset.copy === "workshop" ? [] : ["keep.trial"], false), ...withList(groups(["important"])), head("Trash", ""), ...trashTab(tell)];
