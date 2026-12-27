"""The tool "phone": the model tells him something on his phone, or sends him a file. Only in the prompt while a way is switched on (page Security, Trusted connections). It goes to nobody but him."""
from __future__ import annotations

from . import on, outbox

SPEC = {"type": "function", "function": {"name": "phone", "description": "Sends to the user's own phone, wherever he is; nobody else gets it. Only when he asks for it (\"tell me on my phone\", \"send me the file\") or a job flow or timed job says so; an answer to a message he sent from the phone goes there by itself. "
        "op: tell (text: short, understood alone) or file (path, text). For a timed job set phone true in the tool timer: then its result goes there.",
        "parameters": {"type": "object", "required": ["op"], "properties": {"op": {"type": "string"}, "text": {"type": "string"}, "path": {"type": "string"}}}}}


def gate(access, args: dict) -> dict | None:
    from .. import policy
    if not on():
        raise policy.NotRun("The phone is not connected (page Security, Trusted connections). Say it in the chat.")
    verdict, op = policy.Verdict(), str(args.get("op") or "").strip().lower()
    if access.opt("tool.phone") == "off":
        raise policy.NotRun("The user has switched the tool phone off.")
    if access.opt("tool.phone") == "ask":
        verdict.add("ask", "send this to your phone", str(args)[:800])
    if op == "file":
        verdict = policy.files(access, "read_file", args, access.resolve_for("read_file", str(args.get("path") or "")))
        if (way := access.opt("phone.files_out")) != "yes":
            verdict.add(way, "send this file to your phone" if way == "ask" else "Sending files to the phone", str(args.get("path"))[:300])
    return policy.settle(access, "phone", args, verdict)


def run(access, args: dict) -> str:
    op, text = str(args.get("op") or "").strip().lower(), str(args.get("text") or "").strip()
    if op not in ("tell", "file"):
        raise ValueError("op is tell or file.")
    path = access.resolve(args.get("path")) if op == "file" else ""
    if op == "file" and not path.is_file():
        raise ValueError(f"There is no file {path}.")
    if op == "tell" and not text:
        raise ValueError("text: what he is told.")
    if outbox.many(int(access.opt("phone.most"))):
        raise ValueError(f"That would be more than {access.opt('phone.most')} messages in an hour, the user's limit. Put it into one message later, or say it in the chat.")
    outbox.put(access.base, text, file=str(path))
    return "It is on its way to his phone." + (" It is his quiet time now, so he gets it afterwards." if outbox.quiet(access.opt) else "")
