// Convert chat messages to API history, enriching assistant messages with tool results.
// So the model can remember what it already did in a reply.

export function toHistory(messages) {
  // Last item should be the assistant reply being built — exclude it from history.
  const history = [];
  for (let i = 0; i < messages.length - 1; i++) {
    const m = messages[i];
    if (m.role === "assistant" && m.tools && m.tools.length > 0) {
      // Attach tool results to content
      const toolLines = m.tools.slice(-10).map(t =>
        `- ${t.name} ${t.detail} -> ${t.ok ? "ok" : "failed"}: ${(t.result || "").slice(0, 300)}`
      );
      history.push({
        role: "assistant",
        content: m.content + "\n\n[Tools already run in that reply]\n" + toolLines.join("\n"),
      });
    } else {
      history.push({ role: m.role, content: m.content || "" });
    }
  }
  return history;
}
