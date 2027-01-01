"""Waits for the user to press Allow or Deny. He can say something with it (his wish, 12-28 00:15: "reply to an ask with something like yes, but ..."): a yes with words runs, and the model reads them after it;
"change it first" does not run it, the model does it anew in his way; a no with words says what to do instead. "Why?" lets the model say why it needs this, before he decides."""
from __future__ import annotations

import secrets
import threading
import time

from . import live, steer

WAIT_SECONDS = 600
_pending: dict[str, list] = {}
_story: dict[str, object] = {}                        # chat -> gives its messages, while it works (web/api_agent.py): for "Why?"


def wait(info: dict):
    """Generator: yields the question, then pings (so a closed page is noticed). Returns True (allowed), False (denied) or None (no answer in time)."""
    asked = info                             # core/activity.py reads in it who said yes
    if callable(info.get("guard")):          # the security bot: has he said yes already? (core/guard.py)
        go, why, quote = yield from live.call("Looking whether you allowed this already", info["guard"])
        if go is True:
            asked["said"] = "guard"
            yield {"type": "tool", "name": "security bot", "detail": f"you said: {quote}"[:200], "ok": True, "result": f"Not asked again. {why}"[:600]}
            return True
        if info.get("soft"):                 # it may ask, but has to want it (core/asking.py)
            asked["said"] = "soft"
            return False
        info = dict(info, detail=f"{info.get('detail') or ''}\n\nWhy you are asked: {why}".strip())
    key, began = secrets.token_hex(8), time.time()
    entry = _pending[key] = [threading.Event(), False, {"summary": str(info.get("summary") or ""), "detail": str(info.get("detail") or ""), "at": time.time(), "chat": "", "reason": str(info.get("reason") or ""), "about": [list(a) for a in info.get("about") or ()]}]
    try:
        yield dict({k: v for k, v in info.items() if not callable(v) and k not in ("wait", "about", "hint", "soft")}, **({"switch": True} if info.get("about") else {}), type="approve", id=key)
        for _ in range(int(info.get("wait") or WAIT_SECONDS)):
            if entry[0].wait(1):
                asked["said"] = "you" if entry[1] else "no" if entry[1] is False else "later"
                asked.update(note=entry[2].get("note", ""), change=entry[2].get("change", False), alone=entry[2].get("alone", False))
                return entry[1]
            yield {"type": "ping"}
        return None                       # nobody answered
    finally:
        asked["waited"] = time.time() - began         # this time is his, not the agent's (core/diary.py)
        _pending.pop(key, None)


def belongs(key: str, chat: str) -> None:
    """The chat a question came from (core/turns.py tells)."""
    if entry := _pending.get(key):
        entry[2]["chat"] = chat


def waiting() -> list[dict]:
    """Every question that waits for a click now, the oldest first."""
    return [{"id": key, **entry[2]} for key, entry in list(_pending.items()) if not entry[0].is_set()]


def why(key: str, port: int, more: str = "") -> str:
    """The model says why it needs this. more: his own question about it."""
    from . import ask_model
    entry = _pending.get(key)
    if not entry:
        raise ValueError("That question is no longer waiting.")
    if not port:
        raise ValueError("No model is loaded.")
    q = entry[2]
    lines = []
    for m in (_story.get(q["chat"]) or list)()[-40:]:
        if m.get("role") == "system":
            continue
        text = " ".join(str(m.get("content") or "").split("\n__NOTE__")[0].split())
        calls = "; ".join(f"{c['function']['name']} {c['function']['arguments'][:300]}" for c in m.get("tool_calls") or [])
        if text or calls:
            who = {"user": "USER", "tool": "RESULT"}.get(m["role"], "YOU")
            lines.append(f"{who}: {text[:1500 if who == 'USER' else 500]}{' [called ' + calls + ']' if calls else ''}")
    text = "\n".join(lines)[-9000:]
    asked = f"What happened until now:\n{text}\n\nYou now want to do this, and the user has to allow it:\n{q['summary']}\n{q['detail'][:2000]}\n\n"
    asked += (f"He asks you about it: \"{more[:600]}\"\nAnswer him in plain words, two to four short sentences." if more.strip() else
              "Tell him in plain words, he is no programmer, two to four short sentences: why you need this for his job, what it changes on his PC, and what you would do without it.")
    asked += " Say honestly when you are not sure, or when it is not really needed."
    got = ask_model.asker(port)(asked, {"type": "object", "required": ["answer"], "additionalProperties": False, "properties": {"answer": {"type": "string"}}}, "You are the assistant that works on this PC for the user. He asks about something you want to do.")
    return str(got.get("answer") or "").strip()[:1500]


def about(key: str) -> tuple[list, str]:
    """What "always" would count for, and the chat."""
    entry = _pending.get(key)
    return (entry[2]["about"], entry[2]["chat"]) if entry else ([], "")


def answer(key: str, allowed: bool | None, note: str = "", change: bool = False, alone: bool = False) -> None:
    """allowed None = later: the job goes on, the question waits on his list. note: his words with it. change: not run, but wanted in his way. alone: a timed job, nobody was there; that is no "no" of his."""
    entry = _pending.get(key)
    if not entry:
        raise ValueError("That question is no longer waiting.")
    entry[2]["alone"] = alone
    if note := str(note or "").strip()[:4000]:
        allowed = allowed and not change if allowed is not None else None
        entry[2].update(note=note, change=change)
        said = "his yes to" if allowed else "his answer, change it first, to" if change else "his no to"
        steer.add(entry[2]["chat"], f"{note}\n__NOTE__ [app note] The user wrote this with {said}: {entry[2]['summary'][:300]}")      # his own words stand alone before the mark: the security bot counts only those
    entry[1] = allowed
    entry[0].set()
