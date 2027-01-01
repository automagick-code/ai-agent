// Page Models, Tests: the two windows for his own kinds of work and tests (core/short/own.py).
import { h } from "./api.js";
import { fill } from "./dialog.js";
import { send } from "./tests.js";

const field = (label, control, help = "") => h("label", { class: "tests-field" }, h("span", { class: "small" }, label), control, help ? h("span", { class: "muted small" }, help) : "");
/** Stays open until the app has taken it. */
async function keep(title, rows, label, body) {
  const wrong = h("p", { class: "warn" });
  while (await fill([h("p", {}, h("b", {}, title)), ...rows, wrong], label)) {
    if (await send(body())) return;
    wrong.textContent = document.querySelector(".tests-page .warn")?.textContent || "That did not work.";
  }
}

export function kindForm(k) {
  const name = h("input", { value: k?.name || "", maxlength: 60 }), about = h("input", { value: k?.about || "", maxlength: 300 });
  return keep(k ? "Change this kind of work" : "New kind of work", [field("Name", name), field("What it is about", about)], "Save", () => ({ kind: { id: k?.id, name: name.value, about: about.value } }));
}

export function testForm(d, t) {
  const kind = h("select", {}, d.kinds.filter((k) => !k.eyes).map((k) => h("option", { value: k.id, selected: k.id === t.kind }, k.name))), name = h("input", { value: t.name || "", maxlength: 60 }), text = h("textarea", { rows: 7 }, t.text || "");
  const how = h("select", {}, Object.entries(d.how).map(([id, label]) => h("option", { value: id, selected: id === t.how }, label))), right = h("textarea", { rows: 3 }, t.right || "");
  return keep(t.id ? "Change this test" : "New test", [field("Kind of work", kind), field("Name", name), field("Question", text, "Everything the model needs to know has to stand in it."), field("How the app checks it", how), field("Right answer", right, "With \"contains all of this\": one thing on each line.")], "Save",
    () => ({ test: { id: t.id, kind: kind.value, name: name.value, text: text.value, how: how.value, right: right.value } }));
}
