// Page "Lessons" (core/lessons.py): what the model learned, in words. Its proposals stand on top until he says keep or no. And what is missing for the sandbox (core/box.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { info } from "./opts.js";

const seen = new Set();                                 // projects whose lessons he unfolded
let d = null, draft = null, box = null;
export const forgetLessons = () => { d = null; box = null; };
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);

export function lessonsTab(redraw, tell, settings) {
  const send = async (body) => { try { d = await api("/api/lessons", body); tell(""); redraw(); return true; } catch (e) { tell(e.message, true); return false; } };
  if (!d) { api("/api/lessons").then((got) => { d = got; redraw(); }).catch((e) => tell(e.message, true)); return [...settings, h("p", { class: "muted small" }, "Loading\u2026")]; }
  const editor = () => {
    const input = (key, hint) => h("input", { value: draft[key] || "", placeholder: hint, "aria-label": hint, style: "width:100%", oninput: (e) => { draft[key] = e.target.value; } });
    return h("div", { class: "perm-card pad" }, input("topic", "Topic, three to six words"), input("when", "When it counts: words of such jobs, with commas, such as: download a video, yt-dlp"),
      h("textarea", { rows: 5, maxlength: 700, style: "width:100%", "aria-label": "Text", placeholder: "What goes wrong, and what works", oninput: (e) => { draft.text = e.target.value; } }, draft.text || ""),
      h("div", { class: "row" }, button("Keep", async () => { const put = draft; draft = null; if (!await send({ put })) { draft = put; redraw(); } }, "primary"), button("Cancel", () => { draft = null; redraw(); })));
  };
  const one = (r) => draft?.id === r.id ? editor() : h("div", { class: "perm-row" + (r.on || r.waits ? "" : " off") }, h("div", { class: "perm-text" }, h("b", {}, r.topic), info(`Counts for: ${r.when}. From ${r.by}, ${new Date(r.at * 1000).toLocaleDateString()}.` + (r.used ? ` Went along ${r.used} times.` : r.waits ? "" : " Not used yet.")), h("div", { class: "small" }, r.text), r.old ? h("div", { class: "muted small" }, h("b", {}, "Takes the place of: "), r.old) : "",
    r.weak ? h("div", { class: "warn small" }, `It does not seem to help: in ${r.wrong} of ${r.used} jobs things went wrong all the same. It goes by itself at the next start.`) : r.idle ? h("div", { class: "muted small" }, "Not used for two months. It can go.") : ""),
  h("span", { class: "answer-wrap" }, r.waits ? button("Keep", () => send({ id: r.id, keep: true }), "primary") : h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: r.on, onchange: (e) => send({ id: r.id, on: e.target.checked }) }), h("span", {}, "On")),
    button("Change", () => { draft = { id: r.id, topic: r.topic, when: r.when, text: r.text }; redraw(); }), button(r.waits ? "No" : "Remove", async () => (r.waits || await ask(`Remove "${r.topic}"?`)) && send({ id: r.id, drop: true }))));
  const waits = d.rows.filter((r) => r.waits), kept = d.rows.filter((r) => !r.waits);
  return [...settings, ...(waits.length ? [h("h1", {}, `Shall it keep this? (${waits.length})`), h("div", { class: "perm-card" }, waits.map(one))] : []),
    h("div", { class: "page-head tools-head" }, h("h1", {}, `Lessons (${kept.length})`), draft ? "" : button("Write one", () => { draft = { topic: "", when: "", text: "" }; redraw(); })),
    draft && !draft.id ? editor() : "", ...[...new Set(kept.map((r) => r.of).filter(Boolean))].sort().map((name) => h("details", { class: "perm-card", open: seen.has(name), ontoggle: (e) => (e.target.open ? seen.add(name) : seen.delete(name)) }, h("summary", {}, `Only in the project ${name} (${kept.filter((r) => r.of === name).length})`), kept.filter((r) => r.of === name).map(one))),
    h("div", { class: "perm-card" }, kept.length ? kept.filter((r) => !r.of).map(one) : h("div", { class: "muted small pad-y" }, "None yet. Say \"learn this\" in a chat, or wait for a job in which something went wrong."))];
}

/** Under the switches of the sandbox: is there something it can run in? */
export function boxState(redraw, settings) {                // settings: its card with the switches; what it needs stands in the same card (12-27 08:41)
  if (!box) { api("/api/box").then((got) => { box = got; redraw(); }).catch(() => {}); return settings.filter(Boolean).pop(); }
  const again = async () => { box = await api("/api/box?fresh=1"); redraw(); }, act = (what) => async () => { try { box = await api("/api/box", { do: what }); } catch (e) { box = { ...box, said: e.message }; } redraw(); };
  if (box.busy) setTimeout(again, 3000);
  const line = (name, why, more) => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, name), h("div", { class: "muted small" }, why || "Ready.")), h("span", { class: "answer-wrap" }, why ? more : ""));
  const card = settings.filter(Boolean).pop();
  card.append(line("Linux, through Docker", box.busy || box.linux, box.tool ? (box.busy ? "" : button("Get the image", act("pull"), "primary")) : h("a", { class: "btn small primary", href: "https://www.docker.com/products/docker-desktop/", target: "_blank", rel: "noopener" }, "Page of Docker Desktop")),
    line("Windows, through Windows Sandbox", box.windows, button("Open Windows' list", act("features"), "primary")), box.said ? h("div", { class: "warn small" }, box.said) : "", h("div", { class: "row" }, button("Look again", again)));
  return card;
}
