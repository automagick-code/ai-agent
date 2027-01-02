"""WHAT STANDS ON NEVER, AND HE ASKS FOR IT HIMSELF (his word 12-29 23:27: "a never and then a question box would only be initiated by me via command"). Never stays never for the model: it can not bring this box up.
When a setting forbids a step (policy.Never), his own messages of this chat are looked at the way the security bot does it (guard.py). Did he clearly ask for exactly this, he gets a box: "You have this on Never. This one time?" Else it is refused as always. The settings are not changed.
Not in timed work, not from outside, not without Smart permissions, and not for what the app itself forbids (its own settings, a folder copied into itself, websites on a warning list, websites he put on never by name)."""
from __future__ import annotations

from types import SimpleNamespace

from . import guard, options, site_own
from .policy import Never, NotRun

SAY = "You have this on Never. Do it this one time, because you asked for it?"


class Over(options.Options):
    """His settings, with a few of them read differently for one step."""

    def __init__(self, opt, over: dict) -> None:
        self.saved, self.first, self.over = getattr(opt, "saved", {}), opt, over

    def __call__(self, id_: str):
        return self.over[id_] if id_ in self.over else self.first(id_)

    def lines(self, id_: str) -> list[str]:
        return self.first.lines(id_)


def on(access) -> bool:
    return guard.on(access) and access.opt("answers.never") == "ask" and not guard._alone(access.chat_id)


def begin(access) -> None:
    """Before each step: what was lifted for the last one counts no more. Mouse and keyboard stay lifted for the reply, as with every other yes to them."""
    lift(access, dict(getattr(access, "lifted", None) or {}))


def lift(access, over: dict) -> None:
    if not hasattr(access, "plain"):
        if not over:
            return
        access.plain = (access.opt, access.modes)
    opt, modes = access.plain
    access.over = over
    access.opt = Over(opt, over) if over else opt
    access.modes = {**modes, **{k[5:]: v for k, v in over.items() if k.startswith("mode.")}}


def did(access, name: str) -> None:
    """The step was let through: with mouse and keyboard one yes counts until the reply is finished."""
    if name == "computer" and getattr(access, "over", None):
        access.lifted = {**(getattr(access, "lifted", None) or {}), **access.over}


def card(access, name: str, args: dict, no: NotRun, again) -> dict:
    """The box, or the refusal goes on. again() = the usual look at the step."""
    if not isinstance(no, Never) or not no.ids or not on(access):
        raise no
    shown, by = str(args.get("command") or args.get("path") or args.get("text") or args)[:800], access.by_guard
    go, _why, _quote = guard.decide(access, name, args, SimpleNamespace(why=[f"use {name}: {no.about}"], lines=[]), shown)
    access.by_guard = by                              # here his words only bring the box, the box is the yes
    if not go:
        raise no
    lift(access, {**(getattr(access, "over", None) or {}), **{i: "on" if i.startswith("tool.") else "yes" if i.startswith("file.") else "ask" for i in no.ids}})
    question = dict(again() or {"summary": f"Wants to: {no.about or 'use ' + name}", "detail": shown, "wait": access.opt("answers.wait")})
    question.pop("guard", None)
    return {**question, "summary": f"{SAY} {question['summary']}", "once": True}


def words(access, way: str) -> bool:
    """He wrote "with mouse and keyboard" and has them off: then the model is shown the tool, or it could not even try."""
    return way in ("hands", "natural") and on(access)
