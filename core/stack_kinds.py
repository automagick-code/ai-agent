"""Own instructions for some kinds of jobs (his word, 12-24 19:01 and 19:32): he says "research", or the worker gives a step that word, and the app adds how it is done here. Only HOW TO WORK; whether it is good nobody judges.
The app counts what it can count: the pages that were opened, and the time. How many and how long he sets on the Tools page (web.deep_pages, web.deep_minutes); the caller hands them in."""
from __future__ import annotations

import re
import time

RESEARCH = re.compile(r"\b(?:do (?:some |a |deep |proper |real )?research|research(?:ing)?\b(?! (?:paper|assistant|project folder))|in[- ]depth (?:answer|look)|recherch\w+|look (?:it|this|that) up properly)\b", re.I)
PAGES, MINUTES = 10, 60
PAUSE = 600                                           # seconds
WEB = {"web_search", "web_fetch"}
HOW = """This is research. How it is done here:
1. Write 3 to 7 questions into a notes file ({file}) that must be answered at the end. If it is for a project, look at that project first, only so far that you know what is there already.
2. Search with several different words, not one search. Open about {pages} different pages and no more: first the makers' own pages, documentation and source code, then what others report. It may take {minutes} minutes; the app says when they are over.
3. After EACH page write into the notes file what matters: the fact, the exact names, versions and commands, and the address. Your chat may be cleared, the file stays.
4. Pages that say different things: write down both, and which is newer.
5. Halfway look at your questions again and search for those that are still open.
6. At the end read the notes file and write the report ({report}): the answer first, then why, what you left out and why, what is not certain, and all addresses. Every number and every name in it must stand in your notes.
7. In the chat: the answer itself, whole: the ranking, the table, the recommendation with its reasons, each thing with its link, up to about 60 lines. The report is only for reading on, so name it in one line at the end."""


NAMES = re.compile(r"\S*[\\/]\S*|\S+\.(?:md|txt|csv|tsv|json|py|xlsx|html?)\b", re.I)      # a file or folder called research is no wish (his deal tracker, 01-01 16:15: research/deals.md)
ASKS = re.compile(r"\b(?:do|doing) (?:some |a |deep |proper |real |extensive |in[- ]depth |thorough ){0,3}research\b|\bin[- ]depth (?:answer|look)\b", re.I)
FLOW = re.compile(r"\bfollow (?:the|its|this|that) (?:work ?)?flow\b|\bHe means the job flow\b", re.I)


def is_research(what: str) -> bool:
    return bool(RESEARCH.search(NAMES.sub(" ", str(what))))


def known_way(top: str, timed: bool) -> bool:
    """A job that follows a flow, or comes back by its timer without asking for research: it knows its pages, so nobody tells it how many to open."""
    return bool(FLOW.search(str(top)) or timed and not ASKS.search(NAMES.sub(" ", str(top))))


LITTLE = re.compile(r"\b(?:a (?:little|bit)(?: of)?|some quick|quick(?:ly)?|short|brief(?:ly)?|small|light)\b.{0,20}\bresearch|\bresearch\b.{0,60}\b(?:quickly|briefly|just a little)\b", re.I)
DEEP = re.compile(r"\b(?:extensive|in[- ]depth|deep|thorough|exhaustive|comprehensive|very detailed)\b.{0,25}\b(?:research|answer|look)|\bresearch\b.{0,60}\b(?:in depth|in-depth|thoroughly|extensively|deeply)\b", re.I)


def wanted(what: str, pages: int, minutes: int) -> tuple[int, int]:
    """He may say in the message itself how much: "read 25 pages", "at most 90 minutes"; or in words (12-25 22:15): "a little research" = a third, "in-depth research" = two and a half times as much."""
    if DEEP.search(str(what)):
        pages, minutes = round(pages * 2.5), minutes * 2
    elif LITTLE.search(str(what)):
        pages, minutes = max(2, round(pages / 3)), max(5, minutes // 4)
    said = lambda word, usual: max(1, min(int(m[1]), 600)) if (m := re.search(rf"\b(\d{{1,3}}) (?:different )?{word}", str(what), re.I)) else usual      # noqa: E731
    return said("pages?", pages), said("min(?:ute)?s?", minutes)


def papers(node: dict) -> str:
    """The name of its files: from the question and the day, so that two chats of one project never write over each other."""
    if not node.get("papers"):
        words = [w for w in re.findall(r"[a-z0-9]+", re.sub(r"complete when.*", "", str(node.get("what", "")).lower())) if len(w) > 2 and w not in ("research", "about", "what", "the", "and", "for", "how", "please", "find", "out")]
        node["papers"] = f"{'-'.join(words[:6])[:50] or 'research'}-{time.strftime('%Y-%m-%d')}"
    return node["papers"]


def how(node: dict, pages: int = PAGES, minutes: int = MINUTES, rules: str = "") -> str:
    """What is added to the job, "" for an ordinary one. rules: his own text of the Tools page."""
    what = node.get("what", "")
    if not is_research(what):
        return ""
    pages, minutes = wanted(what, pages, minutes)
    out = (rules or "").strip() or HOW
    for k, v in (("pages", pages), ("minutes", minutes), ("file", f"research/{papers(node)}-notes.md"), ("report", f"research/{papers(node)}.md")):
        out = out.replace("{" + k + "}", str(v))
    return out


def opened(node: dict) -> int:
    """Different pages that were opened in this job, from what the app wrote down."""
    return len({m for t in node.get("log") or () for m in re.findall(r"(?:looked at|read the page|web_fetch)\D{0,12}(https?://[^\s'\"]+)", t)})


def short(node: dict, pages: int = PAGES) -> str:
    """At the end of research, once: only a count, no judgment. "" = enough."""
    if not is_research(node.get("what", "")) or node.get("told_pages"):
        return ""
    n, pages = opened(node), wanted(node.get("what", ""), pages, 0)[0]
    if n >= pages // 2:
        return ""
    node["told_pages"] = True
    return f"Only {n} page{'' if n == 1 else 's'} opened so far; here about {pages} are wanted. Open more, or say step_finished again when there is nothing more to find."


def late(node: dict, minutes: int = MINUTES) -> str:
    """At a web call of this research: when the time is over it is said once. Counted from the first web call on; a long pause (he closed the app, he was asked something) counts as PAUSE at most."""
    now, minutes = time.time(), wanted(node.get("what", ""), 0, minutes)[1]
    node["web_spent"] = node.get("web_spent", 0) + min(max(now - node.get("web_last", now), 0), PAUSE)
    node["web_last"] = now
    if node.get("told_late") or node["web_spent"] < minutes * 60:
        return ""
    node["told_late"] = True
    return f"\n[The {minutes} minutes for this research are over. Open no more pages. Write the answer from your notes file and say what is still open.]"
