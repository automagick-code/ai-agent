// Three tabs of the Tools page: what waits for you, what was deleted, and what is known about each project.
import { api, h, local } from "./api.js";
import { ask } from "./dialog.js";

const when = (seconds) => new Date(seconds * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const size = (n) => n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : Math.ceil(n / 1e3) + " KB";
const STATE = { open: "waiting for you", running: "running", done: "allowed, done", failed: "allowed, failed", no: "you said no" };

export function listTab(held, changed, tell) {
  const answer = async (id, ok, button) => {
    button.parentElement.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try { const out = await api("/api/held", { id, ok }); changed(out.held); if (out.item.state === "failed") tell(out.item.result, true); } catch (e) { tell(e.message, true); }
  };
  const one = (x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, `${x.id}. ${x.name}`), h("span", { class: "muted small" }, `  ${when(x.time)} · ${STATE[x.state] || x.state}`),
    h("div", { class: "small" }, x.why), h("pre", {}, x.shown || JSON.stringify(x.args)), x.result ? h("details", { class: "small" }, h("summary", {}, "Answer"), h("pre", {}, x.result)) : ""),
  x.state === "open" ? h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: (e) => answer(x.id, true, e.target) }, "Allow"),
    h("button", { type: "button", class: "btn small", onclick: (e) => answer(x.id, false, e.target) }, "No")) : "");
  const open = held.items.filter((x) => x.state === "open"), rest = held.items.filter((x) => x.state !== "open");
  return [h("p", { class: "muted small" }, "What the agent wanted to do and may not decide alone. Allow runs it now. The model hears your answer with your next message in that chat."),
    h("div", { class: "perm-card" }, open.length ? open.map(one) : h("div", { class: "muted small" }, "Nothing is waiting.")),
    rest.length ? h("details", {}, h("summary", {}, `Answered (${rest.length})`), h("div", { class: "perm-card" }, rest.map(one))) : "",
    held.log.length ? h("details", {}, h("summary", {}, `Thought twice and did it (${held.log.length})`), h("div", { class: "perm-card" },
      held.log.map((x) => h("div", { class: "perm-row" }, h("div", { class: "perm-text small" }, h("b", {}, `${x.name} ${x.what}`), h("div", { class: "muted" }, `${when(x.time)} · ${x.why}`), h("div", {}, "Its reason: " + x.reason)))))) : ""];
}

let trashOpen = false;
export function trashTab(tell) {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const draw = (data) => box.replaceChildren(
    h("p", { class: "muted small" }, `Deleted by the agent: ${data.rows.length} item(s), ${size(data.total)}. How long they stay is above.`),
    h("details", { class: "perm-card", open: trashOpen, ontoggle: (e) => { trashOpen = e.target.open; } }, h("summary", {}, `What is in the trash (${data.rows.length})`), data.rows.length ? data.rows.map((r) => h("div", { class: "mem-row" }, h("span", { class: "perm-text" }, r.from + (r.folder ? "\\" : ""),
      h("span", { class: "muted small" }, `  ${when(r.time)} · ${size(r.size)}`)), h("button", { type: "button", class: "btn small", onclick: async () => {
      try { draw(await api("/api/trash", { at: r.at })); } catch (e) { tell(e.message, true); }
    } }, "Put back"))) : h("div", { class: "muted small" }, "The trash is empty.")));
  api("/api/trash").then(draw).catch((e) => tell(e.message, true));
  return [box];
}

const opened = new Set();                              // the projects he has unfolded; all are folded at first (12-27)
export function projectTab(tell) {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const draw = (data) => box.replaceChildren(
    h("p", { class: "muted small" }, "What the model is told about a project at the start of every new chat there. It is written by the model when you press the button, from what is in the folder then. When the folder has changed much since, make it again. Your own text is never overwritten without asking."),
    ...data.projects.map((p) => {
      const text = h("textarea", { class: "prompt-box", rows: p.text ? 14 : 3, placeholder: "No sheet yet.", "aria-label": "Sheet of " + p.name });
      text.value = p.text;
      const state = h("span", { class: "muted small" }, p.made ? `${p.by_hand ? "edited by you" : "made"} ${local(p.made)}` + (p.stale ? ` · may be out of date: ${p.stale}` : "") : "");
      const send = async (body, busy) => {
        state.textContent = busy;
        try { draw(await api("/api/sheets", { id: p.id, ...body })); } catch (e) { state.textContent = e.message; }
      };
      return h("details", { class: "perm-card", open: opened.has(p.id), ontoggle: (e) => { if (e.target.open) opened.add(p.id); else opened.delete(p.id); } }, h("summary", {}, h("b", {}, p.name), h("span", { class: "muted small" }, `  ${p.folder || "no folder yet"}${p.text ? p.stale ? " · may be out of date" : "" : " · no sheet yet"}`)), text,
        h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: () => send({ text: text.value }, "Saving…") }, "Save"),
          p.folder ? h("button", { type: "button", class: "btn small", onclick: async () => (!p.by_hand || await ask("This replaces your own text. Go on?")) && send({}, "The model is reading the project. This can take a minute…") }, p.text ? "Make it again" : "Make it now") : "",
          h("button", { type: "button", class: "btn small", onclick: async () => { if (!await ask(`Take ${p.name} off the list? Its folder and its chats stay.`)) return; try { const { said } = await api("/api/projects/drop", { id: p.id }); draw(await api("/api/sheets")); tell(said); } catch (e) { state.textContent = e.message; } } }, "Take off the list"), state));
    }), data.projects.length ? "" : h("div", { class: "muted small" }, "No projects yet."));
  api("/api/sheets").then(draw).catch((e) => tell(e.message, true));
  return [box];
}
