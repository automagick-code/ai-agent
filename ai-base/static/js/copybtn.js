// Copy button under a chat message. A ```text block (help request) is copied without the rest.
import { h } from "./api.js";

export function copyButton(content) {
  const block = content.match(/```text\n([\s\S]*?)\n```/);
  const button = h("button", { type: "button", class: "btn small", onclick: () => {
    navigator.clipboard.writeText(block ? block[1] : content).then(() => (button.textContent = "Copied"), () => (button.textContent = "Copy failed"));
  } }, "Copy");
  return button;
}
