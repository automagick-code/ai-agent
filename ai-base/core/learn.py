"""The learning loop: failed, failed, worked. The app asks one question: what made the difference, and where does that belong?
The answer is checked, saved as a new version of the tool's card, and watched (see cards.note_call).

Many fixes belong to the job, not to the tool. Then nothing, or a checklist, is kept instead of a rule."""
from __future__ import annotations

import json
import re

from . import cards, held, items

SHAPE = {"type": "object", "properties": {
    "same_aim": {"type": "boolean"}, "difference": {"type": "string"},
    "where": {"type": "string", "enum": ["only_now", "this_kind_of_job", "this_project", "this_tool_everywhere"]},
    "keep": {"type": "string", "enum": ["nothing", "rule", "example", "fix", "setting", "recipe", "checklist"]},
    "text": {"type": "string"}, "keywords": {"type": "string"}, "name": {"type": "string"}, "value": {"type": "string"},
    "find": {"type": "string"}, "put": {"type": "string"}, "keep_first": {"type": "string"}, "keep_last": {"type": "string"}}}
SHAPE["required"] = list(SHAPE["properties"])

QUESTION = """You used tools. These calls failed, then one worked.

{failed}

This worked:
{worked}

What is on the card of {tool} now:
{card}

same_aim: did the last call reach what the failed ones were after? If not: keep = nothing.
difference: what made it work, in one sentence. Name the real cause, not "I changed the command".
where: only_now = a slip, or something that will not come back. this_kind_of_job = about this sort of work, whatever the tool.
  this_project = true only here (its folders, its Python, its way to run tests). this_tool_everywhere = true for {tool} on this PC.
keep, the one that helps most next time:
  nothing. Right for typing slips, a wrong file name, a bug in the code that is fixed now, and what the card says already.
  rule: text = one short sentence that can be followed before the call.
  example: text = the call that works, exactly.
  fix: the app changes such a command by itself from now on. find = a piece of the FAILED command ({{n}} = a number, {{x}} = anything),
    put = what comes there instead ("" = left out), keep_first or keep_last = show only so many lines (a number or {{n}}), else "".
    Only when the change is always right.
  setting: name = cwd, seconds, PATH or an environment variable; value = what it must be.
  recipe: a command worth its own name (how to run the tests, build, start): name = short_name, text = what it does,
    value = the command that worked; a part that differs each time becomes {{blank}}.
  checklist: when the cause differs every time ("why does this not run"): text = what to look at, in order, to find it. keywords = words for such a job.
Every text must make sense alone, weeks later, to somebody who saw none of this: name the command, the file and the folder. Not "it worked when".
Empty fields: ""."""


def _words(args: dict) -> set[str]:
    text = " ".join(str(v) for k, v in args.items() if k not in ("why", "content", "new_text", "cwd", "seconds", "background", "env"))
    text = re.sub(r"\S*(?:\.exe|\.cmd)\b|(?:[A-Za-z]:)?(?:[\w.\- ]*[\\/])+", " ", text)        # which Python and which folder say nothing about the aim
    return {w.lower() for w in re.findall(r"[\w.\-]{3,}", text)}


def alike(a: dict, b: dict) -> bool:
    """Could these two calls be after the same thing? Only then is the model asked."""
    x, y = _words(a), _words(b)
    return bool(x and y) and len(x & y) >= 0.4 * min(len(x), len(y))


def _show(name: str, args: dict, limit: int = 700) -> str:
    return f"{name} " + json.dumps({k: v for k, v in args.items() if v not in ("", None)}, ensure_ascii=False)[:limit]


