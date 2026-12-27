// Sizes of the model's memory, the way people say them: 32K instead of 32768 (his word, 12-27 11:52). K = 1,024 tokens, M = 1,024 K.

/** What he typed -> tokens. "32", "32K", "32,768" and "32000" all work; whole K only. "" = nothing or no number in it. */
export function read(text) {
  const m = String(text).trim().replace(/[,\s_]/g, "").match(/^(\d+(?:\.\d+)?)(k|m)?$/i);
  if (!m) return "";
  const n = Number(m[1]), unit = (m[2] || "").toLowerCase();
  const tokens = unit === "m" ? n * 1048576 : unit === "k" || n < 1024 ? n * 1024 : n % 1024 && n % 1000 === 0 ? n / 1000 * 1024 : n;      // 32000 means 32K too
  return n ? Math.max(1, Math.round(tokens / 1024)) * 1024 : 0;
}
/** Tokens -> what stands in the field. */
export const show = (n) => (Number(n) >= 1024 ? `${+(Number(n) / 1024).toFixed(1)}K` : String(n ?? ""));
