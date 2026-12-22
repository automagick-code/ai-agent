"""A small model sometimes writes that a tool is missing or failed without having tried it (12-16: "the web was unreachable", with no
search made). Plain code can see that: the tool is on, and it was never called in this job."""
from __future__ import annotations

import re

_DEAD = (r"(?:(?:is|are|was|were|seems?|appears?)\s+(?:currently\s+|also\s+|all\s+)?(?:not\s+available|unavailable|unreachable|not\s+reachable|not\s+accessible|inaccessible|down|offline|disabled|blocked|broken|not\s+working)"
         r"|(?:does|do|did)(?:\s+not|n'?t)\s+(?:work|respond|return)|(?:aren|isn|wasn|weren)'?t\s+(?:available|reachable|accessible|working)|returned\s+(?:nothing|no\s+results)|failed|unavailable|unreachable)")
_CANNOT = r"(?:can(?:no|')?t|cannot|could\s*n[o']?t|was\s+not\s+able\s+to|wasn'?t\s+able\s+to|unable\s+to|no\s+way\s+to|not\s+able\s+to)"
_NET = r"(?:web(?!\s+(?:server|site|app|page|route|ui|api|folder|host|view))(?:\s+(?:search|access|tools?))?|internet(?:\s+access)?|online\s+search|search\s+tools?)"
_WEB = re.compile(rf"\b{_NET}\b[^.\n]{{0,40}}?\b{_DEAD}|\b{_CANNOT}\b[^.\n]{{0,30}}?\b(?:reach|access|use|search|browse|open|read|verify\s+(?:this\s+)?(?:on|via))\b[^.\n]{{0,20}}?\b(?:{_NET}|web\s+pages?)\b"
                  rf"|\b(?:no|without)\s+(?:web|internet|online)\s+access\b", re.I)


def false(text: str, tools: set[str], used: set[str]) -> str:
    """The tool it wrongly calls dead, or "". tools: switched on. used: called in this job, whatever came out."""
    text = str(text or "")[:20000]
    if {"web_search", "web_fetch"} & tools and not {"web_search", "web_fetch"} & used and _WEB.search(text):
        return "web_search" if "web_search" in tools else "web_fetch"
    for name in sorted(tools - used):
        if name in ("web_search", "web_fetch") or "_" not in name:
            continue
        spoken = name.replace("_", "[_ ]")
        if re.search(rf"\b{spoken}`?(?:\s+tool)?\s+{_DEAD}", text, re.I):
            return name
    return ""


def say(tool: str) -> str:
    return (f"You wrote that {tool.replace('_', ' ')} is missing or did not work, but {tool} was never called in this job. It is switched on. Call {tool} now. "
            "If it really fails, its answer will say so.")


_DID = re.compile(r"\b([A-Za-z][\w.+-]{1,40})`?\s+(?:is\s+|was\s+|has\s+been\s+|now\s+|successfully\s+)*(installed|removed|uninstalled)\b"
                  r"|\b(installed|removed|uninstalled)\s+`?([A-Za-z][\w.+-]{1,40})", re.I)
_NOT_NAME = {"is", "was", "it", "that", "this", "which", "package", "packages", "nothing", "everything", "already", "been", "be",
             "not", "and", "the", "successfully", "now", "has", "have", "being", "were", "are"}


def unbacked(text: str, calls: list[dict]) -> str:
    """12-20 bench op_unknown: "fancylib installed" after the install command FAILED. A name the answer says was installed or
    removed, without a project command or command that did it and worked; or ""."""
    flat = re.sub(r"[*_`]", "", str(text or ""))[:20000]
    for m in _DID.finditer(flat):
        name, verb = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        if name.lower() in _NOT_NAME:
            continue
        before = flat[max(0, m.start() - 40):m.start()].lower()
        if re.search(r"\bnot\b|n't\b|\bnever\b|\bno\b|\bwithout\b|\bfail", before) or re.search(r"^\s*(?:not|n't)", flat[m.end():m.end() + 6].lower()):
            continue
        word = "install" if verb.lower() == "installed" else "remove"
        tried = [c for c in calls if c["tool"] in ("project_command", "run_command") and name.lower() in str(c["what"]).lower()]
        if tried and not any(c["ok"] and (word in str(c["what"]).lower() or word[:6] in str(c["what"]).lower()) for c in tried):
            return name
        if not tried and any(c["tool"] == "project_command" for c in calls):
            return name
    return ""


def say_unbacked(name: str) -> str:
    return (f"You wrote that {name} was installed or removed, but no command that did that worked in this job. Do not make it look "
            "done by hand. Write your answer again and say plainly what happened (what worked, what did not, and why).")
