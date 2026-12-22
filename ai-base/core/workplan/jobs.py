"""Jobs as flowcharts (layer 2 of claude/DESIGN-JOBS.md). A job is data: a list of steps, and for the steps the app runs itself, what
happens on each outcome. The app walks it; the model only does the step in front of it. Every path ends in a known state: done,
"not found" (an answer), or a question to the user. No path loops without a limit.

Step: (kind, title, app, rules)
  kind   the move: find (LOCATE+GATHER), understand (EXTRACT), decide (DECIDE), change / write (COMPOSE+APPLY), check (RUN/CHECK), ask (ASK)
  title  what the model (or the app) does; {target} and {source} are filled from the message
  app    "" = the model does it; "tests" / "reset" = a project command the app runs; "made" = the app checks the files the job wrote
         (there, and Python files compile; nothing is run). "tests?" = run it if the project has it, else drop the step.
  rules  {outcome: action}; outcomes of an app step: pass_clean, pass, fail_clean, fail (clean = nothing changed in the job yet).
         Outcomes of a model step (checked when it is done): empty (done with no places found). No rule = go on.
Actions (driver.py runs them): next, bug_report, nothing_to_fix, repair (a fix step + the same check again, at most LIMITS[job]
rounds, then ask the user), not_found (drop the model's remaining steps; the answer says what was looked at)."""
from __future__ import annotations

import re

from .. import toolkit
from . import clauses, planner

MAKERS = ("feature", "create", "transform", "research")   # jobs that write files: a named file not there yet is one to make
LIMITS = {"fix": 3, "feature": 3, "change": 3, "create": 2, "transform": 2, "research": 2}

