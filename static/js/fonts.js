// Which fonts are on this PC (Settings > Appearance). A page may not ask for the list just like that, so two ways: a long list of known names, each one tried out by measuring; and the full list of the browser, after a click and its one question (Edge and Chrome: "queryLocalFonts").
const KNOWN = ["Inter", "Segoe UI", "Segoe UI Variable", "Aptos", "Arial", "Arial Black", "Arial Narrow", "Arial Nova", "Bahnschrift", "Book Antiqua", "Bookman Old Style", "Calibri", "Calibri Light", "Cambria", "Candara", "Century", "Century Gothic", "Century Schoolbook", "Comic Sans MS", "Constantia", "Corbel", "Ebrima", "Franklin Gothic Medium", "Gabriola", "Gadugi", "Garamond", "Georgia", "Georgia Pro", "Gill Sans MT", "Gill Sans Nova", "Impact", "Ink Free", "Leelawadee UI", "Lucida Bright", "Lucida Sans", "Lucida Sans Unicode", "Malgun Gothic", "Microsoft JhengHei", "Microsoft Sans Serif", "Microsoft YaHei", "Mongolian Baiti", "MS Gothic", "Nirmala UI", "Palatino Linotype", "Perpetua", "Rockwell", "Rockwell Nova", "Segoe Print", "Segoe Script", "Sitka Text", "Sylfaen", "Tahoma", "Times New Roman", "Trebuchet MS", "Tw Cen MT", "Verdana", "Verdana Pro", "Yu Gothic",
  "Roboto", "Open Sans", "Lato", "Montserrat", "Noto Sans", "Noto Serif", "Source Sans 3", "Poppins", "Ubuntu", "Atkinson Hyperlegible", "OpenDyslexic", "DejaVu Sans", "Liberation Sans"],
  CODE = ["Consolas", "Cascadia Mono", "Cascadia Code", "Courier New", "Lucida Console", "Lucida Sans Typewriter", "JetBrains Mono", "Fira Code", "Fira Mono", "Source Code Pro", "Hack", "Inconsolata", "IBM Plex Mono", "Roboto Mono", "Ubuntu Mono", "DejaVu Sans Mono", "Liberation Mono"];
const PICTURES = /symbol|wingdings|webdings|marlett|mdl2|fluent icons|emoji|outlook|specialty|extra/i;   // their letters are little pictures: the name would not be readable
const seen = new Map();
let pen = null, all = null;

function width(family, text) { pen ||= document.createElement("canvas").getContext("2d"); pen.font = `72px ${family}`; return pen.measureText(text).width; }

/** Is this font on the PC? With a font that is missing the letters are as wide as those of the one behind it. */
export function there(name) {
  if (!seen.has(name)) seen.set(name, ["monospace", "serif", "sans-serif"].some((back) => width(`"${name}", ${back}`, "mmMwWlli10&Qg") !== width(back, "mmMwWlli10&Qg")));
  return seen.get(name);
}
const even = (name) => Math.abs(width(`"${name}"`, "iiiiiiii") - width(`"${name}"`, "MMMMMMMM")) < 1;   // every letter equally wide: made for code
export const readable = (name) => !PICTURES.test(name);

/** The names for the list. code: only those where every letter is equally wide. */
export function names(code) { return all ? all.filter((n) => !code || (readable(n) && even(n))) : (code ? CODE : KNOWN).filter(there).sort((a, b) => a.localeCompare(b)); }

export const canAsk = () => !all && typeof window.queryLocalFonts === "function";
/** The full list. The browser asks him once; must come from a click. */
export async function askAll() {
  const got = [...new Set((await window.queryLocalFonts()).map((f) => f.family))].filter((n) => /^[\p{L}\p{N}_ .-]{1,60}$/u.test(n)).sort((a, b) => a.localeCompare(b));
  if (!got.length) throw new Error("no fonts");
  for (const n of got) seen.set(n, true);
  all = got;
}
/** Has he said yes before? Then the full list comes without a button. */
export async function allowed() { try { return canAsk() && (await navigator.permissions.query({ name: "local-fonts" })).state === "granted"; } catch { return false; } }
