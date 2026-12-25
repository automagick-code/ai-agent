"""Own instructions for some kinds of jobs (his word, 12-24 19:01 and 19:32): he says "research", or the worker gives a step that word, and the app adds how it is done here. Only HOW TO WORK; whether it is good nobody judges.
The app counts what it can count: the pages that were opened, and the time. How many and how long he sets on the Tools page (web.deep_pages, web.deep_minutes); the caller hands them in."""
from __future__ import annotations

import re
import time

RESEARCH = re.compile(r"\b(?:do (?:some |a |deep |proper |real )?research|research(?:ing)?\b(?! (?:paper|assistant|project folder))|in[- ]depth (?:answer|look)|recherch\w+|look (?:it|this|that) up properly)\b", re.I)
PAGES, MINUTES = 10, 60
PAUSE = 600                                           # seconds
WEB = {"web_search", "web_fetch"}
HOW = ("This is research. How it is done here:\n1. Search with several different words, not one search.\n2. Open about {pages} different pages and no more, the makers' own pages first. It may take {minutes} minutes; the app says when they are over.\n"
       "3. After EACH page write what matters for the question into a notes file ({file}): the fact, the exact names, versions and commands, and the address. Your chat may be cleared, the file stays.\n"
       "4. Pages that say different things: write down both, and which is newer.\n5. At the end read the notes file once and write the answer from it. Say what you did not find.")


def is_research(what: str) -> bool:
    return bool(RESEARCH.search(str(what)))


def how(node: dict, pages: int = PAGES, minutes: int = MINUTES) -> str:
    """What is added to the job, "" for an ordinary one."""
    if not is_research(node.get("what", "")):
        return ""
    return HOW.format(pages=pages, minutes=minutes, file=f"research-{node['id']}.md")


def opened(node: dict) -> int:
    """Different pages that were opened in this job, from what the app wrote down."""
    return len({m for t in node.get("log") or () for m in re.findall(r"(?:looked at|read the page|web_fetch)\D{0,12}(https?://[^\s'\"]+)", t)})


def short(node: dict, pages: int = PAGES) -> str:
    """At the end of research, once: only a count, no judgment. "" = enough."""
    if not is_research(node.get("what", "")) or node.get("told_pages"):
        return ""
    n = opened(node)
    if n >= pages // 2:
        return ""
    node["told_pages"] = True
    return f"Only {n} page{'' if n == 1 else 's'} opened so far; here about {pages} are wanted. Open more, or say step_finished again when there is nothing more to find."


def late(node: dict, minutes: int = MINUTES) -> str:
    """At a web call of this research: when the time is over it is said once. Counted from the first web call on; a long pause (he closed the app, he was asked something) counts as PAUSE at most."""
    now = time.time()
    node["web_spent"] = node.get("web_spent", 0) + min(max(now - node.get("web_last", now), 0), PAUSE)
    node["web_last"] = now
    if node.get("told_late") or node["web_spent"] < minutes * 60:
        return ""
    node["told_late"] = True
    return f"\n[The {minutes} minutes for this research are over. Open no more pages. Write the answer from your notes file and say what is still open.]"
