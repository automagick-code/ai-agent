// Pictures in the message box (core/pictures.py): Ctrl+V, a file dragged in, or the button. Each is made smaller here, kept by the app as a file of this chat, and stands above the text until it is sent.
import { api, h, $, link } from "./api.js";

let page = null, set = { on: true, side: 1600, sees: null, others: [] }, work = 0, last = Promise.resolve(), asked = "";
const KINDS = ["image/png", "image/jpeg", "image/webp", "image/gif"], HEAVY = 2_500_000;
const src = (p) => link(`/api/picture?chat=${encodeURIComponent(p.chat)}&name=${encodeURIComponent(p.name)}`);

/** The lines the model's message gets for them; the app puts the pictures themselves in at the very end (core/picture_send.py). */
export const marks = (pics) => (pics || []).map((p) => `[picture ${p.n}: ${p.name} ${p.w}x${p.h}]`).join("\n");
export const withMarks = (text, pics) => [text, marks(pics)].filter(Boolean).join("\n\n");
export const waits = () => work > 0;
/** Until all of them are kept: he may press Enter right after Ctrl+V. */
export const done = () => last;

/** how: { chat(): the open chat, made when there is none; now(): the open chat or nothing; changed(): the row changed, save it; model(): which model is loaded, as text }. */
export function init(how) {
  page = how;
  const pick = h("input", { type: "file", accept: KINDS.join(","), multiple: true, class: "hidden", "aria-hidden": "true", tabindex: "-1" });
  $("picBtn").after(pick);
  $("picBtn").onclick = () => pick.click();
  pick.onchange = () => { add([...pick.files]); pick.value = ""; };
  // everywhere on the chat page, not only in the box: after a click beside it Ctrl+V has to work too. Text that came along wins: a cell of a table brings a picture of itself
  document.addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
    if (!here() || !files.length || e.clipboardData.getData("text/plain").trim() || (e.target !== $("input") && e.target.closest?.("input, textarea, select, [contenteditable], dialog"))) return;
    e.preventDefault();
    add(files);
  });
  const area = $("view-chat"), brings = (e) => set.on && e.dataTransfer?.types.includes("Files");
  area.addEventListener("dragover", (e) => { if (brings(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; $("composer").classList.add("dropping"); } });
  area.addEventListener("dragleave", (e) => { if (!area.contains(e.relatedTarget)) $("composer").classList.remove("dropping"); });
  area.addEventListener("drop", (e) => { $("composer").classList.remove("dropping"); if (brings(e)) { e.preventDefault(); add([...e.dataTransfer.files]); } });
  look();
}
const here = () => set.on && !$("view-chat").classList.contains("hidden") && !document.querySelector("dialog[open]");

/** What the app says now: switched on, and can the loaded model see? */
export async function look() {
  try { set = await api("/api/pictures"); } catch { return; }
  $("picBtn").classList.toggle("hidden", !set.on);
  draw();
}
/** Another model was loaded, or he comes back to the chat. */
export function model(key) { if (key !== asked) { asked = key; look(); } }

// ---------- one picture ----------
/** Its longest side at most set.side. A very long one (a whole page) stays bigger, else nobody can read it. PNG keeps letters sharp; a photo as PNG is heavy, so that one becomes a JPEG. */
async function smaller(file) {
  let shot;
  try { shot = await createImageBitmap(file); } catch { throw new Error("That is no picture the app can use. It takes PNG, JPEG, WebP and GIF."); }
  const by = Math.min(1, Math.max(set.side / Math.max(shot.width, shot.height), Math.sqrt(set.side * set.side * 0.56 / (shot.width * shot.height))), 8000 / Math.max(shot.width, shot.height));
  const canvas = h("canvas", { width: Math.max(1, Math.round(shot.width * by)), height: Math.max(1, Math.round(shot.height * by)) }), pen = canvas.getContext("2d");
  pen.fillStyle = "#fff"; pen.fillRect(0, 0, canvas.width, canvas.height);      // see-through parts would be black for the model
  pen.imageSmoothingQuality = "high"; pen.drawImage(shot, 0, 0, canvas.width, canvas.height);
  shot.close();
  const as = (kind) => new Promise((ok, no) => canvas.toBlob((b) => (b ? ok(b) : no(new Error("The picture could not be read."))), kind, 0.92));
  let out = await as(file.type === "image/jpeg" ? "image/jpeg" : "image/png");
  if (out.size > HEAVY && out.type === "image/png") out = await as("image/jpeg");
  return out;
}
const text64 = (blob) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.slice(r.result.indexOf(",") + 1)); r.onerror = () => no(new Error("The picture could not be read.")); r.readAsDataURL(blob); });

