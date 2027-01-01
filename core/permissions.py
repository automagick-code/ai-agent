"""Whole groups of tools (allow / ask / off), the folders, and everything policy.py needs to know about a path."""
from __future__ import annotations

import time
from pathlib import Path

from . import grants, held, home, important, mine, options, places

ACTIONS = ("read", "change", "delete", "run", "web", "input")
MODES = ("allow", "ask", "off")
DEFAULTS = {a: "ask" if a == "input" else "allow" for a in ACTIONS}        # whole groups; the finer rules are in options.py and policy.py


def modes(settings: dict) -> dict:
    saved = settings.get("permissions") or {}
    return {a: saved.get(a) if saved.get(a) in MODES else DEFAULTS[a] for a in ACTIONS}


def check_edits(settings: dict) -> bool:
    """Run a project's tests after the model changed its code? On unless switched off."""
    return settings.get("check_edits") is not False


def default_folder(base: Path) -> Path:
    """The project that holds this app, so "ai agent" works without being told. A copy to use, not to build on: his folder for projects (before 12-27: AgentWork in his user folder)."""
    base = Path(base)
    return base if (base / "AGENTS.md").is_file() else home.work(base) or base / "Projects"


class Access:
    def __init__(self, app, chat_id: str = "") -> None:
        settings = app.settings.load()
        self.base, self.chat_id, self.settings = app.base, chat_id, app.settings
        self.opt = options.Options(settings)
        self.modes = modes(settings)
        self.any = bool(settings.get("any_folder"))
        listed = [str(f) for f in settings.get("folders") or [] if str(f).strip()]
        self.roots = [Path(f).expanduser().resolve() for f in listed] or [default_folder(app.base).resolve()]
        self.listed = list(self.roots)       # as he set them, for the Tools page
        self.trial = bool(self.opt("keep.trial"))
        place = home.work(app.base, self.trial)
        if place:                            # real jobs have a folder of their own, test runs another one (core/home.py)
            place.mkdir(parents=True, exist_ok=True)
            self.roots = [place.resolve(), *(r for r in self.roots if r != place.resolve())]
        self.project = default_folder(app.base).resolve()
        self.protected = (app.base / "config").resolve()   # holds these permissions
        self.warned: set = set()             # what the model was told to think twice about in this reply
        self._made = None
        self.allowed: set = set()            # (switch, exact thing) he said yes to for the step that runs now
        self.place_now = None                # its folder
        self.project_now = None              # the number of the project this chat belongs to (core/runner.py)
        self.asked_for: set = set()          # programs on his list as "ask" that he was asked about in this reply
        self.hands = False                   # he has said yes to mouse and keyboard: that counts for this whole reply
        self.by_guard = False                # ... or the security bot said it for him: then special steps ask again (core/guard_steps.py)
        self.last_trash = None               # where the delete tool put the last thing

    # ---------- what is known about a path ----------
    def own(self, path: Path) -> bool:
        """The app's own settings, memory and copies."""
        return any(path == p or p in path.parents for p in (self.protected, home.kept(self.base).resolve()))

    def important(self) -> dict:
        table = important.table(self.base, self.opt, self.roots)
        if not any(why.startswith("a program file") for why in table.values()):
            return table
        fresh = {p for p, at in mine.load(self.base).items() if time.time() - at < 6 * 3600}      # it wrote that file today itself: a helper of the job, not the heart of his program
        return {p: why for p, why in table.items() if not (why.startswith("a program file") and str(p) in fresh)}

    def why_important(self, path: Path) -> str:
        table = self.important()
        return table.get(path) or next((table[p] for p in path.parents if p in table), "")

    def locks(self) -> list[Path]:
        return [self._full(x) for x in self.opt.lines("important.lock")]

    def locked(self, path: Path) -> bool:
        return any(path == x or x in path.parents for x in self.locks())

    def own_files(self) -> set[str]:
        """What it made itself in the last days (keep.mine)."""
        if self._made is None:
            oldest = time.time() - float(self.opt("keep.mine")) * 86400
            self._made = {p for p, at in mine.load(self.base).items() if at >= oldest}
        return self._made

    def made_it(self, path: Path) -> bool:
        return str(path) in self.own_files()

    def made(self, new=(), gone=()) -> None:
        mine.note(self.base, new, gone)
        self._made = None

    def hold(self, name: str, args: dict, why: str, shown: str, about=()) -> int:
        return held.add(self.base, self.chat_id, name, args, why, shown, about)

    def log(self, name: str, args: dict, why: str, reason: str) -> None:
        held.log(self.base, self.chat_id, name, args, why, reason)

    # ---------- paths ----------
    def _full(self, text: str) -> Path:
        path = Path(str(text or ".")).expanduser()
        return (path if path.is_absolute() else self.roots[0] / path).resolve()

    def _check(self, path: Path, way: str) -> Path:
        """The second lock: a path whose row says No is refused even if nobody asked policy.py first."""
        kind = places.kind(self, path)
        ways = (way, "delete") if way == "change" else (way,)      # the delete tool comes through here too
        if self.opt(f"file.{kind}.{way}") in ("no", "ask", "later") and not (self.any and kind == "outside") and not any(
                (f"file.{k}.{w}", grants.key_of(path)) in self.allowed or grants.has(self.base, f"file.{k}.{w}", path, self.project_now) == "yes" for w in ways for k in {kind, "important"}):
            from .policy import PLACE, NotRun
            raise NotRun(f"{path} belongs to: {PLACE[kind]}. The user has switched off {'reading' if way == 'read' else 'changing'} these on the Tools page. "
                         "Another way to do the same is not allowed either.")
        return path

    def resolve_for(self, name: str, text: str) -> Path:
        """For the rules: the path itself, before anything is refused."""
        path = self._full(text)
        if name in ("write_file", "edit_file", "delete") and self.own(path):
            raise ValueError("The app's own settings cannot be changed by tools.")
        return path

    def resolve(self, text: str) -> Path:
        """Relative paths start in the first folder."""
        return self._check(self._full(text), "read")

    def writable(self, text: str) -> Path:
        path = self._full(text)
        if self.own(path):
            raise ValueError("The app's own settings cannot be changed by tools.")
        if self.locked(path):
            from .policy import NotRun
            raise NotRun(f"{path} is locked by the user. It can be read, not changed or deleted.")
        return self._check(path, "change")