JOBS: dict[str, dict] = {
    # a change to make the failing tests pass (or a bug report that no test catches yet)
    "fix": {"about": "Find why the tests fail (or the bug the user reports) and fix the code.", "steps": [
        ("check", "Run the tests to see which fail", "tests", {"pass_clean": "bug_report", "fail_clean": "failing"}),
        ("find", "Find the cause of each failing test in the code: file, line, what is wrong and why", "", {}),
        ("change", "Fix the code for each problem found (leave the tests alone unless the user asked otherwise)", "", {}),
        ("check", "Run the tests again", "tests", {"fail": "repair"}),
    ]},
    # something new inside existing code, with tests
    "feature": {"about": "Add something new to existing code, with tests.", "steps": [
        ("find", "Look at the project: the files and functions the new feature touches, and what exists already", "", {}),
        ("decide", "Design it: which files and functions to add or change, and which tests to write", "", {}),
        ("change", "Build the feature in the code, following the design", "", {}),
        ("write", "Write tests for the new feature", "", {}),
        ("check", "Run all the tests", "tests", {"fail": "repair"}),
    ]},
    # change something that exists: rename, refactor, update, remove (everything that depends on it too)
    "change": {"about": "Change something that exists, and everything that depends on it.", "steps": [
        ("find", "Find every place the change touches: the definition and everything that uses it (code, tests, docs, how it is written to and read from files), file and line", "", {}),
        ("change", "Make the change in every place found", "", {}),
        ("check", "Run the tests", "tests?", {"fail": "repair"}),
    ]},
    # bring something to a goal state with the project's own commands (install, configure, set): nothing is typed by hand
    "operate": {"about": "Install, remove or configure things with the project's own commands.", "steps": [
        ("check", "See the current state", "status?", {}),
        ("decide", "Decide the actions that reach the goal, from the state above: each one a project command with its words "
                   "(install NAME VERSION, remove NAME, set KEY VALUE). Nothing else", "", {}),
        ("change", "Carry out the actions with project_command (name and args), one call per action", "", {}),
        ("check", "See the state again", "status?", {}),
    ]},
    # numbers from a data file: the app computes every figure (table), the model picks the columns and says what it means
    "analyze": {"about": "Answer a question about numbers in a data file (CSV). The app computes the figures.", "steps": [
        ("find", "Find the data file(s) the question is about and what each column holds: file, line, what", "", {"empty": "not_found"}),
        ("understand", "Compute each figure the question needs with table (one call per figure), then say what they show and "
                       "which call gave which figure", "", {}),
    ]},
    # a question about the files: nothing is changed
    "answer": {"about": "Answer a question from the files. Nothing is changed.", "steps": [
        ("find", "Find the places in the files that answer the question: file, line, what is there", "", {"empty": "not_found"}),
        ("understand", "Work out the answer to the question from those places: complete, and say which place each part rests on", "", {}),
    ]},
    # why does something happen: find the cause and show it; nothing is changed
    "investigate": {"about": "Find the cause of a problem and show it. Nothing is changed.", "steps": [
        ("check", "Run the tests to see the current state", "tests?", {}),
        ("find", "Find where the problem the user describes comes from: file, line, what is wrong", "", {"empty": "not_found"}),
        ("understand", "Show why it happens: the chain from the cause to what the user sees, each link with its place", "", {}),
    ]},
    # one new file (a script, a doc, a config) that stands on its own
    "create": {"about": "Make one new file.", "steps": [
        ("find", "Read what the new file needs from the project (only what it uses): file, line, what", "", {}),
        ("write", "Write {target} as the user asked", "", {}),
        ("check", "Check the new file (there, and it compiles if it is Python)", "made", {"fail": "repair"}),
    ]},
    # a topic across many files (later the web), with a source for every point; written into a doc when one is named
    "research": {"about": "Research a question or topic: on the web (the default: how-to, tools, facts that change) or across files the user names; checked sources for every point.", "steps": [
        ("decide", "List the questions this research must answer (2 to 5), from the request. Put them in done's answer, one per line", "", {}),
        ("find", "For each question, find the places {where} that answer it: file, line, what. Look at every file that could matter, "
                 "not just the first hit", "", {"empty": "not_found"}),
        ("understand", "Answer each question from those places. Where places disagree, the newest one wins: say which replaced "
                       "which. Name the file for every point. Say which questions stay open", "", {}),
        ("write", "Write {target} from those answers, with the source file for each point", "", {}),
        ("check", "Check the doc (there, and every source file it names is in the project)", "sources", {"fail": "repair"}),
    ]},
    # research on the web (the default for questions about the world): checked facts, candidates with trade-offs, a decision point
    "research_web": {"about": "", "steps": [
        ("decide", "List the questions this research must answer (2 to 5), and for each what you already believe. Mark those beliefs "
                   "\"from memory, not checked yet\". Put them in done's answer, one per line", "", {}),
        ("web", "For each question, search the web (several searches, worded differently) and open the best pages with web_fetch "
                "(official sites and docs, maintainers, recent comparisons). Note each fact with its address", "", {}),
        ("web", "List the candidates (programs, tools, options) that the pages name, not from memory. For each: what it does, "
                "strengths, weaknesses, with addresses. Open a page for any candidate you know too little about", "", {"_options": "1"}),
        ("understand", "Check the facts: mark each one checked (2 or more independent sources), one source, or from memory only. Name "
                       "claims that disagree and which is better supported, and what is different from what you believed at the start", "", {}),
        ("decide", "Is one option clearly best for what the user wants? If yes: call done with choice \"clear\", the pick and why. If "
                   "it depends on the user (cost, platform, skill, taste): call done with choice \"user\" and the options with their "
                   "trade-offs; the app then asks the user", "", {"_options": "1"}),
        ("write", "Write {target} from those answers, with the source address for each point", "", {"_target": "1"}),
    ]},
    # help decide: compare options for this project and recommend one; nothing is changed
    "advise": {"about": "Compare options for a decision (from the web, and the project if one is named) and recommend one or let the user choose. Nothing is changed.", "steps": [
        ("find", "Find what the decision rests on in the project: how it works today, what depends on it, sizes: file, line, what", "", {}),
        ("decide", "Compare the options against what this project needs, each point resting on a found place. Then recommend one, "
                   "and say what you give up with it and when the other would be better", "", {}),
    ]},
    # a message for someone: facts gathered, a draft, the user approves; nothing is sent by the app
    "communicate": {"about": "Draft a message, email or announcement for someone; the user approves it. Nothing is sent.", "steps": [
        ("find", "Find the facts the message needs in the project: file, line, what", "", {}),
        ("decide", "Draft the message: who it is for, the facts from the places found, short and plain. Put the WHOLE draft in "
                   "done's answer", "", {}),
        ("ask", "Show the user the whole draft, then ask: may it go out as it is, or what should change? Say that nothing was sent", "", {}),
    ]},
    # the app itself: remember / forget a memory, change one of its settings (12-20). The app shows the change and waits for yes
    "app": {"about": "Remember something, forget a memory, or change one of this app's settings. The app makes the change after the user's yes.", "steps": [
        ("decide", "Which setting or memory does the user mean? The note lists the settings (APP SETTINGS). In done's answer, one "
                   "line each: `set <key> = <value>` for a setting, `remember: <the user's own words>` to remember, `forget #<id>` to "
                   "forget a memory. Permissions (what it may run, which files) are not on the list: say only the user changes those, "
                   "on the Tools page", "", {}),
        ("ask", "Show the user exactly what will change (the app's list below) and ask: OK to do it?", "", {}),
        ("check", "The app makes the change and reads it back", "apply", {}),
    ]},
    # "put it back": the app takes back what the last job of this chat changed (followup.py)
    "putback": {"about": "", "steps": [
        ("check", "The app puts the files back as they were before the last job", "putback", {}),
        ("check", "Run the tests", "tests?", {}),
    ]},
    # same content, new form: convert, export, summarize a given file into another
    "transform": {"about": "Turn existing content into a new form.", "steps": [
        ("find", "Read the input {source}: what is in it that the output needs", "", {}),
        ("write", "Write {target} from it as the user asked", "", {}),
        ("check", "Check the new file (there, and it compiles if it is Python)", "made", {"fail": "repair"}),
    ]},
}

