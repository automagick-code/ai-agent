"""May this tool call run? The answer comes from the switches on the Tools page (core/options.py), never from the model.

yes    it runs.
On this page there are only switches now (his word 01-01 13:25): on = yes, off = all the others, and off means: the model may ask (core/asking.py), he allows it once or for good (core/grants.py).
think  it is not run the first time; the model is told what is special and may send it again with why.
ask    the user is asked; no answer in time = later.
later  it goes on the user's list and the model carries on with other work.
no     refused, with the reason and what is allowed instead."""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from . import act_rules, danger, downloads, grants, guard, his_browser, kinds, only_text, options, places, send_rules

PLACE = {p[0]: p[1] for p in options.PLACES}
ACT = {a[0]: a[1] for a in options.ACTS}


class NotRun(ValueError):
    """Refused or held back. Not a fault of the tool, and nothing to work around."""


class Never(NotRun):
    """Refused because HE set it to never or off. ids: the settings that say so; about: what it is, in words (core/once.py)."""

    def __init__(self, text: str, ids=(), about: str = "") -> None:
        super().__init__(text)
        self.ids, self.about = list(ids), about


class Verdict:
    """The strictest answer so far, and why."""

    def __init__(self, access=None) -> None:
        self.access, self.about = access, []           # about: [(switch, the exact thing, in words)], for what hangs on a switch of his
        self.hint = ""                                 # a better way, told with the soft no
        self.answer, self.why, self.lines = "yes", [], []
        self.say = ""                                  # a refusal in words of its own
        self.hard, self.ids = False, []                # hard: the app forbids it, not a setting of his; ids: settings that say no

    def add(self, answer: str, why: str, line: str = "", sw: str = "", key="") -> None:
        """sw: the switch this hangs on; key: the exact thing a yes for good counts for."""
        if answer == "yes":
            return
        if sw and self.access is not None:
            kept = grants.has(self.access.base, sw, key, getattr(self.access, "project_now", None))
            if kept == "yes":
                return
            if kept == "never":
                answer, why = "no", f"{why}. He said that he does not want to be asked about this"
            elif answer != "think":
                answer = "ask"
                self.about.append((sw, str(key), (why if sw == "do.opened" else line or why)[:200]))
        if options.ORDER[answer] > options.ORDER[self.answer]:
            self.answer, self.why, self.lines = answer, [], []
        if answer == self.answer:
            if why not in self.why:
                self.why.append(why)
            if line and line not in self.lines:
                self.lines.append(line)


def place(access, verdict: Verdict, path: Path, way: str, line: str = "") -> str:
    """Adds what the files table says about this path. Returns the kind of place."""
    kind = places.kind(access, path)
    answer = access.opt(f"file.{kind}.{way}")
    if kind == "outside" and access.any:
        answer = "yes"
    if way != "read" and access.locked(path):
        verdict.add("no", f"{path} is locked by the user", line)
        return kind
    why = access.why_important(path)
    said = {"important": f"{path} is important: {why}"}.get(kind, f"{path} belongs to: {PLACE[kind]}")
    verdict.add(answer, f"{said}. It would be {'deleted' if way == 'delete' else 'changed' if way == 'change' else 'read'}", line, f"file.{kind}.{way}", path)
    return kind


def command(access, text: str, cwd: Path) -> Verdict:
    verdict, whole_text = Verdict(access), text
    text = only_text.bare(text, access.opt("run.shell"))      # the words of a note are no command
    texts = [text, *(t for _n, t in danger.scripts(text, cwd))]
    if (line := next(filter(None, map(his_browser.opened_by, texts)), "")):
        now = act_rules.said(access.base, "browser", "\n".join(texts), access.opt("do.browser"))[0]
        verdict.add(now, "Open something in your own browser", line, "do.browser", line)
        verdict.hint = "" if now == "yes" else his_browser.say(access.opt("browser.on") is True)
    if any(his_browser.around(t) for t in texts):
        verdict.hard = True
        verdict.add("no", "This reaches for the line to the user's browser past the app")
    if (loop := next(filter(None, (kinds.into_itself(t, cwd) for t in texts)), None)):
        verdict.hard = True
        verdict.add("no", "This copies a folder into itself, again and again", loop[0])
        whole = loop[0].rstrip("*").rstrip("\\/") or "."
        verdict.say = (f"This would copy {loop[0]} into a folder that lies inside of it, and Windows then copies the copy too, again and again. Leave the new folder out: "
                       f"robocopy \"{whole}\" \"{loop[1]}\" /E /XD \"{loop[1]}\" (robocopy ends with 1 when all went well). For single files there is no need: the app keeps a copy of every file before it is changed.")
    acts, touched = kinds.look(text, cwd)
    verdict.add(act_rules.said(access.base, "commands", "\n".join(texts), access.opt("do.commands"))[0], ACT["commands"], "", "do.commands", whole_text)
    for act, line in acts.items():
        if act != "send":
            now, by = act_rules.said(access.base, act, "\n".join([*texts, line]), access.opt(f"do.{act}"))
            verdict.add(now, ACT[act] + (f" ({by})" if by else ""), line, f"do.{act}", line)
    for r in downloads.named(access.base, "\n".join(texts) if len(texts) > 1 else text, cwd):
        verdict.add(access.opt("do.opened"), f"Use something that was downloaded: {r['name']}", downloads.story(r), "do.opened", r.get("sha256") or r["path"])
    for answer, why, line in send_rules.said(access.base, texts, acts.get("send", ""), access.opt("do.send")):
        verdict.add(answer, why, line, "do.send", line)
    if "delete" in acts and access.modes["delete"] != "allow":
        verdict.add("no" if access.modes["delete"] == "off" else "ask", "Deleting (the whole group)", acts["delete"])
    for name, way, line in touched:
        path = Path(name).expanduser()
        if any(c in name for c in "*?"):
            path = path.parent
        if way == "read" and not places.secret(name):      # programs are started and looked at everywhere
            continue
        if access.own(path) and way != "read":        # what is left of reading here are keys: they follow their own row (12-26: "type config\\mcp.json" went through)
            verdict.add(act_rules.said(access.base, "self", "\n".join(texts), access.opt("do.self"))[0], "This is the app's own settings folder", line, "do.self", text)
            continue
        place(access, verdict, path, way, line)
    if "delete" in acts:
        for path, why in access.important().items():       # named without its folder, or inside a script
            if re.search(r"(?<![\w.])" + re.escape(path.name) + r"(?![\w.])", acts["delete"]):
                verdict.add(access.opt("file.important.delete"), f"{path} is important: {why}. It would be deleted", acts["delete"], "file.important.delete", path)
    return verdict


