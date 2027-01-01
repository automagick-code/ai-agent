"""The tool "phone": the model tells him something on his phone, or sends him a file. Only in the prompt while a way is switched on (page Security, Trusted connections). It goes to nobody but him."""
from __future__ import annotations

from . import kept, may, on, outbox

SPEC = {"type": "function", "function": {"name": "phone", "description": "Sends to the user over his trusted connection (Telegram, mail or another one he switched on), wherever he is; nobody else gets it. Only when he asks for it (\"send it to me on Telegram\", \"tell me on my phone\", \"mail me the file\") or a job flow or timed job says so; an answer to a message he sent from there goes back by itself. "
        "op: tell (text: short, understood alone) or file (path, text). For a timed job set phone true in the tool timer: then its result goes there.",
        "parameters": {"type": "object", "required": ["op"], "properties": {"op": {"type": "string"}, "text": {"type": "string"}, "path": {"type": "string"}}}}}


def _to(access) -> str:
    """Where it goes: to the connection he writes from, else to the one for results of jobs. Its own settings count."""
    return may.way(access.chat_id) or outbox.usual(access.base)


def _opt(access):
    return may.rules(access) if may.way(access.chat_id) else kept.opt(access.base, _to(access))


def gate(access, args: dict) -> dict | None:
    from .. import places, policy
    if not on():
        raise policy.NotRun("The phone is not connected (page Security, Trusted connections). Say it in the chat.")
    verdict, op = policy.Verdict(), str(args.get("op") or "").strip().lower()
    if access.opt("tool.phone") == "off":
        raise policy.NotRun("The user has switched the tool phone off.")
    if access.opt("tool.phone") == "ask":
        verdict.add("ask", "send this to you, outside this PC", str(args)[:800])
    if op == "file":
        if places.secret(str(args.get("path") or "")):
            raise policy.NotRun("Key files and passwords are never sent out of this PC.")
        verdict = policy.files(access, "read_file", args, access.resolve_for("read_file", str(args.get("path") or "")))
        if (way := _opt(access)("phone.files_out")) != "yes":
            verdict.add(way, "send this file to you, outside this PC" if way == "ask" else "Sending files out", str(args.get("path"))[:300])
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
    opt = _opt(access)
    if outbox.many(int(opt("phone.most"))):
        raise ValueError(f"That would be more than {opt('phone.most')} messages in an hour, the user's limit. Put it into one message later, or say it in the chat.")
    outbox.put(access.base, text, file=str(path), to=_to(access) if op == "file" or may.way(access.chat_id) else "")
    return "It is on its way to his phone." + (" It is his quiet time now, so he gets it afterwards." if outbox.quiet(opt) else "")
