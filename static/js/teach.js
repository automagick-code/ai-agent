// "Teach a job": he does a job once, the app writes down each thing he does as a sentence, and the model makes a job flow of it (core/teach.py, web/api_teach.py).
// The red sign stands in every page while it watches. The rest stands on the page Jobs, Job flows: what was seen, the questions, the flow.
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { head } from "./opts.js";
import * as nav from "./nav.js";

let now = null, sign = null, beat = null, page = { redraw() {}, tell() {}, fresh() {} }, form = null, asked = false;      // form: what he has changed and not sent yet
const button = (label, onclick, more = "") => h("button", { type: "button", class: "btn small " + more, onclick }, label);
const HELP = "Do the job once, the way you always do it. Each click and each text becomes a sentence that the agent can follow later, with the mouse and keyboard or the fastest way, as you have set it. Say or write why you do something: that helps it most. "
  + "Passwords are never written down. It watches only between Start and Done, nothing leaves this PC, and it pauses by itself after ten minutes without a click. A program that runs as administrator can not be watched.";

function took(got) {
  const was = now; now = got;
  if (JSON.stringify(was?.draft) !== JSON.stringify(got.draft)) form = null;
  paint();
  clearTimeout(beat);
  if (got.running || got.draft?.state === "busy") beat = setTimeout(look, 1000);
  if (Boolean(was?.running) !== got.running || JSON.stringify(was?.draft) !== JSON.stringify(got.draft)) page.redraw();
}
const look = () => api("/api/teach").then(took).catch(() => { clearTimeout(beat); if (now?.running) beat = setTimeout(look, 3000); });
async function send(body, tell = page.tell) { try { took(await api("/api/teach", body)); return true; } catch (e) { tell(e.message, true); return false; } }

/** The red sign. It is made once and then only its words change, so that a remark he is writing stays. */
function paint() {
  if (!now?.running) { sign?.remove(); sign = null; return; }
  if (!sign) {
    const note = h("input", { type: "text", placeholder: "Why do you do this? (or just say it)", "aria-label": "A remark for the lesson", onkeydown: (e) => { if (e.key === "Enter" && note.value.trim()) { send({ say: note.value }); note.value = ""; } } });
    sign = h("div", { class: "teach-sign", role: "status" }, h("div", { class: "row wrap" }, h("span", { class: "teach-dot" }), h("b", { class: "teach-what" }), h("span", { class: "grow" }),
      h("button", { type: "button", class: "btn small teach-pause", onclick: () => send({ pause: !now.paused }) }), button("Done", done, "primary"), button("Throw away", away)), h("div", { class: "small teach-last" }), note);
    document.body.append(sign);
  }
  sign.classList.toggle("paused", now.paused);
  sign.querySelector(".teach-what").textContent = now.paused ? "Paused" : `Watching you${now.name ? `: ${now.name}` : ""}`;
  sign.querySelector(".teach-pause").textContent = now.paused ? "Go on" : "Pause";
  sign.querySelector(".teach-last").textContent = now.last ? `${now.count}. ${now.last}` : "Now do the job. Each thing you do shows up here.";
}
async function done() { if (await send({ stop: true }) && now.draft) nav.show("Jobs", "Job flows"); }
async function away() { if (await ask("Throw this lesson away?", "Throw away")) await send({ drop: true }); }

/** By voice: "watch me", "done teaching". */
export async function said(what, name, tell) {
  if (what === "taught") { if (!now?.running) await look(); return now?.running ? done() : tell("No lesson runs."); }
  if (await send({ start: name || "" }, tell)) tell("I am watching. Say why you do things, and \"done teaching\" at the end.");
}

/** The top of the page Job flows. */
export function teachPart(redraw, tell, fresh) {
  page = { redraw, tell, fresh };
  if (!asked) { asked = true; look(); }
  const d = now?.draft;
  if (now?.running) return [head("Teach a job", "", HELP), h("div", { class: "perm-card pad" }, "It is watching. The red sign shows the last thing it saw. Press Done there when the job is finished.")];
  if (!d) {
    const name = h("input", { placeholder: "Name, such as: weekly report", "aria-label": "Name of the job", maxlength: 60 });
    return [head("Teach a job", "", HELP), h("div", { class: "perm-card pad" }, h("div", { class: "row wrap" }, name, button("Teach a job", () => send({ start: name.value }), "primary"), h("span", { class: "muted small" }, "You do it once, it watches and learns the steps.")))];
  }
  form ||= { name: d.name, lines: d.lines.map((x) => ({ ...x })), answers: (d.questions || []).map((q) => q.a), text: d.text || "" };
  const name = h("input", { value: form.name, placeholder: "Name, such as: weekly report", "aria-label": "Name of the job", maxlength: 60, oninput: (e) => { form.name = e.target.value; } });
  const body = { lines: seen, questions, text: flow, busy: () => [h("div", { class: "muted" }, "The model is reading what you did. This takes a moment.")] }[d.state](d);
  return [head("Teach a job", button("Throw away", away), HELP), h("div", { class: "perm-card pad teach-form" }, d.state === "busy" ? "" : h("div", { class: "row wrap" }, name), d.said ? h("div", { class: "muted small" }, d.said) : "", ...body)];
}

const seen = () => [h("div", {}, "This is what it saw. Change a line, or take out what does not belong to the job."),
  h("ol", { class: "teach-lines" }, form.lines.map((x) => h("li", { class: x.said ? "said" : "" }, h("input", { value: x.text, "aria-label": x.said ? "What you said" : "Step", title: x.said ? "What you said" : "", oninput: (e) => { x.text = e.target.value; } }),
    h("button", { type: "button", class: "btn small", title: "Take this line out", "aria-label": "Take this line out", onclick: () => { form.lines.splice(form.lines.indexOf(x), 1); page.redraw(); } }, "\u00d7")))),
  h("div", { class: "row" }, button("Go on", () => send({ name: form.name, lines: form.lines }), "primary"), h("span", { class: "muted small" }, "The loaded model reads it and may ask you something."))];

const questions = (d) => [d.questions.map((q, i) => h("label", { class: "teach-q" }, h("span", {}, q.q), h("input", { value: form.answers[i] || "", placeholder: "Leave it empty to skip", oninput: (e) => { form.answers[i] = e.target.value; } }))),
  h("div", { class: "row" }, button("Write the job flow", () => send({ name: form.name, answers: form.answers }), "primary"), button("Back to the steps", () => send({ back: true })))];

const flow = () => [h("textarea", { rows: 18, "aria-label": "The job flow", style: "width:100%", oninput: (e) => { form.text = e.target.value; } }, form.text),
  h("div", { class: "row" }, button("Keep it", async () => { if (await send({ name: form.name, keep: form.text })) page.fresh(); }, "primary"), button("Back to the steps", () => send({ back: true })), h("span", { class: "muted small" }, "Later: \"do the flow\" and its name, or Start it below."))];

look();                                                  // a lesson goes on when the page is loaded again
