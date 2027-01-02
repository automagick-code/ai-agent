"""WHAT IT DID on one day (his word, 12-27: "What it did today, that would be good"), put together from what is written down anyway: the chats, the timers' news, the undo lists, his list, notes the model wrote, tool cards, failed tools. Nothing new is recorded for it and no model is asked.
Test chats (their number begins with "try") stay out."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import activity_view, appdb, held, home, lessons, old_chats, timers

MARK = "**What it did"                                # how the evening's summary begins: it is not itself a thing that was done
MOST = 200                                            # files of one chat that are named
_NEWS = (("timer", r"\*\*Timer: (?P<what>.+?)\*\*"), ("check", r"\*\*Check: (?P<what>.+?)\*\*"), ("reminder", r"Reminder: (?P<what>.+)"))


def span(day: str) -> tuple[float, float]:
    """From midnight to midnight by this PC's clock (a day can have 23 or 25 hours)."""
    try:
        start = datetime.strptime(str(day), "%Y-%m-%d")
    except ValueError:
        raise ValueError("Which day? For example 2027-01-31.") from None
    return start.timestamp(), (start + timedelta(days=1)).timestamp()


def _test(chat) -> bool:
    return str(chat).startswith("try")


def _line(text, most: int = 160) -> str:
    """The first line that says something."""
    text = str(text or "").split("\n__NOTE__")[0]
    line = next((x.strip() for x in text.splitlines() if x.strip()), "")
    return line if len(line) <= most else line[:most - 1] + "\u2026"


def _news(text: str) -> dict:
    late = bool(re.match(r"\(This was due", text))
    body = re.sub(r"^\(This was due.*?\)\s*", "", text, flags=re.S)
    for kind, like in _NEWS:
        if hit := re.match(like, body):
            rest = body[hit.end():].strip()
            return {"kind": kind, "what": _line(hit["what"]), "said": rest[:1500], "late": late, "bad": rest.startswith(("It did not work:", "It FAILED"))}
    return {"kind": "news", "what": _line(body), "said": body[:1500], "late": late, "bad": "could not go on" in body}


def _chats(base, a: float, b: float) -> tuple[list, list, dict]:
    """(what he asked for in each chat, what timers brought, titles)."""
    asked, rang, titles, seen = [], [], {}, set()
    for c, old in old_chats._all(base):
        id_ = str(c.get("id") or "")
        if not id_ or _test(id_):
            continue
        titles[id_] = {"title": _line(c.get("title"), 80) or "Chat", "old": old}
        rows = [m for m in c.get("messages") or [] if isinstance(m, dict) and isinstance(m.get("time"), (int, float)) and a <= m["time"] / 1000 < b]
        for m in rows:
            text = str(m.get("content") or "")
            if m.get("news") and not text.startswith(MARK):
                seen.add(m["news"])
                rang.append({**_news(text), "at": m["time"] / 1000, "chat": id_})
        his = [m for m in rows if m.get("role") == "user" and str(m.get("content") or "").strip()]
        if his:
            asked.append({"chat": id_, "asks": [_line(m["content"]) for m in his][:6], "more": max(0, len(his) - 6), "at": his[-1]["time"] / 1000, "bad": [_line(m["error"]) for m in rows if m.get("error")][:3]})
    for n in timers.news_kept(base):                  # no page was open yet to put it into its chat
        if n["id"] not in seen and a <= n["at"] < b and not n["text"].startswith(MARK) and not _test(n["chat"]):
            rang.append({**_news(n["text"]), "at": n["at"], "chat": n["chat"] if n["chat"] in titles else ""})
    return sorted(asked, key=lambda x: x["at"]), sorted(rang, key=lambda x: x["at"]), titles


def _files(base, a: float, b: float) -> list[dict]:
    """From the undo lists: {chat, made, changed, deleted}. What he took back does not count."""
    out, top = [], home.kept(base) / "undo"
    for chat in sorted(top.iterdir()) if top.is_dir() else ():
        if _test(chat.name) or chat.name in ("store", "links") or not chat.is_dir():
            continue
        now: dict = {}
        for part in sorted((p for p in chat.iterdir() if p.name.isdigit() and a - 86400 <= int(p.name) / 1000 < b), key=lambda p: int(p.name)):
            try:
                data = json.loads((part / "files.json").read_text(encoding="utf-8"))
                if not a <= float(data.get("time") or 0) < b:
                    continue
                for f in data["files"]:
                    if not f.get("undone"):
                        now[f["path"]] = [now.get(f["path"], [f["before"]])[0], f.get("after", "")]
            except (OSError, ValueError, KeyError, TypeError):
                continue
        kinds = {"made": [p for p, (x, y) in now.items() if not x and y], "changed": [p for p, (x, y) in now.items() if x and y and x != y], "deleted": [p for p, (x, y) in now.items() if x and not y]}
        if any(kinds.values()):
            out.append({"chat": chat.name, **{k: v[:MOST] for k, v in kinds.items()}, "count": {k: len(v) for k, v in kinds.items()}})
    return out


