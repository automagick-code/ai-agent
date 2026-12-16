// Memory page: saved items grouped by project, then goal. Each item is one short line;
// clicking it opens a details box with every field, its history, and the buttons to change it.
import { api, h } from "./api.js";

const MARK = { done: "✓", active: "▶" };
const link = (label, title, onclick) => h("button", { class: "link", type: "button", title, onclick }, label);
const when = (t) => (t ? new Date(t).toLocaleString([], { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "");

// Click "Edit": the text becomes a box. Enter saves, Esc cancels.
function editable(text, save) {
  const shown = h("span", { class: "mem-text" }, text);
  const edit = link("Edit", "Change the wording (Enter saves, Esc cancels)", () => {
    const box = h("input", { class: "role-new", value: text });
    box.onkeydown = (e) => { if (e.key === "Enter") save(box.value); if (e.key === "Escape") box.replaceWith(shown); };
    shown.replaceWith(box);
    box.focus();
  });
  return [shown, edit];
}

// ---------- the details box ----------
const LABELS = [["type", "Type"], ["value", "Text"], ["key", "Key"], ["scope", "Kept for"], ["project_name", "Project"],
  ["goal_title", "Goal"], ["task_title", "Task"], ["confidence", "How sure"], ["source", "Source"], ["evidence", "Evidence"],
  ["status", "Status"], ["supersedes", "Replaces"], ["clashes", "Disagrees with"], ["retention_class", "Kept how long"],
  ["expires_at", "Expires"], ["last_accessed_at", "Last sent to the model"], ["created_at", "Created"], ["updated_at", "Updated"],
  ["archived_at", "Archived"], ["keywords", "Search words"], ["tool", "Tool"], ["id", "Number"]];
const SKIP = new Set(["kind", "project_id", "goal_id", "task_id", "pinned", "off"]);   // shown by name instead
const DATES = new Set(["expires_at", "last_accessed_at", "created_at", "updated_at", "archived_at"]);

function shownValue(key, v) {
  if (v == null || v === "") return "—";
  if (DATES.has(key)) return when(v);
  if (key === "confidence") return Math.round(Number(v) * 100) + "%";
  if (key === "scope") return v === "global" ? "always (everywhere)" : v;
  if (key === "supersedes" || key === "clashes" || key === "id") return "#" + v;
  return String(v);
}

function dialog() {
  let box = document.getElementById("memDialog");
  if (!box) { box = h("dialog", { id: "memDialog", class: "mem-dialog" }); document.body.append(box); box.onclick = (e) => { if (e.target === box) box.close(); }; }
  return box;
}

// Rows opened since the page was loaded are marked, and the last one is highlighted.
const visited = new Set();
let last = null;
function mark(id) {
  visited.add(id);
  last = id;
  for (const el of document.querySelectorAll("#memTree .mem-short")) {
    el.classList.toggle("seen", visited.has(Number(el.dataset.id)));
    el.classList.toggle("last", Number(el.dataset.id) === last);
  }
}

// The rows now on screen, top to bottom: what Previous and Next walk through.
const shownIds = () => [...document.querySelectorAll("#memTree .mem-short")].filter((el) => el.offsetParent).map((el) => Number(el.dataset.id));

export async function openItem(id, changed) {
  const box = dialog();
  mark(id);
  let data;
  try { data = await api("/api/memory/item?id=" + id); } catch (e) { box.replaceChildren(h("p", { class: "warn" }, e.message), link("Close", "", () => box.close())); if (!box.open) box.showModal(); return; }
  const m = data.item;
  const after = async (call, close) => { try { await call(); } catch (e) { alert(e.message); } changed(); close ? box.close() : openItem(id, changed); };
  const post = (url, body, close) => after(() => api(url, body), close);
  const fields = h("dl", { class: "mem-fields" });
  const known = new Set(LABELS.map(([k]) => k));
  for (const [k, label] of LABELS) if (k in m) fields.append(h("dt", {}, label), h("dd", {}, shownValue(k, m[k])));
  for (const k of Object.keys(m)) if (!known.has(k) && !SKIP.has(k)) fields.append(h("dt", {}, k), h("dd", {}, shownValue(k, m[k])));
  fields.append(h("dt", {}, "Sent to the model"), h("dd", {}, m.off ? "no (switched off)" : "yes, when it matches"),
    h("dt", {}, "Pinned"), h("dd", {}, m.pinned ? "yes (always sent, never cleaned up)" : "no"));
  const active = m.status === "active";
  const text = h("textarea", {}, m.value);
  const type = h("select", { class: "role-select" }, data.types.map((t) => h("option", { value: t, selected: t === m.type }, t)));
  const keeps = ["project", "always", ...(m.goal_id != null ? ["goal"] : [])];
  const nowKeep = m.scope === "global" ? "always" : m.scope;
  if (!keeps.includes(nowKeep)) keeps.push(nowKeep);
  const keep = h("select", { class: "role-select" }, keeps.map((k) => h("option", { value: k, selected: k === nowKeep }, "kept for: " + k)));
  type.onchange = () => post("/api/memory/edit", { item: { id, type: type.value } });
  keep.onchange = () => post("/api/memory/edit", { item: { id, keep: keep.value } });
  const history = data.history.length ? [h("h3", {}, "History (oldest first)"),
    ...data.history.map((v) => h("div", { class: "mem-hist" + (v.id === m.id ? " gt-active" : "") },
      h("span", { class: "muted" }, `#${v.id} · ${v.status} · ${when(v.updated_at || v.created_at)}`), h("div", {}, v.value)))] : [];
  box.replaceChildren(
    h("div", { class: "row", style: "justify-content:space-between" }, h("b", {}, `Saved item #${m.id}`), steps(id, changed), link("Close ✕", "Close", () => box.close())),
    fields,
    ...history,
    h("h3", {}, "Change it"),
    active ? h("div", {},
      text,
      h("div", { class: "row" }, h("button", { class: "btn small primary", type: "button", title: "Saves a new version; the old one stays in the history",
        onclick: () => text.value.trim() && text.value !== m.value && post("/api/memory/edit", { item: { id, text: text.value } }, true) }, "Save text"), type, keep),
      h("div", { class: "row" },
        h("label", { title: "Send this to the model" }, h("input", { type: "checkbox", checked: !m.off, onchange: (e) => post("/api/memory", { toggle: { text: m.value, on: e.target.checked } }) }), " Send to the model"),
        h("button", { class: "btn small", type: "button", title: "Pinned items are always sent and never cleaned up", onclick: () => post("/api/memory", { pin: { text: m.value, on: !m.pinned } }) }, m.pinned ? "Unpin" : "Pin"),
        h("button", { class: "btn small", type: "button", title: "Put it away. It stays under Old and replaced and can be restored.",
          onclick: () => confirm("Forget this item? You can restore it later.") && post("/api/memory/edit", { item: { id, drop: true } }, true) }, "Forget")))
      : h("div", { class: "row" }, h("span", { class: "muted small" }, "Not in use, never sent."),
        h("button", { class: "btn small", type: "button", onclick: () => post("/api/memory", { restore: id }) }, "Restore")));
  if (!box.open) box.showModal();
}

function steps(id, changed) {
  const ids = shownIds(), at = ids.indexOf(id);
  const go = (label, to) => h("button", { class: "btn small", type: "button", disabled: at < 0 || ids[to] == null, onclick: () => {
    openItem(ids[to], changed);
    document.querySelector(`#memTree .mem-short[data-id="${ids[to]}"]`)?.scrollIntoView({ block: "nearest" });
  } }, label);
  return h("span", { class: "row" }, go("‹ Previous", at - 1), h("span", { class: "muted small" }, at < 0 ? "" : `${at + 1} of ${ids.length}`), go("Next ›", at + 1));
}

// ---------- the tree ----------
function shortRow(item, data, changed) {
  const off = data.off.includes(item.text), pinned = data.pins.includes(item.text);
  return h("div", { class: "mem-row mem-short" + (off ? " off" : "") + (visited.has(item.id) ? " seen" : "") + (item.id === last ? " last" : ""),
    "data-id": item.id, "data-text": `#${item.id} ${item.type} ${item.text} ${item.find || ""}`.toLowerCase(), title: "Click to see all details",
    onclick: () => openItem(item.id, changed) },
    h("span", { class: "mem-num" }, "#" + item.id), h("span", { class: "mem-type" }, item.type), h("span", { class: "mem-text" }, item.text),
    item.like ? h("span", { class: "mem-flag", title: "Says the same" }, `same as #${item.like}`) : "", pinned ? h("span", { class: "mem-flag" }, "📌") : "");
}

function taskRows(goal, send) {
  const under = (parent) => goal.tasks.filter((t) => t.parent === parent).map((t) => {
    const [title, edit] = editable(t.title, (value) => send({ task: { id: t.id, title: value } }));
    const line = h("div", { class: "goal-task gt-" + t.status, "data-text": (t.title + " " + t.finding).toLowerCase(), title: t.finding },
      h("input", { type: "checkbox", title: "Done", checked: t.status === "done", onchange: (e) => send({ task: { id: t.id, done: e.target.checked } }) }),
      ` ${MARK[t.status] || "○"} ${t.num}. `, title, edit,
      link("✕", "Delete this task and its subtasks", () => confirm(`Delete task ${t.num} and its subtasks?`) && send({ task: { id: t.id, delete: true } })));
    return h("div", {}, line, h("div", { class: "tree-in" }, under(t.id)));
  });
  return under(null);
}

// Fills `spot` with projects -> goals -> items. `branch` folds; `done` re-applies the search box.
export async function drawEditor(spot, branch, done, body) {
  let data;
  try { data = await api("/api/memory/edit", body); } catch (e) { return spot.replaceChildren(h("p", { class: "warn" }, e.message)); }
  const send = (change) => drawEditor(spot, branch, done, change);
  const changed = () => drawEditor(spot, branch, done);
  const goalOf = Object.fromEntries(data.goals.map((g) => [g.id, g]));
  const names = data.goal_names || {};
  const groups = [{ id: null, name: "Everywhere (not tied to a project)" }, ...data.projects];
  const where = (item) => (item.project == null ? null : item.project);
  const goalProject = (gid) => (names[gid]?.project ?? goalOf[gid]?.project_id ?? null);

  const parts = groups.map((p) => {
    const mine = data.items.filter((i) => where(i) === p.id);
    const loose = mine.filter((i) => i.goal == null || p.id == null);
    const goalIds = [...new Set([...mine.filter((i) => i.goal != null && p.id != null).map((i) => i.goal),
      ...data.goals.filter((g) => goalProject(g.id) === p.id).map((g) => g.id)])]
      .sort((a, b) => b - a);
    const goalBranches = goalIds.map((gid) => {
      const g = goalOf[gid];
      const items = mine.filter((i) => i.goal === gid);
      const title = (names[gid]?.title || g?.title || `Goal #${gid}`);
      const head = g ? (() => {
        const [t, edit] = editable(title.slice(0, 200), (value) => send({ goal: { id: gid, title: value } }));
        return h("div", { "data-text": title.toLowerCase() }, t, edit,
          link("Delete goal", "Delete this goal and all its tasks", () => confirm("Delete this goal and all its tasks?") && send({ goal: { id: gid, delete: true } })));
      })() : "";
      const status = g ? (g.open ? `${g.open} steps open` : "finished") : "";
      return branch("goal:" + gid, "Goal: " + title.slice(0, 90), [status, items.length ? items.length + " saved" : ""].filter(Boolean).join(", ") || "0",
        head, ...(g ? taskRows(g, send) : []), ...items.map((i) => shortRow(i, data, changed)));
    });
    const old = data.old.filter((i) => where(i) === p.id);
    const oldBranch = old.length ? branch("old:" + p.id, "Old and replaced", old.length, h("div", { class: "muted small" }, "Kept, never sent to the model. Click one to restore it."),
      old.map((i) => shortRow(i, data, changed))) : "";
    const count = mine.length + goalIds.length;
    if (!count && !old.length) return "";
    return branch("project:" + p.id, p.id == null ? p.name : "Project: " + p.name, `${mine.length} saved`,
      ...loose.map((i) => shortRow(i, data, changed)), ...goalBranches, oldBranch);
  });
  const twins = data.items.filter((i) => i.like).length;
  spot.replaceChildren(h("b", {}, "Saved memories"),
    h("div", { class: "muted small" }, "Grouped by project, then goal. Click a line to see everything about it." + (twins ? ` ${twins} look like repeats (try Clean up).` : "")),
    ...parts);
  done();
}
