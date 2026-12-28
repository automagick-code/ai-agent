// Under the message box: what was left out because it was another voice. A click takes it in all the same. The last eight stay here in the page, nowhere else, and are gone when it closes.
import { api, h, $ } from "./api.js";
import { RATE, encode } from "./wav.js";
import { st } from "./opts.js";

let list = [], box = null, sound = null;
const MOST = 8, ENOUGH = 2.5;

/** samples: the piece as it was heard. r: the answer of /api/voice. take(answer, boxBefore): puts it into the box, as if it had been his. */
export function leftOut(samples, r, host, take) {
  for (const [a, b] of r.left || []) list.unshift({ samples: b ? samples.slice(a * RATE, b * RATE) : samples, short: r.short || "", at: new Date() });
  if (!r.left?.length) return;
  list = list.slice(0, MOST);
  draw(host, take);
}

const seconds = (x) => Math.max(1, Math.round(x.samples.length / RATE));
const name = (x) => (x.short ? `"${x.short}", too short to be sure whose voice it was` : `another voice, ${seconds(x)} second${seconds(x) > 1 ? "s" : ""}`);

function draw(host, take) {
  if (!box) $("talkHint").after(box = h("div", { class: "hint left-out" }));
  const open = box.querySelector("details")?.open, drop = (x) => { list = list.filter((y) => y !== x); draw(host, take); };
  const link = (text, onclick, title = "") => h("button", { type: "button", class: "link small", title, onclick }, text);
  const into = async (x, learn) => {
    try {
      const before = host.box(), r = await api("/api/voice", { sound: encode(x.samples), box: before, last: "", all: true });
      drop(x);
      await take(r, before);
      if (learn) { await api("/api/myvoice", { me: encode(x.samples), learn: st.data?.groups.flatMap((g) => g.items).find((i) => i.id === "mine.who")?.value === "mine" }); host.tell("Taken in. It listens to this voice now."); }
    } catch (e) { host.tell(e.message); }
  };
  const buttons = (x) => [link("Listen", () => { sound?.pause(); sound = new Audio(`data:audio/wav;base64,${encode(x.samples)}`); sound.play().catch(() => {}); }), link("Take it in", () => into(x, false)),
    x.samples.length >= ENOUGH * RATE && !x.short ? link("It was me", () => into(x, true), "Takes it in, and goes on with this voice") : ""];
  if (!list.length) return box.replaceChildren();
  box.replaceChildren(h("div", {}, `Left out: ${name(list[0])}. `, buttons(list[0]), link("\u00d7", () => { list = []; draw(host, take); }, "Away with this line")),
    list.length > 1 ? h("details", { open }, h("summary", {}, `${list.length - 1} more before that`), list.slice(1).map((x) => h("div", {}, `${x.at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} ${name(x)}. `, buttons(x)))) : "");
}
