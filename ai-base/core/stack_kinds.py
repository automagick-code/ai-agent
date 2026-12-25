"""Own instructions for some kinds of jobs (his word, 12-24 19:01 and 19:32): he says "research", or the worker gives a step that word, and the app adds how it is done here. Only HOW TO WORK; whether it is good nobody judges.
The app counts what it can count: the pages that were opened."""
from __future__ import annotations

import re

RESEARCH = re.compile(r"\b(?:do (?:some |a |deep |proper |real )?research|research(?:ing)?\b(?! (?:paper|assistant|project folder))|in[- ]depth (?:answer|look)|recherch\w+|look (?:it|this|that) up properly)\b", re.I)
PAGES = 10
HOW = (f"This is research. How it is done here:\n1. Search with several different words, not one search.\n2. Open about {PAGES} different pages, the makers' own pages first.\n"
       "3. After EACH page write what matters for the question into a notes file ({file}): the fact, the exact names, versions and commands, and the address. Your chat may be cleared, the file stays.\n"
       "4. Pages that say different things: write down both, and which is newer.\n5. At the end read the notes file once and write the answer from it. Say what you did not find.")


def is_research(what: str) -> bool:
    return bool(RESEARCH.search(str(what)))


def how(node: dict) -> str:
    """What is added to the job, "" for an ordinary one."""
    if not is_research(node.get("what", "")):
        return ""
    return HOW.replace("{file}", f"research-{node['id']}.md")


def opened(node: dict) -> int:
    """Different pages that were opened in this job, from what the app wrote down."""
    return len({m for t in node.get("log") or () for m in re.findall(r"(?:looked at|read the page|web_fetch)\D{0,12}(https?://[^\s'\"]+)", t)})


def short(node: dict) -> str:
    """At the end of research, once: only a count, no judgment. "" = enough."""
    if not is_research(node.get("what", "")) or node.get("told_pages"):
        return ""
    n = opened(node)
    if n >= PAGES // 2:
        return ""
    node["told_pages"] = True
    return f"Only {n} page{'' if n == 1 else 's'} opened so far; here about {PAGES} are wanted. Open more, or say step_finished again when there is nothing more to find."
