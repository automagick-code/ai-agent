// The last three tabs of the Tools page: what waits for you, what was deleted, and what is known about each project.
import { api, h, local } from "./api.js";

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

export function trashTab(tell) {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const draw = (data) => box.replaceChildren(
    h("p", { class: "muted small" }, `Deleted by the agent: ${data.rows.length} item(s), ${size(data.total)}. How long they stay is under Settings, Copies and undo.`),
    h("div", { class: "perm-card" }, data.rows.length ? data.rows.map((r) => h("div", { class: "mem-row" }, h("span", { class: "perm-text" }, r.from + (r.folder ? "\\" : ""),
      h("span", { class: "muted small" }, `  ${when(r.time)} · ${size(r.size)}`)), h("button", { type: "button", class: "btn small", onclick: async () => {
      try { draw(await api("/api/trash", { at: r.at })); } catch (e) { tell(e.message, true); }
    } }, "Put back"))) : h("div", { class: "muted small" }, "The trash is empty.")));
  api("/api/trash").then(draw).catch((e) => tell(e.message, true));
  return [box];
}

export function projectTab(tell) {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const draw = (data) => box.replaceChildren(
    h("p", { class: "muted small" }, "What the model is told about a project in every chat there. It makes the sheet once by itself; your own text is never overwritten."),
    ...data.projects.map((p) => {
      const text = h("textarea", { class: "prompt-box", rows: p.text ? 14 : 3, placeholder: "No sheet yet.", "aria-label": "Sheet of " + p.name });
      text.value = p.text;
      const state = h("span", { class: "muted small" }, p.made ? `${p.by_hand ? "edited by you" : "made"} ${local(p.made)}` + (p.stale ? ` · may be out of date: ${p.stale}` : "") : "");
      const send = async (body, busy) => {
        state.textContent = busy;
        try { draw(await api("/api/sheets", { id: p.id, ...body })); } catch (e) { state.textContent = e.message; }
      };
      return h("div", { class: "perm-card" }, h("div", { class: "row" }, h("b", {}, p.name), h("span", { class: "muted small" }, p.folder || "no folder yet")), text,
        h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: () => send({ text: text.value }, "Saving…") }, "Save"),
          p.folder ? h("button", { type: "button", class: "btn small", onclick: () => (!p.by_hand || confirm("This replaces your own text. Go on?")) && send({}, "The model is reading the project. This can take a minute…") }, p.text ? "Make it again" : "Make it now") : "", state));
    }), data.projects.length ? "" : h("div", { class: "muted small" }, "No projects yet."));
  api("/api/sheets").then(draw).catch((e) => tell(e.message, true));
  return [box];
}


// Tab "Results": what the app kept from finished research / advise / investigate / analyze jobs (core/workplan/results.py).
export function resultsTab(tell) {
  const box = h("div", {}, h("p", { class: "muted small" }, "Loading…"));
  const draw = (data) => box.replaceChildren(
    h("p", { class: "muted small" }, "Kept by the app at the end of jobs that found something out. Later jobs get the best few matches. " + data.rules),
    ...(data.results.length ? data.results.map((r) => h("div", { class: "perm-row" },
      h("div", { class: "perm-text" }, h("b", {}, r.question.slice(0, 160)),
        h("div", { class: "muted small" }, `${r.created_at} · ${r.job} · ${r.project || "no project"}` + (r.replaced_by ? " · replaced by a newer one" : "") + (r.asleep ? " · asleep" : "")),
        h("div", { class: "small" }, r.answer.slice(0, 500))),
      h("button", { class: "btn small", type: "button", onclick: async () => {
        try { draw(await api("/api/results/delete", { id: r.id })); } catch (e) { tell(e.message, true); } } }, "Delete")))
      : [h("p", { class: "muted small" }, "Nothing kept yet.")]));
  api("/api/results").then(draw).catch((e) => tell(e.message, true));
  return box;
}
