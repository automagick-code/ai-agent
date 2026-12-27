// The box "When a chat gets long" on the Roles page: when older messages are cut, how far, and what the model got last.
import { api, h } from "./api.js";

async function showSent() {
  let text = "";
  try { text = (await api("/api/lastsent")).text; } catch (e) { text = e.message; }
  const box = h("dialog", { class: "seen" });
  box.append(h("div", { class: "row", style: "justify-content:space-between" }, h("b", {}, "The last request sent to the model (any chat)"),
    h("button", { class: "link", type: "button", onclick: () => box.close() }, "Close ✕")), h("pre", {}, text));
  box.onclick = (e) => { if (e.target === box) box.close(); };
  box.onclose = () => box.remove();
  document.body.append(box);
  box.showModal();
}

function slider(label, value, min, max, save) {
  const input = h("input", { type: "range", min, max, value: String(value), "aria-label": label }), shown = h("b", {}, value + "%");
  input.oninput = () => { shown.textContent = input.value + "%"; };
  input.onchange = () => save(Number(input.value));
  return h("div", { class: "row" }, label + " ", input, shown, " full");
}

export async function drawLong(spot, body) {
  let s;
  try { s = await api("/api/long-chats", body); } catch (e) { return spot.replaceChildren(h("p", { class: "warn" }, e.message)); }
  const save = (change) => drawLong(spot, change);
  spot.replaceChildren(h("div", { class: "card-box" }, h("b", {}, "When a chat gets long"),
    h("div", { class: "muted small" }, "When the model's memory for a chat is this full, the oldest part is dropped, down to about a third, in one piece. Nothing is summed up. The plan, your own words for the open step and what was found out stay with the model, and all of it stays on this PC and can be searched."),
    slider("Act at", s.trim_at, "30", "95", (v) => save({ trim_at: v })),
    h("div", { class: "row" }, h("button", { class: "btn small", type: "button", onclick: showSent }, "What the model got last"))));
}
