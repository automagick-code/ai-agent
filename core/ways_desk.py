"""HOW IT RUNS RIGHT, at the command desk (his word 12-28 21:49). Before a command: did this form fail here not long ago, and is the right one known? Then the right one runs in its place, or, when it asks for something else, the model is told so once before anything runs.
After a command: did it work where another form of it had failed? Then both are kept (core/learn.py), also when the model found the right form by itself. No model is asked.
Nothing here is for good: a form gets a new try after 30 days, when its file or program changed, when a file that was missing is there, or when the kept form fails too."""
from __future__ import annotations

import re
import time

from . import cards, learn, run_forms
from .desk_card import COMMON, programs
from .desk_fix import Fix, too_much
from .desk_sort import NOT_ALLOWED, PROGRAM

HALF_HOUR, KEPT = 1800, 8
FETCHES = re.compile(r"\b(?:install|upgrade|restore|sync|ensurepip|venv)\b", re.I)      # after that the same command may work for another reason
_open: dict[tuple, list] = {}                         # (chat, project folder) -> the forms that failed not long ago
_told: set = set()                                    # (chat, card, find): said once


class Ways:
    def __init__(self, desk) -> None:
        self.desk = desk
        chat = getattr(getattr(desk.runner, "access", None), "chat_id", None)
        self.chat = chat if isinstance(chat, str) else f"desk {id(self)}"

    def _known(self, built, env: bool = True) -> list[Fix]:
        try:
            return learn.known(built.text, built.cwd, self.desk.root, self.desk.project, env) if self.desk.runner else []
        except Exception:                             # no memory: nothing is known, the work goes on
            return []

    def _form(self, built) -> run_forms.Form:
        env = self.desk.more.get("env")
        return run_forms.Form(built.text, built.cwd, env if isinstance(env, dict) else {})

    # ---------- before ----------
    def before(self, built) -> tuple[Fix | None, str]:
        """(the form to run in its place, "") or (None, what the model is told, nothing runs) or (None, "")."""
        if self.desk.more.get("background"):
            return None, ""
        form = self._form(built)
        for good in self._known(built):
            one = good.one
            if not self._sure(one, form, built) or one.get("env") and all(form.env.get(k) == v for k, v in one["env"].items()):
                continue
            if one.get("plain") and not too_much(built.text, good.text, built.cwd, good.cwd, True):
                return good, ""
            key = (self.chat, good.row["id"], one["find"])
            if self.desk.strict and self.desk.cards and key not in _told:
                _told.add(key)
                return None, f"This form is known to fail {self._where(good)}: {self._why(one)}. What worked: {self.line(good)}. Take that if it does what you want; the same command sent once more runs as you wrote it."
        return None, ""

    def _sure(self, one: dict, form, built) -> bool:
        """Seen working by the app, about this very file or program, and nothing speaks for a new try."""
        if not one.get("whole") or one.get("bad") or not form.thing or one.get("about") != form.thing and not self._starter(one):
            return False
        return time.time() - float(one.get("at") or 0) < run_forms.AGAIN and not run_forms.moved_on(one.get("stamp") or "") and not any((form.cwd / w).exists() for w in one.get("absent") or [])

    @staticmethod
    def _starter(one: dict) -> bool:
        """python3 -> python: it is the same for whatever stands behind it."""
        return bool(re.fullmatch(r"[\w.]+", one["find"]) and re.fullmatch(r"[\w.]+(?: -m [\w.]+)?", one["put"])) and one["find"] != one["put"] and str(one["whole"]).startswith(one["put"])

    @staticmethod
    def _why(one: dict) -> str:
        return next((f["why"] for f in reversed(one.get("failed") or []) if f.get("why")), "") or one.get("why") or "it was wrong before"

    @staticmethod
    def _where(good: Fix) -> str:
        return "everywhere" if good.row["project_id"] is None else "in this project"

    def line(self, good: Fix) -> str:
        env, folder = good.one.get("env") or {}, good.one.get("cwd")
        return good.text + (f" (with {', '.join(f'{k}={v}' for k, v in env.items())})" if env else "") + ("" if folder is None else f" (in the folder {folder or 'of the project'})")

    def note(self, old, good: Fix) -> str:
        return f"The app knew that \"{old.text}\" fails {self._where(good)} ({self._why(good.one)}) and ran this in its place: {self.line(good)}. Use this form from now on."

    # ---------- after ----------
    def used(self, good: Fix, ok: bool) -> None:
        """The kept form ran in place of the other one. Failed as a command: it is not put in any more before it has worked again."""
        self._count(good.row, good.one, ok)

    def _count(self, row: dict, one: dict, ok: bool) -> None:
        fresh = cards.get(row["id"])
        hit = next((f for f in (fresh or {}).get("card", {}).get("fixes") or [] if learn._same(one)(f)), None)
        if hit:
            hit.update({"last": int(time.time()), "times": int(hit.get("times") or 0) + 1, "bad": 0} if ok else {"bad": int(hit.get("bad") or 0) + 1})
            cards.quiet(row["id"], fresh["card"])

    def worked(self, built) -> str:
        """It ran as it was written. A form that was held for wrong is forgotten; one that failed before gets its right form."""
        form, rows = self._form(built), _open.get((self.chat, self.desk.root), [])
        for good in self._known(built):
            one = good.one
            if one.get("env") and all(form.env.get(k) == v for k, v in one["env"].items()):
                self._count(good.row, one, True)
            elif one.get("whole") and one.get("about") == form.thing and not one.get("his"):
                learn.drop(good.row, one)
                self.desk.log(f"DESK: forgotten, it works again: {built.text}")
        if FETCHES.search(built.text):
            _open.pop((self.chat, self.desk.root), None)
            return ""
        fresh = [r for r in rows if time.time() - r["time"] < HALF_HOUR and r["form"].key() != form.key()]
        mates = [r for r in fresh if run_forms.same_wish(r["form"], form) and (not r["program"] or run_forms.only_started(r["form"], form))]
        _open[(self.chat, self.desk.root)] = [r for r in fresh if r not in mates]
        if not mates or not form.thing.startswith("program:") and run_forms.code_changed(self.desk.root, mates[0]["time"]):
            return ""                                 # its code was changed in between: maybe that was what helped
        return self.keep(mates, built, form)

    def keep(self, mates: list, built, form) -> str:
        last, right = mates[-1]["form"], form.text if form.text in built.text and form.text else built.text
        env = {k: v for k, v in form.env.items() if last.env.get(k) != v}
        new = Fix(right, form.cwd, mates[-1]["why"] or "it was wrong before and worked like this", by="worker")
        kept = learn.keep(last.raw, new, mates[-1]["cwd"], self.desk.root, self.desk.project, getattr(self.desk.runner, "opt", None), True, self.facts(last, form, [{"form": r["form"].raw[:300], "why": r["why"]} for r in mates], env=env))
        if kept:
            self.desk.log(f"DESK: the model found the right form itself, kept for {kept}: {right}")
        return kept

    def facts(self, old, new, failed: list, env: dict | None = None, plain: bool = False) -> dict:
        where = self.desk.cards.place if self.desk.cards else lambda word, cwd: None
        return {"about": old.thing or new.thing, "failed": failed, "plain": plain or run_forms.same_wish(old, new) and run_forms.plain(old, new), "env": env, "stamp": run_forms.stamp_of(new, old, where), "absent": run_forms.absent(old)}

    def failed(self, built, why) -> None:
        """This form failed, and the app could not mend it. Maybe the model finds the right one."""
        form = self._form(built)
        if not form.thing or why.kind == NOT_ALLOWED or why.cause == "time" or why.kind == PROGRAM and form.thing == "tests":
            return
        rows = [r for r in _open.get((self.chat, self.desk.root), []) if r["form"].key() != form.key()]
        _open[(self.chat, self.desk.root)] = [*rows, {"form": form, "cwd": built.cwd, "why": why.why[:160], "time": time.time(), "program": why.kind == PROGRAM}][-KEPT:]
        if len(_open) > 200:
            _open.pop(next(iter(_open)))

    # ---------- what is not here ----------
    def not_here(self, old: str, new: str, cwd) -> str:
        """A mended line that starts a program which is not on this PC is no way at all."""
        if not self.desk.cards:
            return ""
        had = {c.name for c in programs(old)}
        return next((c.name for c in programs(new) if c.name not in had and c.name not in COMMON and c.name and self.desk.cards.place(c.word, cwd) is None), "")
