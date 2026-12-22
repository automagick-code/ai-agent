"""Deep research as a step of a job: when the user wants it, how the step runs, what stays for the next step and for later jobs."""
from __future__ import annotations

import re
from pathlib import Path

from .. import tasktree
from . import pages, report
from .run import Run
from .table import Table

_DEPTH = re.compile(r"\bdeep(?:ly|er)?\b(?! (?:copy|copies|copying|link|clone|learning|fr[iy]))|\bin[- ]depth\b|\beverything (?:about|there is|on|you can find)\b|\bthorough(?:ly)?\b|\bproperly\b|\bexhaustive(?:ly)?\b|"
                    r"\bcomprehensive(?:ly)?\b|\bhalf[- ]?ass|\bdown to the (?:last )?details?\b|\b(?:full|detailed|long) report\b|\breport (?:on|about)\b|\ball the details\b", re.I)
_RESEARCH = re.compile(r"\bresearch\b|\blook into\b|\bfind (?:out|everything|all)\b|\blearn\b|\binvestigate\b|\bstudy\b|\breport (?:on|about)\b|\bdig (?:deep )?into\b|\bdeep dive\b|\bdive (?:deep )?into\b|\btell me\b|\bcompare\b|\bon the web\b|\bonline\b", re.I)
_DECIDE = re.compile(r"\bshould (?:i|we)\b|\bwhether (?:i|we|to)\b|\bwhich (?:one )?(?:is|would be|do|should)\b|\brecommend\b|\bdecide\b|\bhelp me (?:choose|pick)\b|\bbetter (?:for|than|choice)\b|\bwhat(?:'s| is) (?:the )?best\b", re.I)
_LOCAL = re.compile(r"[A-Za-z]:\\|\b(?:my|this|the|our) (?:code|project|repo|folder|files?|app|tests?|playground|notes)\b", re.I)
_NEXT = re.compile(r"\b(?:then|afterwards?|after that|and (?:then )?(?:build|implement|install|set up|change|fix|make|add|use))\b", re.I)
_INTO = re.compile(r"\b(?:write|save|put|make|create|report|findings|results?|summary)\b[^\n]{0,60}?(?<![\w/\\:.~-])((?:[A-Za-z]:)?[\w./\\~-]*\w\.(?:md|txt))\b", re.I)


def wanted(message: str) -> bool:
    """Research, and the user asks for depth. Quick questions keep the short way."""
    return bool(_DEPTH.search(str(message or "")) and _RESEARCH.search(message))


def rows(message: str, rule: str) -> list[dict]:
    """The whole plan, when the request is one deep research and nothing else. rule: the job the keywords name."""
    about = re.sub(r"\S+\.\w{1,4}\b", " ", str(message or ""))   # where the report goes says nothing about what it is about
    if not wanted(message) or rule not in ("research", "advise", "", "create") or _LOCAL.search(about) or _NEXT.search(message):
        return []
    return [{"use": "deep_research", "what": message}, *([{"use": "choose", "what": message}] if _DECIDE.search(message) else [])]


def deepen(rows_: list[dict], message: str, cards: dict) -> list[dict]:
    """In a plan of pieces the short web pieces become the deep one, when the user asked for depth."""
    from ..pieces import chain
    if not wanted(message) or not any(r.get("use") in ("search_web", "research_job", "advise_job", "research_and_decide", "deep_research") for r in rows_):
        return rows_
    out, moved = [], {}                               # moved: old place -> new place, for the numbers in "from"
    for n, r in enumerate(rows_, 1):
        use, have = r.get("use"), any(x.get("use") == "deep_research" for x in out)
        new = {"use": "deep_research", "what": r.get("what") or message}
        if use in ("search_web", "research_job", "advise_job", "research_and_decide", "deep_research"):
            out += [] if have else [new]
            if use in ("research_and_decide", "advise_job"):
                out.append({"use": "choose", "what": r.get("what") or message})
        elif use == "write_file" and have and _own_file(message) and _own_file(message).lower() in str(r.get("what")).lower():
            pass                                      # the app writes the report itself, from the claims
        elif use != "check_facts" or not have:        # every claim is checked already
            source = {k: moved.get(v, v) for k, v in (r.get("from") or {}).items()}
            out.append(dict(r, **{"from": source}) if source else {k: v for k, v in r.items() if k != "from"})
        moved[n] = len(out)
    wired, bad = chain.check(out, cards)
    return rows_ if bad else wired


