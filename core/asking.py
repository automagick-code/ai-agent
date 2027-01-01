"""THE FIRST NO IS SOFT (his words 01-01 13:25 and 13:57). The model wants something whose switch is off: it is told so, and asked whether it is worth a question. Sends it the same call again, he is asked, with Once, In this project, Always, No, Later.
With Smart permissions on, his own words are looked at first (core/guard.py): did he clearly ask for exactly this, it runs without a question. Only for what hangs on a switch (question["about"]); other questions come as before."""
from __future__ import annotations

import difflib
import json

from .policy import NotRun

MARK = "The user has this switched off"
SOFT = (MARK + ": {what}. He would rather not have it done, but you may ask him. Is there a good way without it, take that. Is it important for the job, send exactly the same call again"
        "{why}: then he is asked and decides. Do not do it another way.")


def _key(name: str, args: dict) -> tuple[str, str]:
    what = args.get("command") or args.get("path") if name in ("run_command", "write_file", "edit_file", "delete", "read_file") else None
    return name, str(what or json.dumps({k: v for k, v in args.items() if k not in ("why", "files")}, sort_keys=True, default=str))[:4000]


def soften(access, name: str, args: dict, question: dict | None) -> dict | None:
    """Behind the gate. The first time: NotRun with the soft no (or the security bot looks first). The second time: the question goes to him."""
    if not question or not question.get("about") or question.get("once"):      # once: he asked for it himself, and the box says so already
        return question
    key = ("asks", *_key(name, args))
    if any(k == key or len(k) == 3 and k[:2] == key[:2] and name == "run_command" and difflib.SequenceMatcher(None, k[2], key[2]).ratio() > .8 for k in access.warned):      # a small change in the command is still the same wish
        question = {k: v for k, v in question.items() if k != "guard"}
        question["reason"] = " ".join(str(args.get("why") or "").split())[:400] or question.get("reason") or ""
        return {k: v for k, v in question.items() if k != "reason" or v}
    access.warned.add(key)
    text = SOFT.format(what=str(question["summary"]).removeprefix("Wants to: ").rstrip("."), why=" with why: your reason in one plain sentence for him" if name in ("run_command", "write_file", "edit_file", "delete") else "") + (f" {question['hint']}" if question.get("hint") else "")
    if "guard" in question:
        return {**question, "soft": text}
    raise NotRun(text)
