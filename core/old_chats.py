"""Nothing he or the model said gets lost (his go, 12-26): chats that fall off the list of the page are kept, one file each, and all of them can be searched, word by word, without a model.
He searches over the chat list; the model has the tool search_chats, for his exact words after its own window was cleared. A test run only ever finds its own chat."""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import chatstore, home, job_runs

_lock = threading.Lock()
SNIP, HITS = 420, 12
WORD = re.compile(r"[^\W_]+")
SMALL = set("the a an and or of to in is it i you my me we that this for on with was be do so just have like at as but not what how can".split())
SPEC = {"type": "function", "function": {"name": "search_chats", "description": "Finds the exact old words of the user or yourself again, by plain words: in this chat, also what is not in your window any more, or in all his chats. Use it when he speaks of something said earlier that you do not see. day (today, yesterday or 2027-01-31) in place of words: what was done on that day: jobs, chats, files, what went wrong, what waits for him.",
        "parameters": {"type": "object", "required": [], "properties": {"day": {"type": "string"}, "words": {"type": "string", "description": "a few words that stood there"}, "run": {"type": "string", "description": "the name of a run of a timed job: what it did, step by step"}, "all_chats": {"type": "boolean", "description": "true = not only this chat"}}}}}


def _folder(base) -> Path:
    return home.kept(base) / "chats_old"


def _file(base, id_: str) -> Path:
    name = re.sub(r"[^\w-]", "", str(id_))[:60]
    if not name:
        raise ValueError("There is no such chat.")
    return _folder(base) / f"{name}.json"


def keep(base, chats: list) -> int:
    """Chats that leave the list. Whole files or none."""
    n = 0
    with _lock:
        for c in chats:
            if isinstance(c, dict) and c.get("id") and c.get("messages"):
                file = _file(base, c["id"])
                file.parent.mkdir(parents=True, exist_ok=True)
                temp = file.with_suffix(".tmp")
                temp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
                temp.replace(file)
                n += 1
    return n


def load(base, id_: str) -> dict:
    try:
        return json.loads(_file(base, id_).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("There is no such chat.") from None


_heads: dict = {}                                     # file -> (its time, its line): they are only read anew when they changed


def heads(base) -> list[dict]:
    """The hidden chats, the newest first: {id, title, at, n}. Also those that left the list because it was full."""
    there, out = {str(c.get("id")) for c in chatstore.load(base) if isinstance(c, dict)}, []
    for file in _folder(base).glob("*.json"):
        try:
            when = file.stat().st_mtime_ns
            if (kept := _heads.get(str(file))) and kept[0] == when:
                line = kept[1]
            else:
                c = json.loads(file.read_text(encoding="utf-8"))
                said = [m for m in c.get("messages") or [] if isinstance(m, dict)]
                line = {"id": str(c.get("id")), "title": str(c.get("title") or "A chat")[:120], "at": max([m["time"] for m in said if isinstance(m.get("time"), (int, float))], default=when / 1e6), "n": len(said)}
                _heads[str(file)] = (when, line)
        except (OSError, ValueError, AttributeError):
            continue
        if line["id"] not in there:
            out.append(line)
    return sorted(out, key=lambda x: -x["at"])


def there(base, id_: str) -> bool:
    return bool(id_) and any(c["id"] == id_ for c in heads(base))


def drop(base, id_: str) -> None:
    """He deletes it, or it is back in the list."""
    with _lock:
        _file(base, id_).unlink(missing_ok=True)


def _all(base):
    now = [c for c in chatstore.load(base) if isinstance(c, dict)]
    yield from ((c, False) for c in now)
    ids = {str(c.get("id")) for c in now}
    for file in sorted(_folder(base).glob("*.json"), reverse=True):
        try:
            c = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(c, dict) and str(c.get("id")) not in ids:
            yield c, True


def _words(text: str) -> list[str]:
    return [w.lower() for w in WORD.findall(text)]


def _snip(text: str, want: list[str]) -> str:
    low = text.lower()
    at = min((p for p in (low.find(w) for w in want) if p >= 0), default=0)
    start = max(0, at - SNIP // 3)
    return ("... " if start else "") + " ".join(text[start:start + SNIP].split()) + (" ..." if start + SNIP < len(text) else "")


def find(base, text: str, only: str = "", most: int = HITS) -> list[dict]:
    """The best places first: {chat, title, old, who, at, text}. only: this chat alone."""
    said = _words(str(text))
    want = [w for w in dict.fromkeys(said) if w not in SMALL] or list(dict.fromkeys(said))
    phrase, hits = " ".join(said), []
    if not want:
        return []
    for c, old in _all(base):
        if only and str(c.get("id")) != only:
            continue
        title = str(c.get("title") or "")
        for m in c.get("messages") or []:
            body = str(m.get("content") or "") if isinstance(m, dict) and m.get("role") in ("user", "assistant") else ""
            if not body:
                continue
            have = _words(body)
            there = sum(any(h.startswith(w) for h in have) for w in want) if len(want) < 12 else sum(w in have for w in want)
            if there * 2 < len(want) or not there:
                continue
            his = m["role"] == "user"
            at = m.get("time") if isinstance(m.get("time"), (int, float)) else 0
            hits.append((there / len(want) + (.5 if len(said) > 1 and phrase in " ".join(have) else 0) + (.1 if his else 0), at, {"chat": str(c.get("id")), "title": title, "old": old, "who": "user" if his else "model", "at": at, "text": _snip(body, want)}))
    return [h for _s, _t, h in sorted(hits, key=lambda x: (-round(x[0], 2), -x[1]))[:most]]


def _day(access, which: str) -> str:
    from . import day
    if access.trial:
        return "In a test there is no such list."
    now = time.time()
    date = {"today": time.strftime("%Y-%m-%d", time.localtime(now)), "yesterday": time.strftime("%Y-%m-%d", time.localtime(now - 86400))}.get(which.lower(), which)
    day.span(date)
    return day.text(day.of(access.base, date)) or f"Nothing was done on {date}."


def tool(access, args: dict) -> str:
    if str(args.get("run") or "").strip():
        return job_runs.in_words(access.base, str(args["run"]).strip())
    if str(args.get("day") or "").strip():
        return _day(access, str(args["day"]).strip())
    if not str(args.get("words") or "").strip():
        raise ValueError("words is missing: a few words that stood there. Or day: what was done on that day.")
    here = access.trial or args.get("all_chats") is not True
    rows = find(access.base, args.get("words") or "", only=access.chat_id if here else "", most=8)
    if not rows:
        return "Nothing like that was said " + ("in this chat." + ("" if access.trial else " all_chats true looks in all of them.") if here else "in any chat.") + " Try other words that stood there."
    day = lambda ms: time.strftime("%Y-%m-%d %H:%M", time.localtime(ms / 1000)) if ms else "?"      # noqa: E731
    return "What was said, the best place first. Older words can be out of date: his newest count.\n" + "\n".join(f"- {'the user' if r['who'] == 'user' else 'you'}, {day(r['at'])}{'' if here else ', chat ' + repr(r['title'][:40])}: {r['text']}" for r in rows)
