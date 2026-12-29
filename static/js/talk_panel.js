// Talking without the mouse, the rows on the page Voice. The work is done in talk.js.
import { h } from "./api.js";
import { row } from "./opts.js";
import { chooser, keeper, paint, start, stop } from "./talk.js";

/** The part of the window "Speaking and listening". */
export function panel() {
  setTimeout(paint);
  const top = [row("Listen", "The same as the headphones in the chat. It goes on when you use another program, as long as this window is open.", h("input", { type: "checkbox", class: "switch talk-on", role: "switch", "aria-label": "Listen", onchange: (e) => (e.target.checked ? start() : stop()) })),
    row("Your words go", "\"To the agent\": into the message box of the chat. \"Where my cursor is\": click into a text box of any program and talk; the text is typed there after each pause. By voice, alone or after the wake words: \"change to cursor mode\", \"agent mode\", \"pin mode\", \"microphone mode\"; also \"dictate anywhere\" and \"talk to the agent\" (or \"hey agent\"). Nothing is sent before you say \"send it\" or \"press enter\". \"Scratch that\" and \"change lama to llama\" work on what it has typed since your last click. A program that runs as administrator takes no text.", chooser()),
    row("Keep one window", "Your words go on into one window while you click through another program: click into its text box and say \"stay here\", or click this button and it takes the window you used last. Or say its name: \"pin Claude\". When your hands rest for half a second, that window comes to the front for a moment, takes the text, and you are back where you were. \"Unpin\" or a second click ends it.", keeper("Pin the window I used last"))];
  const shown = h("b", {}, localStorage.getItem("voicePause") || "1.1");
  return [...top, row("Pause before it is written down", "Counts while you talk without the mouse. It only decides when a piece of what you said is put into the box. It never sends, and it never ends the listening: that is \"Go to sleep after\" below. Shorter = your words come sooner; when you go on after a short stop, the sentence is listened to once more as one and put right. The microphone button (dictation) has no pause at all: it listens until you click it again.",
    h("span", { class: "answer-wrap" }, h("input", { type: "range", min: .2, max: 10, step: .1, value: shown.textContent, "aria-label": "Pause before it is written down", oninput: (e) => { shown.textContent = e.target.value; try { localStorage.setItem("voicePause", e.target.value); } catch { /* usual */ } } }), h("span", {}, shown, " seconds")))];
}
