// Page "Videos" (core/video): the switch, ffmpeg, one folder and what to do with it, how far it is. The lists below stand in videos_lists.js.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head, row, st } from "./opts.js";
import { copiesBox, planBox, videosBox, listsBox, forgetLists, freshLists } from "./videos_lists.js";

let s = null, sees = null, form = { folder: null, alike: false, videos: false, to: "", wish: "" }, timer = 0, draw = () => {}, say = () => {};
export const forgetVideos = () => { s = null; sees = null; forgetLists(); };
export const button = (label, onclick, more = "", off = false) => h("button", { type: "button", class: "btn small " + more, disabled: off, onclick }, label);
const here = () => document.querySelector("#view-tools:not(.hidden) [data-videos]");

export function videosTab(redraw, tell, settings) {
  draw = redraw; say = tell;
  if (!s) { load(); return [...settings, h("p", { class: "muted small" }, "Loading\u2026")]; }
  const on = st.data.groups.find((g) => g.id === "video").items.find((x) => x.id === "video.on").value;
  if (on !== s.on) { s.on = on; load(); }              // he has just moved the switch
  const busy = Boolean(s.job?.running), part = [settings.filter(Boolean).pop()];
  part[0].dataset.videos = "1";
  part[0].append(...needs(busy));
  if (!s.on) return part;
  return [...part, ...work(busy), ...copiesBox(s, act, redraw, tell), ...planBox(s, act, redraw), ...videosBox(redraw, tell), ...listsBox(busy, redraw, tell, (got) => { s = got; watch(); })];
}

async function load() {
  try { s = await api("/api/video"); form.folder ??= s.folder; } catch (e) { return say(e.message, true); }
  draw(); watch();
  if (sees === null) api("/api/video/sees").then((d) => { sees = d.sees; draw(); }).catch(() => {});
}

/** While something runs: how far it is, every second, without drawing the page anew (what he types stays). */
function watch() {
  clearTimeout(timer);
  if (!s || !(s.job?.running || s.ffmpeg.running)) return;
  timer = setTimeout(async () => {
    if (!here()) return;
    try { s = await api("/api/video"); } catch { return watch(); }
    if (s.job?.running || s.ffmpeg.running) { paint(); watch(); } else { freshLists(); draw(); }
  }, 1000);
}
function paint() {
  const now = document.querySelector("[data-now]"), bar = document.querySelector("[data-bar]"), get = document.querySelector("[data-get]");
  if (now && s.job) now.textContent = s.job.text;
  if (bar && s.job) { bar.value = s.job.part || 0; bar.classList.toggle("hidden", s.job.part == null); }
  if (get) get.textContent = s.ffmpeg.text;
}

export async function act(body) {
  try { s = await api("/api/video", body); say(""); watch(); return true; } catch (e) { say(e.message, true); return false; }
}

function needs(busy) {
  const f = s.ffmpeg, get = async (what) => { try { s = await api("/api/video/ffmpeg", { do: what }); say(""); watch(); } catch (e) { say(e.message, true); } };
  const text = f.running ? h("span", { "data-get": "1" }, f.text) : f.ready ? `Here${f.tag ? ", version " + f.tag : ", it was on this PC already"}.` : h("span", {}, "Measures, cuts and joins videos. Free (GPLv3), about 110 MB, from ", h("a", { href: "https://" + f.from, target: "_blank", rel: "noopener" }, f.from), ". Checked by its fingerprint, kept in the app's own folder. Finding copies works without it.");
  const line = (name, help, more = "") => h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, name), h("div", { class: "muted small" }, help)), h("span", { class: "answer-wrap" }, more));
  return [line("ffmpeg", text, f.running ? button("Stop", () => get("stop")) : !f.ready ? button("Get ffmpeg", () => get("get"), "primary") : f.own ? button("Remove", async () => await ask("Remove ffmpeg?\nYour videos and clips stay. You can get it again.") && get("remove"), "", busy) : ""),
    f.error ? h("div", { class: "warn small" }, f.error) : "",
    ...(s.on ? [line("Hears what is said", s.listens ? `With ${s.listens}${/\.en/.test(s.listens) ? ", English only. Others: page Voice" : ""}.` : "No listening model is here. Get one on the page Voice."),
      line("Sees pictures", sees === null ? "Looking\u2026" : sees ? "The loaded model can see." : s.model ? "The loaded model can not see; summaries go by what is said." : "No model is loaded. Without one there are no summaries.")] : [])];
}

