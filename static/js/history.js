// Convert chat messages to API history, enriching assistant messages with tool results.
// So the model can remember what it already did in a reply.

import { withMarks } from "./pictures.js";
import { forModel } from "./job_run.js";

export function toHistory(messages) {
  // Last item should be the assistant reply being built — exclude it from history.
  const history = [];
  for (let i = 0; i < messages.length; i++) {
    const m = messages[i];
    if (m.run) { history.push({ role: "assistant", content: forModel(m, m === messages.findLast((x) => x.run)) }); continue; }
    const tools = m.parts ? m.parts.filter((p) => p.kind === "tool") : m.tools || [];
    if (m.role === "assistant" && tools.length > 0) {
      // Attach tool results to content
      const toolLines = tools.slice(-10).map(t =>
        `- ${t.name} ${t.detail} -> ${t.ok ? "ok" : "failed"}: ${(t.result || "").slice(0, 300)}`
      );
      history.push({
        role: "assistant",
        content: m.content + "\n\n[Tools already run in that reply]\n" + toolLines.join("\n"),
      });
    } else {
      history.push({ role: m.role, content: withMarks(m.content || "", m.pics) + (m.role === "user" && m.note ? m.note : "") });      // note: which dictated words are not sure (doubts.js)
    }
  }
  return history;
}
