"""WHAT MAY BE ANSWERED FROM OUTSIDE. The rules of the page Permissions count as always, and nothing here ever loosens one. This comes on top, while a chat works for a message from his phone:
- what needs his yes is asked on the phone only for the kinds he set to that (options phone.may.*), the rest goes on his list at the PC;
- NEVER: money, passwords, security settings, deleting without a copy: as it comes not from outside, not even where a switch at the PC says Allow, for whoever holds his phone or gets into his mail must not get that far. He can change each of them (phone.may.money ...).
core/runner.py asks look() behind its own gate; web/api_phone.py marks the chats."""
from __future__ import annotations

import contextlib
import re
import threading

from .. import guard_limits, guard_steps, kinds, places
from ..policy import NotRun
from . import kept, own

NEVER = {"money": ("Money", "Pay, buy, order, subscribe."), "secrets": ("Passwords and keys", "Reading, typing or making them, and signing in somewhere."),
         "security": ("Security and Windows itself", "Settings of this app, permissions, firewall, registry, administrator, shutting down."), "final": ("Delete without a copy", "Also throwing away saved work in git.")}
SAY = {"app": "a question of the app", "files": "changing or deleting files", "commands": "running this command", "sites": "this step on a website", "programs": "mouse and keyboard in a program", "send": "sending something out", "install": "installing or removing something"}
_STOP = (("money", "money"), ("password", "secrets"), ("security", "security"), ("always his decision", "security"), ("straight from", "security"), ("hidden", "security"), ("what would run", "security"))
_DEED = {"pay": "money", "account": "secrets", "terms": "sites", "cookies": "sites", "post": "send", "delete": "final", "confirm": "sites", "unknown": "sites"}
_LEAVES = re.compile(r"LEAVES YOUR PC")
_APP = re.compile(r"^(?:Load .* for this\?|Make (?:a project called|this a project called)|Put these on a roadmap)")
_chats: dict[str, list] = {}                          # chat -> [how often, the connection it came by]
_lock = threading.Lock()


@contextlib.contextmanager
def from_outside(chat: str, way: str = ""):
    """While this chat works for a message from his phone. way: the connection; as it comes, the one in the name of the chat."""
    with _lock:
        row = _chats.setdefault(chat, [0, ""])
        row[0], row[1] = row[0] + 1, way or own.way_of(chat) or row[1]
    try:
        yield
    finally:
        with _lock:
            _chats[chat][0] -= 1
            if not _chats[chat][0]:
                del _chats[chat]


def outside(chat: str) -> bool:
    return bool(chat) and chat in _chats


def way(chat: str) -> str:
    """The connection this chat works for now, "" = none."""
    return (_chats.get(chat) or [0, ""])[1]


def rules(access):
    """The settings of the connection it came by. One that he removed allows nothing any more."""
    if not (id_ := way(access.chat_id)):
        return access.opt
    opt = kept.opt(access.base, id_)
    return opt if own.there(access.base, id_) else lambda name: "no" if name.startswith("phone.may.") or name == "phone.files_out" else opt(name)


def _stopped(why: str) -> str:
    return next((kind for word, kind in _STOP if word in why), "")


def _command(access, args: dict, asked: bool) -> str:
    text, where = str(args.get("command") or ""), access.resolve(args.get("cwd") or ".")
    acts, touched = kinds.look(text, where)
    if any(a in acts for a in guard_limits.NEVER) or guard_limits.SECURITY.search(text):
        return "security"
    if any(places.secret(path) for path, _way, _line in touched):
        return "secrets"
    if ("send" in acts or "http" in text) and guard_limits.MONEY.search(text):
        return "money"
    if "discard" in acts or "delete" in acts and "for good" in guard_steps.final(access, text, args.get("cwd")):
        return "final"
    if asked and (kind := _stopped(guard_limits.Case(access, "run_command", args).stop)):      # it needs his yes anyway: then in doubt it is his decision at the PC
        return kind
    return "send" if "send" in acts else "install" if "install" in acts or "packages" in acts else "files" if "delete" in acts else "commands"


def kind(access, name: str, args: dict, question: dict | None) -> str:
    """Which row of the table this call belongs to. A name out of NEVER = not from outside."""
    op = str(args.get("op") or "").strip().lower()
    if name == "run_command":
        return _command(access, args, bool(question))
    if name == "code" and op == "live":
        return "commands"
    if name == "setting":
        return "security" if op == "set" else "app"
    if name == "browser":
        if op in ("password", "new_password"):
            return "secrets"
        found = {_DEED.get(d, "secrets" if d == "login" else "sites") for d in (question or {}).get("deeds") or ()}
        return next((k for k in (*NEVER, "send") if k in found), "sites")
    if name == "computer":
        return "secrets" if op == "password" else _stopped(guard_steps.window(access, args)) or "programs"
    if name in ("write_file", "edit_file", "delete", "read_file", "list_folder", "search_files", "find_files", "query_database"):
        path = str(args.get("path") or "")
        return "security" if guard_limits.SECURITY.search(path) else "secrets" if path and places.secret(path) else "final" if name == "delete" and access.opt("keep.gone") is False else "files"
    if name == "video":
        return "files"
    if name == "sandbox":
        return "send" if args.get("internet") is True else "commands"
    if name == "tool":
        return "commands"
    if name in ("phone", "note", "timer", "roadmap", "lesson", "ask_for_help", "web_search", "web_fetch", "code", "undo", "program", "search_chats", "picture"):
        return "app"
    if name == "ask_contact":
        return "send"
    why = guard_limits.Case(access, name, args).stop      # a tool of an MCP server: the app sees its name and its inputs
    return _stopped(why) or ("send" if why else "commands")


def look(access, name: str, args: dict, question: dict | None) -> dict | None:
    """Behind the usual gate. None = it runs, a dict = he is asked on the phone, NotRun = not from outside."""
    if not outside(access.chat_id):
        return question
    what = kind(access, name, args, question)
    opt = rules(access)
    own.gate_talk(opt, name)
    allowed = opt(f"phone.may.{what}")
    if what in NEVER and allowed != "no":             # his own choice on the page Trusted connections (12-27: nothing is locked)
        if allowed == "yes" and question is None:
            return None
        question = question or {"summary": f"Wants to: {NEVER[what][0].lower()} ({name})", "detail": str(args.get("command") or args)[:1500]}
        return {**question, "reach": what, "wait": int(opt("phone.wait")) * 60}
    if what in NEVER:
        raise NotRun(_not(f"{NEVER[what][0]}: the user has set that this is only done at the PC", question))
    if question is None:
        return None
    if allowed != "ask":
        raise NotRun(_not(f"This needs the user's yes, and {SAY[what]} is not to be answered from the phone", question))
    return {**question, "reach": what, "wait": int(opt("phone.wait")) * 60}


def _not(why: str, question: dict | None) -> str:
    held = question and callable(question.get("hold")) and question["hold"]()
    return (f"{why}. The user is out and writes from his phone. " + (f"It is on his list at the PC now (number {held}). " if held else "") +
            "This is not an error, and another way to do the same is not allowed either. Go on with what does not need it, and say in your answer what waits for him at the PC.")


def event(ev: dict, opt) -> bool:
    """A question that did not come from a tool (the app itself asks). May it go to the phone?"""
    text = str(ev.get("summary") or "")
    if "reach" in ev:
        return True                                   # look() has been there already
    if opt("phone.only_talk") is True:
        return False
    what = "send" if _LEAVES.search(text) else "commands" if text.startswith("Wants to run the project's tests") else "app" if _APP.match(text) else ""
    return bool(what) and opt(f"phone.may.{what}") == "ask"