_PROBLEM = re.compile(r"\b(?:why|cause[sd]?|causing|wrong(?:ly)?|bugs?|fail\w*|problems?|errors?|crash\w*|broken|breaks?|los(?:e|es|t|ing)|missing|incorrect\w*|off|odd|weird|strange|"
                      r"instead|slow\w*|hangs?|not work\w*|does(?:n'?t| not)|is(?:n'?t| not)|never|investigate|goes|happens?|swap\w*|duplicat\w*|empty)\b", re.I)
_GAP = r"(?:[^.\n]|\.(?=\w)){0,%d}"
_TESTS_FAIL = re.compile(r"\btests?\b" + _GAP % 60 + r"\b(?:fail|failing|broken|red|error)|\b(?:fail|failing|broken)\b" + _GAP % 40 + r"\btests?\b", re.I)
_FIX = re.compile(r"\b(?:fix|repair|debug)\b", re.I)
_BUGGY = re.compile(r"\b(?:bug|crash(?:es|ed|ing)?|broken|tests?|wrong|fails?|traceback|\w*(?:error|exception))\b", re.I)
_ADD = re.compile(r"\b(?:add|implement|build|create|make|support|write)\b", re.I)
_CODEY = re.compile(r"\b(?:function|class|module|feature|code|project|tests?|api|save|load|json|csv|file format|tool|program|script)\b", re.I)
_FEATURE = re.compile(r"\b(?:feature|function|method|class|support|tests?|lending|module)\b", re.I)
_CODE_WORK = re.compile(r"\b(?:implement|build|support)\b|\badd\b[^.]{0,40}\b(?:function|method|class|feature|field|option|support)\b", re.I)
_RESEARCH = re.compile(r"(?<!the )(?<!my )(?<!your )(?<!this )(?<!that )\bresearch(?!\s+(?:found|says|shows|showed|gave|notes|results?)\b)\b|\blook into\b|\bgather (?:everything|all)\b|\bfind (?:out )?everything\b|\bsurvey\b|"
                       r"\bacross (?:the|all|my|our) (?:notes|docs|files|documents)\b", re.I)