function work(busy) {
  const input = (key, hint, label) => h("input", { type: "text", value: form[key] || "", placeholder: hint, "aria-label": label, autocomplete: "off", oninput: (e) => { form[key] = e.target.value; } });
  const folder = input("folder", "For example D:\\Videos", "The folder"), tick = (key, text) => h("label", { class: "voice-model" }, h("input", { type: "checkbox", checked: form[key], onchange: (e) => { form[key] = e.target.checked; } }), h("span", {}, text));
  const pick = (box, key) => button("Folder\u2026", async () => { try { const { path } = await api("/api/pick-folder", {}); if (path) box.value = form[key] = path; } catch (e) { if (!/cancelled/.test(e.message)) say(e.message, true); } });
  const go = (body) => act({ folder: form.folder, ...body }), to = input("to", "The same folder, when empty", "Where the sorted folders go");
  const j = s.job, off = busy, no = off || !s.ffmpeg.ready;
  return [head("What shall it do?", "", "One thing at a time. It goes on when you leave this page. Stopped or interrupted, it goes on from where it was: what is known of a file is kept."),
    h("div", { class: "perm-card" },
      row("Folder", "With everything in it.", h("span", { class: "answer-wrap wide" }, folder, pick(folder, "folder"))),
      row("Find copies", "Compares files by their content, not by their names, and finds whole folders that are copies of others. Files of any kind. Nothing is deleted. \"Also similar videos\" looks for videos that were saved again in another size or format: that is a guess and is marked as one.",
        h("span", { class: "answer-wrap" }, tick("videos", "Only videos"), tick("alike", "Also similar videos"), button("Find copies", () => go({ do: "copies", videos: form.videos, alike: form.alike }), "primary", off))),
      row("Look at the videos", "Measures every video, writes down what is said, looks at some pictures, and writes a title, a summary and the topics. An hour of video takes several minutes or more, so a big folder is something for the night. While a chat works it waits.",
        button("Look at the videos", () => go({ do: "look" }), "primary", no)),
      row("Sort them", "Makes a table of which video goes into which folder, from the summaries. You look at it first; nothing is moved before you press Move.", h("span", { class: "answer-wrap wide" }, input("wish", "For example: by machine", "How to sort"), button("Make a table", () => go({ do: "sort", to: form.to, wish: form.wish }), "primary", off || !s.model))),
      row("Sort into", "", h("span", { class: "answer-wrap wide" }, to, pick(to, "to"))),
      j ? h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, j.name), busy ? h("div", { class: "muted small", "data-now": "1" }, j.text) : h("div", { class: j.error ? "warn small" : "small", style: "white-space: pre-line; overflow-wrap: anywhere" }, short(j.error || j.said)),
        busy ? h("progress", { max: 1, value: j.part || 0, "data-bar": "1", class: j.part == null ? "hidden" : "", style: "width: 100%", "aria-label": "How far it is" }) : ""), busy ? button("Stop", () => act({ do: "stop" })) : "") : "",
      s.open.length && !busy ? row("Not finished", `${s.open.join(", ")}`, button("Go on", () => act({ do: "look", folders: s.open }), "primary", no)) : "",
      s.undo && !busy ? row("Moved files", "Puts the files of the last sorting back where they were.", button("Undo", () => act({ do: "undo" }))) : "")];
}
const short = (text) => { const lines = String(text).split("\n"); return lines.length > 6 ? lines.slice(0, 6).join("\n") + "\n\u2026" : lines.join("\n"); };
