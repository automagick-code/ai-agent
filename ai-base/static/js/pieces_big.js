// Pieces page: the few big pieces a newcomer sees first, their icons, and a good example for every piece's text field.

const svg = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
export const ICONS = {
  find: svg('<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>'), decide: svg('<path d="M12 21v-8M12 13 5 6M12 13l7-7M5 11V6h5M14 6h5v5"/>'),
  ask: svg('<path d="M4 4h16v12h-8l-5 4v-4H4z"/><path d="M12 7v3M12 13v.01"/>'), make: svg('<path d="M14 6a4.5 4.5 0 0 0 5.6 5.6L11 20a2.8 2.8 0 0 1-4-4l8.4-8.4z"/><path d="M14 6l3-3 4 4-3 3"/>'),
  fix: svg('<path d="M12 3v3M5 9l3 2M19 9l-3 2M4 15h4M20 15h-4"/><rect x="8" y="7" width="8" height="13" rx="4"/>'), write: svg('<path d="M6 3h8l5 5v13H6z"/><path d="M9 12h7M9 16h7"/>'),
  each: svg('<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>'), tell: svg('<path d="M4 10v4h4l7 5V5L8 10z"/><path d="M18.5 9a4 4 0 0 1 0 6"/>'),
  check: svg('<path d="m4 13 5 5L20 6"/>'), loop: svg('<path d="M20 11a8 8 0 0 0-14-4L4 9M4 13a8 8 0 0 0 14 4l2-2M4 4v5h5M20 20v-5h-5"/>'), flow: svg('<rect x="4" y="3" width="16" height="6" rx="1.5"/><rect x="4" y="15" width="16" height="6" rx="1.5"/><path d="M12 9v6"/>'),
  tool: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>') };

/** what: the words it starts with, so a new piece is right at once. */
export const BIG = [
  { name: "research_and_decide", icon: "find", say: "Looks it up on the web, checks the facts and picks the best.", what: "{what}" },
  { name: "choose", icon: "decide", say: "Compares what is known and picks one, with reasons.", what: "what is best for {what}" },
  { name: "ask_user", icon: "ask", say: "Asks you something and waits for your answer.", what: "Is this right? Yes, or what has to change." },
  { name: "build_and_test", icon: "make", say: "Makes or changes a program and tests it until it works.", what: "{what}" },
  { name: "fix_job", icon: "fix", say: "Finds out why something is broken and repairs it.", what: "{what}" },
  { name: "write_file", icon: "write", say: "Puts it in a file that you can open.", what: "a clear report about {what}" },
  { name: "box:each", icon: "each", say: "Splits a big job into parts and does the same for each part." },
  { name: "tell_user", icon: "tell", say: "Tells you the result in plain words.", what: "the result in plain words: {what}" },
];
const BY = Object.fromEntries(BIG.map((b) => [b.name, b]));
export const bigOf = (name) => BY[name];

/** The icon of a piece: its own, or that of its group. */
export const iconOf = (card, name = card?.name) => BY[name]?.icon || { list_parts: "each" }[name] || { find: "find", decide: "decide", make: "write", check: "check", ask: "ask", tool: "tool", flow: "flow" }[card?.group] || "make";

const EXAMPLE = { research_and_decide: "the best voice program for my PC", choose: "which one is best for a small room", ask_user: "Which folder should I use?", build_and_test: "a print button on the order page",
  fix_job: "the print button does nothing", write_file: "a short report about what was found, as REPORT.md", tell_user: "what was found and what to do next", find_in_files: "where the loan period is set", explain: "why the date is wrong",
  search_web: "prices of 12 TB hard drives", check_facts: "the prices and the shop names", plan_work: "how to add a print button", change_files: "set the loan period to 21 days", write_tests: "tests for the new print button",
  list_parts: "the parts of the new shop page", bug_hunt: "the test that still fails", draft: "a short message to the team about the new rule", run_script: "tools/report.py with last month's data" };
export const example = (name) => EXAMPLE[name] || "last month's report";
/** The words a new piece starts with. In a "do for each" box it is about the part. */
export const firstWords = (card, inEach) => (!card?.in.what ? "" : (BY[card.name]?.what || "{what}").replace("{what}", inEach ? "{item}" : "{what}"));