_ADVISE = re.compile(r"\bshould (?:we|i)\b|\bwhich (?:one )?(?:is|would be) better\b|\bpros and cons\b|(?<!they )(?<!it )(?<!page )(?<!card )(?<!docs )\brecommend\b|"
                     r"\bcompare\b|\bversus\b|\bvs\.?\s|\bworth (?:it|switching|changing)\b|\bor (?:should|would) (?:we|i)\b", re.I)
_COMMUNICATE = re.compile(r"^\W*draft\b|\bdraft\s+(?:(?:a|an|the|my|me|some|this|that|our)\s+)?(?:\w+\s+){0,2}(?:message|e-?mail|reply|letter|note|post|announcement|memo|response|text|update)s?\b|\b(?:e-?mail|message|announcement|note|post|reply|letter|memo)\s+(?:to|for)\b|"
                          r"\bannounc\w*|\bwrite (?:to|back to)\b|\blet (?:the )?(?:team|everyone|them)\s+know\b", re.I)
_WORLD = re.compile(r"\bhow (?:do|can|should|would) (?:i|we|you)\b|\bhow to\b|\bwhat(?:'s| is| are) the (?:best|easiest|fastest|"
                    r"recommended|current|latest)\b|\bwhich (?:tool|program|app|software|library|model|editor|service|one)s?\b|"
                    r"\balternatives? (?:to|for)\b|\bbest (?:way|tool|program|app|software|library) (?:to|for)\b|\blatest\b|"
                    r"\bis (?:it|there) (?:still|a way)\b|\bcompare\b|\bvs\.?\s|\bversus\b|\bpros and cons\b|\bresearch\b", re.I)
_WORLD_THING = re.compile(r"\b(?:find|pick|choose|look up|search for) (?:the |a )?(?:best|right|good|recommended)\b|"
                          r"\bbest (?:\w+ )?(?:package|library|tool|program|app|software|model)\b|"
                          r"\b(?:find|pick|choose) (?:a|an|the) (?:\w+ ){0,3}(?:framework|package|library|tool|program|app|database)s?\b", re.I)
_OPTIONS = re.compile(r"\b(?:tool|program|app|software|library|libraries|package|service|model|editor|framework|option|alternative|"
                      r"best|which|compare|vs|versus|choose|pick|decompil\w*|install)s?\b", re.I)
_CHOOSE = re.compile(r"\b(?:best|which|compare|vs|versus|choose|pick|decompil\w*|install|alternatives?|options?)\b", re.I)
_LOCAL = re.compile(r"\b(?:in|from|across|using) (?:the |my |our )?(?:notes|docs|files|documents|project|code|repo|folder)\b|[\w-]+[\\/]\s", re.I)
_WEB = re.compile(r"\b(?:on the web|online|internet|web search|search the web)\b", re.I)
_WEB_PLACE = re.compile(r"https?://|\bwww\.|\bhugging ?face\b|\bgithub\b|\bmodel (?:page|card)\b|\bweb ?(?:page|site)s?\b|"
                        r"\bwebsites?\b|\bofficial (?:page|site|docs|documentation)s?\b", re.I)   # 12-20 task llama_settings
_LOOKUP = re.compile(r"\b(?:find|look up|read|open|pull out|check|get)\b", re.I)
_DOCFILE = re.compile(r"\.(?:md|txt|rst|html?)$", re.I)
_APP = re.compile(r"\b(?:remember|don'?t forget|keep in mind|note down) (?:that|this|my|i\b)|\bfrom now on\b|\bforget (?:that (?=\w)(?!and\b|for\b|please\b|now\b|then\b)|(?:the |that |my |this )?memory|#\d+)", re.I)
_APP_ACT = re.compile(r"\b(?:turn|switch) (?:on|off)\b|\b(?:enable|disable|change|set|let|allow)\b", re.I)
_APP_SELF = re.compile(r"\bsettings?\b|\byour (?:own )?(?:memory|search|thinking|answers|web)\b|\b(?:the|this) app\b|\byourself\b|"
                       r"\bsearch by meaning\b", re.I)
