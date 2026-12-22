// Pieces page: workflows to start from, one click each; everything can be changed afterwards. tests/test_pieces_page.py checks that they fit.
const row = (use, what = "{what}") => ({ use, what });

export const TEMPLATES = [
  { title: "Research something, then tell me", name: "research_and_tell", about: "Looks something up on the web, checks it, and tells me what is best and why.",
    rows: [row("research_and_decide"), row("tell_user", "what was found, what is best and why: {what}")] },
  { title: "Build something, test it, then tell me", name: "build_until_it_works", about: "Builds something, tests it until it works, and tells me what was done.",
    rows: [row("build_and_test"), row("tell_user", "what was built, how it was tested, and what is left: {what}")] },
  { title: "Do a big job part by part", name: "build_part_by_part", about: "Splits a big job into parts, builds and tests each one, and tells me.",
    rows: [row("list_parts"), { each: [row("build_and_test", "{item}")], max: 10 }, { use: "run_tests" }, row("tell_user", "which parts are done and what is left: {what}")] },
  { title: "Show me a plan first, then build it", name: "plan_then_build", about: "Looks into it, shows me a plan until I say yes, then builds and tests it.",
    rows: [row("research_and_decide"), { loop: [row("draft", "a short plan for {what}"), row("ask_user", "Is this plan right? Yes, or what has to change.")], until: "yes", max: 3 },
      row("build_and_test"), row("tell_user", "what was built and what the tests showed: {what}")] },
];
