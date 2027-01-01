// Three lists: what waits for you (Permissions), what was deleted (General, Storage), and what is known about each project (Jobs).
import { api, h, local } from "./api.js";
import { ask, choose } from "./dialog.js";
import { reload } from "./chat.js";
import { knows } from "./project_know.js";

const when = (seconds) => new Date(seconds * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const size = (n) => n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : Math.ceil(n / 1e3) + " KB";
const STATE = { open: "waiting for you", running: "running", done: "allowed, done", failed: "allowed, failed", no: "you said no", gone: "forgotten" };

export function listTab(held, changed, tell) {
  const answer = async (id, ok, button) => {
    button.parentElement.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try { const out = await api("/api/held", { id, ok }); changed(out.held); if (out.item.state === "failed") tell(out.item.result, true); } catch (e) { tell(e.message, true); }
  };
  const one = (x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, x.said || x.name), h("span", { class: "muted small" }, `  ${when(x.time)} · ${STATE[x.state] || x.state}`),
    h("div", { class: "small" }, x.why), x.moment ? "" : h("pre", {}, x.shown || JSON.stringify(x.args)), x.result ? h("details", { class: "small" }, h("summary", {}, "Answer"), h("pre", {}, x.result)) : ""),
  x.state === "open" && x.moment ? h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: async () => { try { changed((await api("/api/held", { forget: [x.id] })).held); } catch (e) { tell(e.message, true); } } }, "Forget it"))
    : x.state === "open" ? h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: (e) => answer(x.id, true, e.target) }, "Allow"),
    h("button", { type: "button", class: "btn small", onclick: (e) => answer(x.id, false, e.target) }, "No")) : "");
  const open = held.items.filter((x) => x.state === "open"), rest = held.items.filter((x) => x.state !== "open");
  return [h("div", { class: "perm-card" }, open.length ? open.map(one) : h("div", { class: "muted small pad-y" }, "Nothing is waiting.")),
    rest.length ? h("details", {}, h("summary", {}, `Answered (${rest.length})`), h("div", { class: "perm-card" }, rest.map(one))) : "",
    held.log.length ? h("details", {}, h("summary", {}, `Thought twice and did it (${held.log.length})`), h("div", { class: "perm-card" },
      held.log.map((x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text small" }, h("b", {}, `${x.name} ${x.what}`), h("div", { class: "muted" }, `${when(x.time)} · ${x.why}`), h("div", {}, "Its reason: " + x.reason)))))) : ""];
}

let trashOpen = false;
export function trashTab(tell) {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const empty = async () => { if (!await ask("Delete everything in the trash for good?\nIt can not be put back then, not with Undo in the chats either.", "Empty the trash")) return; try { const d = await api("/api/trash", { empty: true }); draw(d); tell(d.said); } catch (e) { tell(e.message, true); } };
  const draw = (data) => box.replaceChildren(
    h("details", { class: "perm-card", open: trashOpen, ontoggle: (e) => { trashOpen = e.target.open; } }, h("summary", {}, `Trash: deleted by the agent (${data.rows.length}, ${size(data.total)})`), data.rows.length ? h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: empty }, "Empty the trash")) : "", data.rows.length ? data.rows.map((r) => h("div", { class: "mem-row" }, h("span", { class: "perm-text" }, r.from + (r.folder ? "\\" : ""),
      h("span", { class: "muted small" }, `  ${when(r.time)} · ${size(r.size)}`)), h("button", { type: "button", class: "btn small", onclick: async () => {
      try { draw(await api("/api/trash", { at: r.at })); } catch (e) { tell(e.message, true); }
    } }, "Put back"))) : h("div", { class: "muted small" }, "The trash is empty.")));
  api("/api/trash").then(draw).catch((e) => tell(e.message, true));
  return [box];
}

const opened = new Set();                              // the projects he has unfolded; all are folded at first (12-27)
/** Hide or delete, with what goes. */
async function takeAway(p, done, tell, hid = false) {
  let d;
  try { d = (await api("/api/projects/drop?id=" + p.id)).look; } catch (e) { return tell(e.message, true); }
  const n = (k, one, many) => (k ? `${k} ${k === 1 ? one : many}` : ""), goes = [n(d.chats.length, "chat", "chats"), "its sheet", n(d.ideas, "idea", "ideas"), n(d.notes, "note or lesson", "notes and lessons"), n(d.cards, "tool card", "tool cards")].filter(Boolean).join(", ");
  const what = await choose([h("p", {}, h("b", {}, p.name)), h("p", { class: "small" }, h("b", {}, "Delete everything: "), `${goes}` + (d.folder && !d.stays ? ` and its folder with ${n(d.files, "file", "files") || "no files"}. The folder lies in the app's trash for a while, chats can not be brought back.` : ". Chats can not be brought back.")),
    d.folder ? h("p", { class: "muted small" }, d.folder + (d.stays ? `. This folder stays, because ${d.stays}.` : "")) : "", d.chats.length ? h("details", { class: "small" }, h("summary", {}, "Which chats"), d.chats.slice(0, 60).map((c) => h("div", { class: "muted" }, c.title))) : "",
    hid ? "" : h("p", { class: "small" }, h("b", {}, "Only hide: "), "nothing is deleted; \"Show again\" at the bottom of this page brings it back.")], [["Cancel", ""], ...(hid ? [] : [["Only hide", "hide"]]), ["Delete everything", "delete"]]);
  if (!what) return;
  try { const out = await api("/api/projects/drop", what === "hide" ? { hide: p.id } : { delete: p.id, told: { files: d.files, chats: d.chats.length, stays: d.stays } }); if (what === "delete") await reload(); await done(); tell(out.said); } catch (e) { tell(e.message, true); }
}

export function projectTab(tell) {
  const hiddenBox = h("div", {}), away = (p) => takeAway(p, again, tell);
  const again = async () => { draw(await api("/api/sheets")); hidden(); };
  const hidden = () => api("/api/projects/drop").then(({ hidden: rows }) => hiddenBox.replaceChildren(rows.length ? h("details", { class: "perm-card" }, h("summary", {}, `Hidden (${rows.length})`), rows.map((r) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, r.name), h("div", { class: "muted small" }, r.folder)),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: async () => { try { const { said } = await api("/api/projects/drop", { show: r.id }); await again(); tell(said); } catch (e) { tell(e.message, true); } } }, "Show again"), h("button", { type: "button", class: "btn small", onclick: () => takeAway(r, again, tell, true) }, "Delete\u2026"))))) : "")).catch(() => {});
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const draw = (data) => box.replaceChildren(
    ...data.projects.map((p) => {
      const text = h("textarea", { class: "prompt-box", rows: p.text ? 14 : 3, placeholder: "No sheet yet.", "aria-label": "Sheet of " + p.name });
      text.value = p.text;
      const state = h("span", { class: "muted small" }, p.made ? `${p.by_hand ? "edited by you" : "made"} ${local(p.made)}` + (p.stale ? ` · may be out of date: ${p.stale}` : "") : "");
      const send = async (body, busy) => {
        state.textContent = busy;
        try { draw(await api("/api/sheets", { id: p.id, ...body })); } catch (e) { state.textContent = e.message; }
      };
      return h("details", { class: "perm-card", open: opened.has(p.id), ontoggle: (e) => { if (e.target.open) { opened.add(p.id); if (!e.target.querySelector(".proj-know")) e.target.append(knows(p)); } else opened.delete(p.id); } }, h("summary", {}, h("b", {}, p.name), h("span", { class: "muted small" }, `  ${p.folder || "no folder yet"}${p.text ? p.stale ? " · may be out of date" : "" : " · no sheet yet"}`)), text,
        h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: () => send({ text: text.value }, "Saving…") }, "Save"),
          p.folder ? h("button", { type: "button", class: "btn small", onclick: async () => (!p.by_hand || await ask("This replaces your own text. Go on?")) && send({}, "The model is reading the project. This can take a minute…") }, p.text ? "Make it again" : "Make it now") : "",
          h("button", { type: "button", class: "btn small", onclick: () => away(p) }, "Hide or delete\u2026"), state), opened.has(p.id) ? knows(p) : "");
    }), data.projects.length ? "" : h("div", { class: "muted small" }, "No projects yet."));
  api("/api/sheets").then(draw).catch((e) => tell(e.message, true));
  hidden();
  return [box, hiddenBox];
}