_A_PATH = re.compile(r"\b[A-Za-z]:[\\/]|(?:^|\s)(?:~|\.{1,2})?/[\w.-]+/")   # a folder path = about that project
_CONVERT = re.compile(r"\b(?:convert|turn|export|summari[sz]e|translate|transform)\b", re.I)
_CHANGE = re.compile(r"\b(?:rename|refactor|replace|change|update|remove|delete|move|clean up|tidy up|split|merge)\b", re.I)
_OPERATE = re.compile(r"\b(?:install|uninstall|upgrade|downgrade|configure|reconfigure)\b|\bset up\b", re.I)
_ANALYZE = re.compile(r"\banaly[sz]e\b|\bhow many\b|\baverage\b|\bmean\b|\btotal\b|\bsum of\b|\bthe most\b|\bthe least\b|"
                      r"\bper (?:person|year|month|day|title|book|user|item)\b|\btrend\b|\bstatistics\b", re.I)
_DATA = re.compile(r"\.(?:csv|tsv)\b|\bdata(?:set)?\b|\bspreadsheet\b|\btable\b", re.I)
_WHY = re.compile(r"\bwhy\b|\b(?:find|work|figure) out (?:why|what causes|where)\b|\bwhat(?:'s| is) (?:wrong|causing)\b|\bcause of\b|\binvestigate\b", re.I)
_ASKS = re.compile(r"\?|^\s*(?:what|how|where|which|who|when|does|do|is|are|can|could)\b|\b(?:explain|tell me|describe|list|show me|"
                   r"summari[sz]e for me|walk me through|remind me|show me)\b", re.I | re.M)
_ABOUT_FILES = re.compile(r"[A-Za-z]:\\|/|\b[\w-]+\.(?:py|md|txt|json|js|ts|toml|cfg|ini|csv|html?|yaml|yml)\b|\b(?:project|code|file|folder|"
                          r"function|class|module|playground|repo)\b", re.I)
_FILE = r"[`\"']?((?:[\w.-]+[\\/])*[\w-]+\.[A-Za-z]\w{0,4})\b"
_MAKE_FILE = re.compile(r"\b(?:write|create|make|add|save|start|new)\b" + _GAP % 50 + r"?\b" + _FILE, re.I)
_INTO = re.compile(r"\b(?:into|to|as)\s+(?:a\s+|an\s+|the\s+|new\s+)*" + _FILE, re.I)
_FROM = re.compile(r"\b(?:convert|turn|export|summari[sz]e|translate|transform|from|of)\s+(?:the\s+|my\s+)?" + _FILE, re.I)
_DOC = re.compile(r"\b(?:write|create|add|make|update)\b[^.\n]{0,40}?\b([\w./\\-]+\.(?:md|txt|rst|html?|docx?))\b", re.I)


def about_files(message: str) -> bool:
    return bool(_ABOUT_FILES.search(str(message or "")))


def target(message: str) -> str:
    """The file the job makes ("" = none named)."""
    text = str(message or "")
    for found in (planner.target(text), (_INTO.search(text) or [None, ""])[1] if _CONVERT.search(text) else "",
                  (_MAKE_FILE.search(text) or [None, ""])[1], (_DOC.search(text) or [None, ""])[1]):
        if found:
            return found
    return ""


def source(message: str) -> str:
    found = _FROM.search(str(message or ""))
    return found[1] if found and found[1] != target(message) else ""