function add(files) {
  const good = files.filter((f) => KINDS.includes(f.type)), chat = good.length ? page.chat() : null;
  said(good.length < files.length ? "Only pictures can go in here: PNG, JPEG, WebP or GIF." : "");
  if (!good.length) return;
  work += good.length; draw();
  last = last.then(async () => {                       // one after the other, so they keep their order
    for (const f of good) {
      try { const got = await api("/api/pictures", { chat: chat.id, data: await text64(await smaller(f)) }); (chat.draft ||= []).push({ chat: chat.id, ...got }); } catch (e) { said(e.message); }
      work--; draw(); page.changed();
    }
  });
  look();
  $("input").focus();
}

// ---------- above the text ----------
let wrong = "";
const said = (text) => { wrong = text; draw(); };
/** Those that wait in the box of the open chat. */
export const waiting = () => page?.now()?.draft || [];
/** They go out with the message. chat, only: when it took a moment to send them, he may look at another chat now, or have put in one more. */
export function take(chat = page.now(), only = null) {
  const pics = only || chat?.draft || [], rest = (chat?.draft || []).filter((p) => !pics.includes(p));
  if (chat) { if (rest.length) chat.draft = rest; else delete chat.draft; }
  wrong = ""; draw();
  return pics;
}

export function draw() {
  if (!page) return;
  const pics = waiting(), c = page.now(), out = async (p) => { c.draft = c.draft.filter((x) => x !== p); draw(); page.changed(); api("/api/pictures", { chat: p.chat, drop: p.name }).catch(() => {}); };
  const blind = pics.length && set.sees === false ? `The loaded model can not see pictures. You can send it all the same; the model is told that there is a picture it can not see.${set.others.length ? ` On this PC these can see: ${set.others.join(", ")}.` : ""}` : "";
  $("pics").replaceChildren(...pics.map((p) => h("span", { class: "pic" }, thumb(p), h("button", { type: "button", class: "pic-x", title: "Take it out", "aria-label": `Take picture ${p.n} out`, onclick: () => out(p) }, "✕"))),
    ...Array.from({ length: work }, () => h("span", { class: "pic wait", role: "status", "aria-label": "The picture is being put in" })), wrong || blind ? h("div", { class: "pic-note small warn", role: "status" }, wrong || blind) : "");
  $("pics").classList.toggle("hidden", !$("pics").childNodes.length || !(pics.length || work || wrong));
}

// ---------- in the chat ----------
const thumb = (p) => h("button", { type: "button", class: "pic-open", title: `Picture ${p.n}, ${p.w} x ${p.h}. Click: large`, "aria-label": `Picture ${p.n}, show it large`, onclick: () => large(p) },
  h("img", { src: src(p), alt: `Picture ${p.n}`, width: p.w, height: p.h, loading: "lazy", onerror: (e) => e.target.closest("button").replaceWith(h("span", { class: "muted small" }, "This picture is not there any more.")) }));
export const row = (pics) => h("div", { class: "msg-pics" }, pics.map(thumb));

function large(p) {
  const box = h("dialog", { class: "pic-large", "aria-label": `Picture ${p.n}` }, h("img", { src: src(p), alt: `Picture ${p.n}` }), h("button", { type: "button", class: "btn small", onclick: () => box.close() }, "Close"));
  box.addEventListener("close", () => box.remove());
  box.addEventListener("click", (e) => { if (e.target.tagName !== "BUTTON") box.close(); });
  document.body.append(box);
  box.showModal();
}
/** The chat is deleted, its pictures too. */
export const forget = (chat) => api("/api/pictures", { chat, all: true }).catch(() => {});