def files(access, name: str, args: dict, path: Path) -> Verdict:
    """For the file tools."""
    verdict = Verdict(access)
    way = {"write_file": "change", "edit_file": "change", "delete": "delete"}.get(name, "read")
    place(access, verdict, path, way)
    if name == "delete" and path.is_dir():
        for inside, why in access.important().items():
            if path in inside.parents:
                verdict.add(access.opt("file.important.delete"), f"{inside} is in it, and that is important: {why}", "", "file.important.delete", path)
                break
        for inside in access.locks():
            if path in inside.parents:
                verdict.add("no", f"{inside} is in it, and that is locked by the user")
    if way == "change" and path.is_file():
        gone = _emptied(name, args, path)
        if gone >= access.opt("important.empty") and places.kind(access, path) == "important":
            verdict.add(access.opt("file.important.delete"),
                        f"{path} is important: {access.why_important(path)}. This takes {gone}% of it away, which is like deleting it", "", "file.important.delete", path)
    return verdict


def _emptied(name: str, args: dict, path: Path) -> int:
    """How much of the file disappears, in percent. A rewrite of about the same size is a normal change."""
    try:
        before = path.stat().st_size
    except OSError:
        return 0
    if before < 400:
        return 0
    if name == "write_file":
        after = len(str(args.get("content") or "").encode("utf-8", "replace"))
    else:
        after = before - len(str(args.get("old_text") or "").encode("utf-8", "replace")) + len(str(args.get("new_text") or "").encode("utf-8", "replace"))
    return max(0, round(100 * (before - after) / before))


def settle(access, name: str, args: dict, verdict: Verdict) -> dict | None:
    """None = run it. A dict = the question for the user. NotRun = not now, with the reason for the model."""
    if verdict.answer == "yes":
        return guard.doubt(access, name, args, verdict)      # None, or a question when it can not be undone and the security bot is on
    why = "; ".join(verdict.why[:4])
    ids = [] if verdict.hard else list(verdict.ids)
    whole, lines = str(args.get("command") or args.get("path") or "")[:800], "\n".join(verdict.lines[:6])
    shown = f"The part this is about:\n{lines}\n\nThe whole command:\n{whole}" if lines and args.get("command") and lines.strip() != whole.strip() else lines or whole      # he could not tell what it was about (01-01 16:40)
    if verdict.answer == "no" and verdict.say:
        raise Never(verdict.say, ids, why)
    if verdict.answer == "no":
        raise Never(f"{why}. The user has switched this off on the Tools page. This is not an error, and another way to do the same is "
                    "not allowed either. Do what you can without it, and say in your report what you left out and why.", ids, why)
    if verdict.answer == "think":
        key = (name, str(args.get("command") or args.get("path") or ""))
        reason = " ".join(str(args.get("why") or "").split())
        if reason and any(k == key or k[0] == name == "run_command" and difflib.SequenceMatcher(None, k[1], key[1]).ratio() > 0.6 for k in access.warned):      # the same thing in other words is the second time too (12-26: three times for one pip install)
            access.log(name, args, why, reason)
            return guard.doubt(access, name, args, verdict)
        access.warned.add(key)
        raise NotRun(f"Think twice first. {why}. Is this really what the job needs, and is it the right file? If yes, send the same call "
                     "again with why: your reason in one sentence. Then it runs at once; the user does not have to be there. If not, do it another way.")
    if verdict.answer == "later":
        number = access.hold(name, args, why, shown)
        raise NotRun(f"{why}. This needs the user, who may be away. It is on their list now (number {number}). Do not wait and do not try it "
                     "another way: go on with everything that does not depend on it, and mention it in your report.")
    return {"summary": f"Wants to: {why}", "detail": shown, "wait": access.opt("answers.wait"), "hold": lambda: access.hold(name, args, why, shown, verdict.about),
            **({"about": verdict.about} if verdict.about else {}), **({"hint": verdict.hint} if verdict.hint else {}), **({} if any(sw == "do.self" or sw.startswith("file.secrets.") for sw, _k, _l in verdict.about) else guard.spare(access, name, args, verdict, shown))}      # its own permissions and his keys: always his own click