def classify(message: str) -> str:
    """The job for a message, or "" (not a known job yet: the model plans as before)."""
    text = re.sub(r"\bmake sure\b", "ensure", str(message or ""), flags=re.I)   # "make sure all tests pass" makes nothing new
    hands_off = planner.hands_off(text)
    if ((_APP.search(text) or (_APP_ACT.search(text) and _APP_SELF.search(text) and not _WORLD.search(text)
                                and (re.search(r"\byour|\byourself\b|\b(?:the|this) app\b", text, re.I)
                                     or not re.search(r"\b(?:windows|my (?:pc|computer|phone)|browser|chrome|router|vs ?code)\b", text, re.I))))
            and not (_ABOUT_FILES.search(text) and _CODEY.search(text))
            and not (_A_PATH.search(text) and not re.search(r"\byour\b|\b(?:the|this) app\b", text, re.I))):   # 12-20 task: "In C:\\..., llama.cpp setting"
        return "app"                               # 12-20: about the app itself (its memory, its settings), not about a project
    if not hands_off and (_TESTS_FAIL.search(text) or (_FIX.search(text) and _BUGGY.search(text))):
        return "fix"
    if _ANALYZE.search(text) and _DATA.search(text) and not _ADD.search(text) and _ABOUT_FILES.search(text):
        return "analyze"                           # before "answer": numbers come from the app, not from reading
    if (_COMMUNICATE.search(text) and not _DOCFILE.search(target(text) or "x.py") and not _FIX.search(text)
            and not toolkit.is_code(target(text) or "")):
        return "communicate"                       # a message for someone (a draft into a named doc file is "create")
    if _RESEARCH.search(text) and (_ABOUT_FILES.search(text) or _WEB.search(text)):
        return "research"
    if _WEB_PLACE.search(text) and _LOOKUP.search(text) and not _FIX.search(text):
        return "research"                          # names a page on the web to read: the web job, even when a file is written after
    if _ADVISE.search(text) and not (_FIX.search(text) and _BUGGY.search(text)):
        return "advise"                            # with a project: project + web; without: web only
    if _WORLD.search(text) and not _ABOUT_FILES.search(text) and not hands_off:
        return "research"                          # 12-20 user: questions about the world are searched, not answered from memory
    if _WORLD_THING.search(_core(text)) and not _ABOUT_FILES.search(_core(text)):
        return "research"                          # "In C:\p, find the best package for X": the folder is where it goes, not the topic
    if hands_off:                                  # the user said not to change anything: a question or a cause to find
        return "investigate" if _WHY.search(text) else "answer" if _ABOUT_FILES.search(text) else ""
    if _OPERATE.search(text) and not (_FIX.search(text) and _BUGGY.search(text)) and not _TESTS_FAIL.search(text):
        return "operate"
    made = target(text)
    if made and _CONVERT.search(text) and source(text):
        return "transform"
    if _ADD.search(text) and made and (not _FEATURE.search(text) or (_DOCFILE.search(made) and not _CODE_WORK.search(text) and not re.search(r"\btests?\b|\bfeature\b", text, re.I))):
        if _DOCFILE.search(made) and clauses.code_parts(text):
            return "fix" if _FIX.search(text) and _BUGGY.search(text) else "feature"   # 12-21: code first, the document has its own step
        return "create"                            # a new file; a doc about code is still a doc (12-20: "a write-up in docs/X.md")
    if _CHANGE.search(text) and _ABOUT_FILES.search(text) and not (_ADD.search(text) and _FEATURE.search(text)):
        return "change"
    if _ADD.search(text) and _CODEY.search(text):
        return "feature"
    if _WHY.search(text) and _ABOUT_FILES.search(text) and not _FIX.search(text):
        return "investigate"
    if _ASKS.search(text) and _ABOUT_FILES.search(text) and not _ADD.search(text) and not _FIX.search(text):
        return "answer"
    return ""


_THEN = re.compile(r"(?:(?:,\s*|\.\s+|;\s*)(?:and\s+)?|(?<!\band)\s+)(?:then|after that|once that is done|when that is done)\b,?\s*", re.I)   # 12-20 task: "waits 3 s and then sends" is one sentence
_WHERE = re.compile(r"^\s*(In\s+[^,]+,)\s*", re.I)
_LOOKS_ONLY = ("answer", "investigate", "research", "advise")   # 12-20: research -> operate / change recipes