def _own_file(message: str) -> str:
    """The file the user wants the report in, or ""."""
    name = next((m[1] for m in _INTO.finditer(str(message or ""))), "")
    # "then write docs/PLAN.md for our tool" is another file; "... and write docs/AIDER.md", "the report to x.md" is this one
    return name if name and (not _NEXT.search(message) or re.search(r"\b(?:report|findings|results?|summary|it|that|them|everything|all)\b[^.\n]{0,40}" + re.escape(name), message, re.I)) else ""


def step(plan, now: dict) -> tuple[bool, str]:
    """Runs (or goes on with) the research of this step. plan: the driver. Finished stages show up as done steps in front of this one."""
    from .. import agent_web, search_chain
    from ..workplan import store
    base, goal = getattr(plan, "base", None), plan.lt.goal_id
    message = store.message(goal) or plan.message
    about = ((plan._dstate().get("pieces") or {}).get(str(now["id"])) or {}).get("fill", {}).get("what") or message
    table = Table(Path(base) / "config" / "research" / f"{goal}-{now['id']}.json", about)
    for tool, args in (("web_search", {"query": "x"}), ("web_fetch", {"url": "https://example.com"})):
        if plan.gate_of_tools and plan.gate_of_tools(tool, args):
            return False, "The user's permission settings do not let the app use the web by itself (Tools page, Permissions)."
    agent_web.setup(base)

    def read(url: str) -> dict:
        number = plan.count() + 1
        try:
            page, why = pages.read(url, plan.opt("web.browser") is not False), ""
        except ValueError as exc:
            page, why = None, str(exc)
        store.call(goal, now["id"], plan.chat, 100_000 + number + len(table.d["pages"]), "web_fetch", url, f"deep:{url}", "deep research", bool(page), False, why or page["title"])
        if page is None:
            raise ValueError(why)
        return page

    def note(title: str, text: str) -> None:
        order = [s["id"] for s in plan.steps()]
        new = store.add(goal, "check", title, by_app=True)
        at = order.index(now["id"])
        store.reorder(goal, [*order[:at], new, *order[at:]])
        store.close(next(s for s in plan.steps() if s["id"] == new), text[:600], "", "high")
        tasktree.advance(goal)

    run = Run(table, plan.ask, lambda words: search_chain.hits(words, plan.opt), read,
              {"pages": int(plan.opt("web.deep_pages")), "minutes": int(plan.opt("web.deep_minutes")), "rounds": int(plan.opt("web.deep_rounds"))}, note, plan.ask_deep)
    try:
        run.go()
    except ValueError as exc:
        table.save()
        return False, str(exc)
    d = table.d
    if not d["claims"]:
        return False, f"Nothing could be found out: {table.count_read()} pages were read and no claim could be checked."
    where = table.path.with_suffix(".md")
    where.write_text(report.with_quotes(d), encoding="utf-8")
    wish, saved, failed = _own_file(message), "", ""
    if wish:
        try:
            args = {"path": str(plan._full_path(wish) or Path(plan._proot() or Path(base) / "config" / "research") / wish), "content": d["report"] + "\n"}
            if plan.gate_of_tools and plan.gate_of_tools("write_file", args):
                raise ValueError("the permission settings want your yes for writing there")
            plan._run("write_file", args)
            saved = args["path"]
            store.call(goal, now["id"], plan.chat, plan.count() + 200_000, "write_file", saved, f"write:{saved}", "the report", True, True, "written by the app")
        except (ValueError, OSError) as exc:
            failed = str(exc)
    st = plan._dstate()
    st["research"] = {"file": str(where), "table": str(table.path), "saved": saved, "failed": failed}
    plan._dsave(st)
    told = (f"The app wrote the report to {saved}." if saved else "The app shows the user the whole report under your answer.") + " So do not repeat it: tell the user the short answer in 3 to 6 sentences, only from these points."
    return True, told + "\n" + report.handover(d, str(where), 2700)


def shown(kept: dict) -> str:
    """Under the last answer: the report itself, or the file it was asked for in."""
    if kept.get("saved"):
        return f"\n\nThe report is in {kept['saved']}. With every quote it rests on: {kept['file']}\n"
    try:
        text = Path(kept["file"]).read_text(encoding="utf-8").split("\n## Every claim with its quote", 1)[0].rstrip()
    except OSError:
        return ""
    return ("\n\nThe file you asked for could not be written: " + kept["failed"] if kept.get("failed") else "") + f"\n\n---\n\n{text}\n\nThe same with every quote it rests on: {kept['file']}\n"