class Learner:
    """One per reply."""

    def __init__(self, base, opt, ask=None, project_id=None, chat: str = "", goal=None, folder: str = "", quiet: bool = False) -> None:
        self.base, self.opt, self.ask, self.project_id, self.chat = base, opt, ask, project_id, chat
        self.goal, self.folder, self.quiet = goal or (lambda: None), folder, quiet
        self.failed: dict[str, list] = {}
        self.asked = self.count = 0

    def result(self, name: str, args: dict, ok: bool, error: str = "") -> str:
        """After every tool call. Returns what was learned, for the model and the page, or ""."""
        self.count += 1
        if not ok:
            self.failed.setdefault(name, []).append((self.count, dict(args), str(error)))
            return ""
        if not (self.opt("learn.on") and self.ask and not self.quiet) or self.asked >= self.opt("learn.most"):
            return ""
        for tool, rows in list(self.failed.items()):
            rows[:] = [r for r in rows if self.count - r[0] <= 12]              # long ago: another matter
            fit = [r for r in rows if alike(r[1], args)]
            if len(fit) >= self.opt("learn.after"):
                self.failed.pop(tool)
                self.asked += 1
                try:
                    return self._question(tool, fit[-4:], name, args)
                except Exception as exc:              # learning must never stop the work
                    return f"(Learning question failed: {str(exc)[:160]})"
        return ""

    def _question(self, tool: str, rows: list, name: str, args: dict) -> str:
        card = cards.merged(tool, self.project_id)
        said = self.ask(QUESTION.format(
            tool=tool, worked=_show(name, args), card="\n".join("- " + str(x) for x in card["rules"] + card["examples"] + card["fixes"])[:1800] or "(nothing)",
            failed="\n\n".join(f"{_show(tool, a)}\n-> {e[:500]}" for _n, a, e in rows)), SHAPE)
        if said.get("same_aim") is not True or said.get("keep") in (None, "nothing") or said.get("where") == "only_now":
            return ""
        return self.keep(tool, said, rows, args)

    def keep(self, tool: str, said: dict, rows: list, args: dict) -> str:
        what, why = said["keep"], " ".join(str(said.get("difference") or "").split())[:300]
        project = self.project_id if said.get("where") == "this_project" else None
        if what == "checklist" or said.get("where") == "this_kind_of_job":
            text = str(said.get("text") or why).strip()
            if len(text) < 10:
                return ""
            answer = items.apply(self.base, {"op": "add", "type": "lesson", "text": text, "keywords": said.get("keywords") or "", "keep": "always",
                                             "source": "learned from a failed call"}, self.goal(), items.decider(self.ask))
            return f"Learned about this kind of job: {text}\n({answer.splitlines()[0]})"
        call = {"op": "change", "name": tool, "what": what, "why": why, "where": "project" if project else "always", "text": str(said.get("text") or "")}
        if what == "fix":
            call["value"] = {k: said.get(k) or "" for k in ("find", "put", "keep_first", "keep_last")}
        elif what == "setting":
            call["value"] = {"name": said.get("name"), "value": said.get("value")}
        elif what == "recipe":
            call = {"op": "make", "name": said.get("name"), "about": said.get("text"), "command": said.get("value"), "where": call["where"], "why": why}
            if not _came_from(str(call["command"] or ""), str(args.get("command") or "")):
                return ""
        from . import toolbox
        try:
            return "Learned: " + toolbox.change(self.base, self.opt, call, self.project_id, self.folder, args, failed=[t for _n, a, _e in rows for t in cards.texts(tool, a) if t])
        except cards.Later:
            number = held.add(self.base, self.chat, "tool", call, f"Wants to keep what it learned about {tool}: {why}", json.dumps(call, ensure_ascii=False)[:800])
            return f"What you learned is on the user's list (number {number})."
        except ValueError as exc:                     # a fix that does not fit: better a rule than nothing
            if what == "fix" and why:
                try:
                    return "Learned: " + cards.add(tool, "rule", said.get("text") or why, why, project)
                except ValueError:
                    pass
            return f"(Not kept: {exc})"


def _came_from(recipe: str, command: str) -> bool:
    """Is this recipe the command that just worked, perhaps with blanks?"""
    from .recipes import BLANK
    parts = BLANK.split(recipe.strip())
    text = "".join(re.escape(p) if n % 2 == 0 else r"(.+?)" for n, p in enumerate(parts))
    return bool(recipe.strip()) and re.fullmatch(text, command.strip(), re.S) is not None