def _then_a_message(text: str, prefix: str) -> list[tuple[str, str]]:
    """"make overdue() ignore today, then draft a message about it" is a change and a message (12-21: only the message was written)."""
    if classify(text) != "communicate":
        return []
    for part in clauses.split(text):
        if not part["changes"] and part["verb"] not in ("draft", "write") or not _COMMUNICATE.search(part["text"]):
            continue
        before = text[:text.find(part["text"][:30])]
        before = re.sub(r"[\s,;.]*(?:\b(?:and|then|also|after that|please)\b[\s,]*)*$", "", before)
        if any(clauses._own(p) for p in clauses.split(before)):
            job = classify(before) or "change"
            return [(job, before), ("communicate", prefix + text[text.find(part["text"][:30]):])] if job != "communicate" else []
    return []


def recipe(message: str) -> list[tuple[str, str]]:
    """A request that is really several jobs in a row ("find out why X, then fix it"): [(job, part)], else [] (one job).
    Only when the first part only looks (answer / investigate) and a later part is a job of its own: a fix or feature message
    that says "then" between its own steps stays one job (bench HUNT: "find the cause, add a test, then fix it")."""
    text = str(message or "")
    where = _WHERE.match(text)
    first = _then_a_message(text, where.group(1) + " " if where else "")
    if first:
        return first
    prefix = where.group(1) + " " if where else ""
    parts = [p.strip(" ,.") for p in _THEN.split(text) if p and p.strip(" ,.")]
    if len(parts) < 2:
        return []
    out = []
    for i, part in enumerate(parts):
        full = part if (i == 0 or _WHERE.match(part)) else prefix + part
        job = classify(full + ("" if i else " Don't change anything.") if i == 0 and not _ADD.search(part) and not _FIX.search(part) and not _CHANGE.search(part) else full)
        if not job and i and _FIX.search(part):        # "..., then fix it": after looking, a bare fix is a fix
            job = "fix"
        if job:
            out.append((job, full))
        elif out:                                      # "reset the project" and the like: belongs to the job before it
            out[-1] = (out[-1][0], out[-1][1] + ". " + part)
    if len(out) < 2 or out[0][0] not in _LOOKS_ONLY or len({j for j, _ in out}) < 2:
        return []
    return out


PICK_SYSTEM = "You sort a request for a local agent into one job type. Answer only in the asked form."


def pick(ask, message: str, without=(), earlier: str = "") -> str:
    """When the keywords find no job: the model picks one from the list (one line each), or "none" (talk, or nothing here fits).
    The app checks the answer: only a listed job counts. Routing by the model, step 2 of "How a request is sorted" (DESIGN-JOBS)."""
    names = [name for name, job in JOBS.items() if job["about"] and name not in without]
    rows = [f"- {name}: {JOBS[name]['about']}" for name in names] + ["- none: just talk, or none of these fits"]
    question = "\n".join([*(["Earlier in this chat the user asked (done or under way):", "<<<", earlier[:1500], ">>>", ""] if earlier else []), "The request:", "<<<", str(message)[:4000], ">>>", "", "Job types:", *rows, "",
                          "Which one job type is this request? If it is several in a row, the first one."])
    shape = {"type": "object", "required": ["job"], "properties": {"job": {"type": "string", "enum": [*names, "none"]}}}
    try:
        answer = ask(question, shape, PICK_SYSTEM) or {}
    except Exception:
        return ""
    job = str(answer.get("job") or "").strip().lower()
    return job if job in names else ""


def steps(job: str, message: str) -> list[tuple[str, str, str, dict]]:
    """The job's steps for this message; everything else the user asked for (more files, a test) gets a step too (asks.py)."""
    from . import asks, flows, samples
    return samples.put(asks.cover(job, message, _steps(job, message), bug_test=job == "fix" and flows.wants_test(message)), message)


