"""The kinds of steps. The kind says which tools fit, and what must have happened before the step counts as done."""
from __future__ import annotations

import re

LOOK = {"list_folder", "read_file", "search_files", "find_files", "query_database", "code", "read_clipboard"}
WEB = {"web_search", "web_fetch"}
CHANGE = {"write_file", "edit_file", "delete", "undo", "copy_to_clipboard"}
RUN = {"run_command", "program", "tool"}
WORK = LOOK | WEB | CHANGE | RUN

# kind: (what it is for, the tools to offer first, how to go about it)
KINDS = {
    "web": ("look something up online", ("web_search", "web_fetch"),
            "web_search first (one at a time; a slow answer is not a failure), then web_fetch on the best hits. Names, versions, sizes and prices come from those pages, never from your head."),
    "find": ("find where something is, or a value, in files", ("search_files", "find_files", "read_file"),
             "search_files first, then read_file on the part that matters."),
    "understand": ("find out how code or a text works", ("code", "read_file", "search_files"),
                   "code (op map, trace, show, callers) shows how it hangs together; then read_file what you rely on."),
    "change": ("change code, files or settings", ("edit_file", "write_file", "run_command"),
               "Change it with edit_file, using the exact lines kept above. Then run the check: the app keeps what changed (before and after)."),
    "write": ("write a document or a new file", ("write_file", "edit_file"),
              "Write only what the results of the steps above say. Give the source for facts. What was not found, say so."),
    "check": ("run or test something and see what happens", ("run_command", "tool", "code"),
              "Run it. The app keeps what it printed and ticks the step."),
    "ask": ("only the user can answer it", (), "Ask the user in one or two short sentences, then stop."),
    "decide": ("weigh the results and decide or recommend", (), "No tool needed. Rest every point on a result above."),
}
_GUESS = [
    ("web", r"\b(?:web|internet|online|google|latest|newest|release|price|cost of|website|github|open[- ]source|other (?:programs|projects|people)|look up)\b"),
    ("ask", r"^\s*ask\b"),
    ("check", r"\b(?:run|test|tests|try|check|verify|start|launch|measure|benchmark)\b"),
    ("write", r"\b(?:write|document|report|summary file|\w+\.(?:md|txt|csv|docx?))\b"),
    ("change", r"\b(?:change|edit|fix|add|remove|delete|rename|replace|implement|build|create|make|update|install|refactor|move|undo)\b"),
    ("decide", r"\b(?:decide|recommend|compare|choose|weigh|conclude)\b"),
    ("understand", r"\b(?:how|why|understand|explain|trace|works?|flow)\b"),
]


def guess(text: str) -> str:
    """The kind, from the words (only when nobody said it)."""
    low = str(text).lower()
    return next((kind for kind, pattern in _GUESS if re.search(pattern, low)), "find")


def of_tool(name: str, args: dict | None = None) -> str:
    """The kind of step a tool call belongs to when there is no plan."""
    if name in WEB:
        return "web"
    if name == "code":
        return "check" if (args or {}).get("op") == "live" else "understand"
    if name in RUN:
        return "check"
    return "change" if name in CHANGE else "find"


def split(text) -> tuple[str, str]:
    """("web", "small embedding models") from "web: small embedding models", or from {"kind":..., "what":...}."""
    if isinstance(text, dict):
        kind = str(text.get("kind") or "").lower().strip()
        what = text.get("what") or text.get("title") or text.get("task") or text.get("step") or next((v for k, v in text.items() if k != "kind"), "")
        what = " ".join(str(what).split())
        return (kind if kind in KINDS else guess(what)), what
    text = " ".join(str(text).split())
    found = re.match(r"^(?:\d+[.)]\s*)?[\[(]?(\w+)[\])]?\s*[:\-–]\s*(.+)$", text)
    if found and found[1].lower() in KINDS:
        return found[1].lower(), found[2].strip()
    return guess(text), re.sub(r"^\d+[.)]\s*", "", text)


def usable(tools: set[str]) -> list[str]:
    """The kinds that can be done with the tools that are switched on."""
    need = {"web": WEB, "find": LOOK, "understand": LOOK, "change": CHANGE | {"run_command"}, "write": {"write_file", "edit_file"}, "check": RUN | {"code"}}
    return [k for k in KINDS if k not in need or need[k] & tools]


def enough(kind: str, calls: list[dict]) -> bool:
    """Did something happen that can prove this step? calls: the calls made for it."""
    good = {c["tool"] for c in calls if c["ok"]}
    if kind == "web":
        return bool(good & WEB)
    if kind in ("find", "understand"):
        return bool(good & (LOOK | RUN | WEB))
    if kind == "write":
        return bool(good & {"write_file", "edit_file"}) or any(c["ok"] and c["changed"] for c in calls)
    if kind == "change":
        return bool(good & (CHANGE - {"copy_to_clipboard"})) or any(c["ok"] and c["changed"] for c in calls)
    if kind == "check":
        return bool({c["tool"] for c in calls} & (RUN | {"code"})) or bool(good & (LOOK | WEB))        # a test that fails is an outcome too
    return True


def missing(kind: str, calls: list[dict], tools: set[str]) -> tuple[str, str]:
    """(what is still needed, the tool to use) when enough() says no."""
    first = next((t for t in KINDS[kind][1] if t in tools), "")
    tried = [c for c in calls if not c["ok"]]
    if tried:
        return f"every {tried[-1]['tool']} in this step failed. Change something and try once more, or say what is in the way", first
    said = {"web": "nothing was looked up online for it", "find": "nothing was looked at for it", "understand": "nothing was read for it",
            "change": "no file was changed for it", "write": "no file was written for it", "check": "nothing was run for it"}.get(kind, "nothing was done for it")
    return said, first