def _database(base, a: float, b: float) -> tuple[list, list]:
    """(what was learned on tool cards, which tools failed)."""
    file = appdb.file(base)
    if not file.is_file():
        return [], []
    utc = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")      # noqa: E731
    try:
        with closing(sqlite3.connect(file.absolute().as_uri() + "?mode=ro", uri=True, timeout=10)) as c:
            c.row_factory = sqlite3.Row
            learned = c.execute("SELECT t.name, v.what, v.version, v.created_at at FROM tool_card_versions v JOIN tool_cards t ON t.id=v.card_id WHERE v.created_at>=? AND v.created_at<? AND v.who!='user' AND v.status!='taken back' AND t.status!='gone' ORDER BY v.id", (utc(a), utc(b))).fetchall()
            failed = c.execute("SELECT tool, chat, count(*) n, max(created_at) at, error FROM tool_calls WHERE ok=0 AND created_at>=? AND created_at<? AND coalesce(chat,'') NOT LIKE 'try%' GROUP BY tool, chat ORDER BY n DESC", (utc(a), utc(b))).fetchall()
    except sqlite3.Error:                             # a new app has no such tables yet
        return [], []
    return [{"what": f"{r['name']}: {r['what']}", "kind": "tool"} for r in learned], [{"what": r["tool"], "chat": str(r["chat"] or ""), "times": r["n"], "why": _line(r["error"])} for r in failed]


def of(base, day: str) -> dict:
    base = Path(base)
    a, b = span(day)
    asked, rang, titles = _chats(base, a, b)
    tools, failed = _database(base, a, b)
    today = a <= datetime.now().timestamp() < b
    waiting = [{"id": x["id"], "what": f"{x['name']}: {_line(x.get('shown') or x['args'].get('command') or x['args'].get('path') or '')}", "why": _line(x.get("why")), "chat": str(x.get("chat") or ""), "at": x["time"]}
               for x in held.listing(base)["items"] if x["state"] == "open" and not _test(x.get("chat")) and (today or a <= x["time"] < b)]
    learned = [{"what": f"{r['topic']}: {r['text']}", "kind": "note", "waits": bool(r.get("waits"))} for r in lessons.rows(base) if a <= float(r.get("at") or 0) < b]
    names = {str(e["id"]): _line(e["what"], 80) for e in timers.rows(base)}

    def named(row: dict) -> dict:
        """Its chat: the title and whether there is one to open. Work of a timer has a hidden chat of its own."""
        id_ = row.get("chat") or ""
        if id_.startswith(timers.MARK):
            what = names.get(id_.split("-")[1], "")
            return {**row, "title": f"Timed job: {what}" if what else "A timed job", "open": next((r["chat"] for r in rang if what and r["what"][:60] == what[:60]), "")}
        return {**row, "title": titles.get(id_, {}).get("title", ""), "open": id_ if id_ in titles else "", "old": titles.get(id_, {}).get("old", False)}

    bad = [{"what": r["what"], "why": _line(r["said"]), "times": 1, "chat": r["chat"]} for r in rang if r["bad"]] + [{"what": "The reply ended with an error", "why": e, "times": 1, "chat": r["chat"]} for r in asked for e in r["bad"]] + failed
    out = {"timed": rang, "chats": asked, "files": _files(base, a, b), "waiting": waiting, "learned": learned + tools, "failed": bad}
    try:
        look = activity_view.text(base, day)
    except (OSError, sqlite3.Error):
        look = ""
    return {"day": day, "today": today, "look": look, **{k: [named(r) if "chat" in r else r for r in v] for k, v in out.items()}}


def text(d: dict) -> str:
    """The same as plain lines: what the model reads for its summary, and what he is told when no model is there."""
    out = []

    def part(title: str, rows: list) -> None:
        if rows:
            out.append(f"{title}:\n" + "\n".join(f"- {r}" for r in rows[:25]) + (f"\n- and {len(rows) - 25} more" if len(rows) > 25 else ""))
    if d.get("look"):
        out.append(f"Worth a look, from the log (Jobs, Activity):\n{d['look']}")
    part("Timed jobs", [f"{r['what']}{' (failed)' if r['bad'] else ''}" + (f": {' '.join(r['said'].split())[:500]}" if r["said"] and r["kind"] != "news" else "") for r in d["timed"]])
    part("Chats, and what was asked there", [f"{r['title']}: {' | '.join(r['asks'])[:500]}" for r in d["chats"]])
    part("Files", [f"{r['title'] or 'a chat'}: " + ", ".join(f"{r['count'][k]} {k} ({', '.join(re.split(r'[\\/]', p)[-1] for p in r[k][:5])}{', ...' if r['count'][k] > 5 else ''})" for k in ("made", "changed", "deleted") if r["count"][k]) for r in d["files"]])
    part("Waiting for the user's yes", [r["what"] for r in d["waiting"]])
    part("Learned", [r["what"][:300] for r in d["learned"]])
    part("Went wrong", [f"{r['what']}{' ' + str(r['times']) + ' times' if r['times'] > 1 else ''}: {r['why']}" for r in d["failed"]])
    return "\n\n".join(out)