def _steps(job: str, message: str) -> list[tuple[str, str, str, dict]]:
    made, src = target(message), source(message)
    where = _where(message)
    out = []
    text = str(message or "")
    if job == "research" and (_WEB_PLACE.search(text) or not _LOCAL.search(_core(text)) and (not _ABOUT_FILES.search(_core(text)) or _WEB.search(text))):
        return _web_steps(text, made)
    if job == "advise" and not _ABOUT_FILES.search(text):
        return _web_steps(text, made, advise=True)
    if job == "advise":                            # the project first, then the options on the web, then the decision point
        rows = [("find", "Find what the decision rests on in the project: how it works today, what depends on it, sizes: file, "
                         "line, what", "", {})]
        return rows + _web_steps(text, made, advise=True)
    only_where = job == "investigate" and not _PROBLEM.search(_core(text))   # 12-21: "find out where X is set" is no problem to explain
    tests_only = job == "feature" and clauses.only_tests(text)   # "add a test for remove()": nothing to design or build
    for kind, title, app, rules in JOBS.get(job, {}).get("steps", []):
        if tests_only and kind in ("decide", "change"):
            continue
        if tests_only and kind == "write":
            title = "Write the test(s) the user asked for (their words in JOB say what they must cover)"
        if only_where and kind == "understand":
            continue
        if only_where and kind == "find":
            title = "Find what the user wants to know: file, line, what is there"
        if job == "research" and not made and kind in ("write", "check"):
            continue                              # no doc named: the answer goes to the user
        if job == "research" and kind == "find" and _WEB.search(str(message or "")):
            kind = "web"
        out.append((kind, title.replace("{target}", made or "the file").replace("{source}", src or "(the file the user names)")
                    .replace("{where}", where), app, dict(rules)))
    if job == "feature":
        hit = _DOC.search(str(message or ""))
        wanted = planner.target(message) or (hit.group(1) if hit else "")
        if wanted and not toolkit.is_code(wanted):   # 12-21: "save and load it in persist.py" is the change step's work
            out.append(("write", f"Write {wanted} as the user asked", "", {}))
    if re.search(r"\breset (?:this|the) project\b|\breset (?:it|the playground)\b", str(message or ""), re.I):
        out.append(("check", "Reset the project, as the user asked (afterwards)", "reset", {}))
    return out


def _core(text: str) -> str:
    """The request without its leading "In C:\\folder," (where the work happens is not what it is about)."""
    return _WHERE.sub("", str(text or ""), count=1)


def _web_steps(message: str, made: str, advise: bool = False) -> list[tuple[str, str, str, dict]]:
    """research_web's steps for this message: the candidate list and the decision point only when it is about options."""
    options = advise or bool(_CHOOSE.search(message))   # 12-20 task: "model page" is no choice; asking for one is
    out = []
    for kind, title, app, rules in JOBS["research_web"]["steps"]:
        rules = dict(rules)
        if rules.pop("_options", None) and not options:
            continue
        if rules.pop("_target", None) and not made:
            continue
        out.append((kind, title.replace("{target}", made or "the file"), app, rules))
    return out


def web_job(message: str, job: str) -> bool:
    """The job searches the web (its steps have a web step)."""
    return any(k == "web" for k, *_ in steps(job, message))


def _where(message: str) -> str:
    """Where research looks: "in notes/" when the request names a folder, else "in the project"."""
    hit = re.search(r"\b(?:in|from|across|using)\s+(?:the\s+)?(?:\w+\s+){0,2}?(?:in\s+)?([\w.-]+[\\/])(?=[\s,.]|$)", str(message or ""))
    return f"in {hit.group(1)}" if hit else ("on the web" if _WEB.search(str(message or "")) else "in the project")


def outcome(ok: bool, changed: bool) -> str:
    return ("pass" if ok else "fail") + ("" if changed else "_clean")


def rule(rules: dict, result: str) -> str:
    """The action for an outcome (exact match; no rule = next)."""
    return rules.get(result) or "next"
