"""Several outside services in a row, like the web search (search_chain.py): the first one of the role is asked, and only when it refuses the next one he put there. A busy one rests for a while.
What was sent, who answered and what it cost is kept for him in outside_sent.json beside his chats (the newest 40)."""
from __future__ import annotations

import threading
import time

from . import activity, home, live, outside, outside_clean, outside_keys, outside_send, plan_view

_rest: dict = {}                                      # (service, model) -> not before
_lock = threading.Lock()
KEPT = 40
MANY = 4                                              # asked at the same time, at most


class Nobody(Exception):
    """None of them answered; the text says why, one after the other."""


def price(got: dict) -> str:
    """What it cost, as far as the service says so."""
    a, b = got["tokens"]
    size = f"{a:,} tokens in, {b:,} out" if a is not None and b is not None else ""
    cost = got["cost"]
    said = f"cost ${cost:.4f}" if cost else "cost nothing" if cost == 0 or got.get("free") else "it did not say what it cost"
    return f"{said} ({size})" if size else said


def names(rows: list, at_once: bool = False) -> str:
    return (" and " if at_once else ", and if that one refuses ").join(r["contact"]["name"] if r.get("contact") else f"{r['service']['name']} ({r['model']})" for r in rows)


def ask(base, role: str, rows: list, text: str) -> dict:
    """rows: of outside.line(). text goes out exactly as it is. {"text", "service", "model", "cost", "tokens", "said" (for him), "before" (who refused, and why)}"""
    wrong, seconds = [], outside.load(base)["seconds"]
    for row in (r for r in rows if r["service"]["kind"] != "way"):      # those with instructions are asked by the local model (contacts.py)
        s, at = row["service"], (row["service"]["url"], row["model"])
        if live.stopped():
            raise Nobody("you stopped it")
        if _rest.get(at, 0) > time.time():
            wrong.append(f"{s['name']}: busy, asked again after {time.strftime('%H:%M', time.localtime(_rest[at]))}")
            continue
        live.say(f"Asking {s['name']} ({row['model']})")
        try:
            got = outside_send.ask(s, outside_keys.key(base, s["id"]), row["model"], text, seconds)
        except (outside_send.Refused, ValueError) as exc:
            if getattr(exc, "rest", 0):
                _rest[at] = time.time() + exc.rest
            why = outside_clean.secrets(base, str(exc))
            wrong.append(f"{s['name']}: {why}")
            _keep(base, {"role": role, "service": s["name"], "model": row["model"], "said": f"no answer: {why}", "text": text})
            continue
        _rest.pop(at, None)
        got.update(service=s["name"], model=got["model"] or row["model"], free=outside.free(s, row["model"]), before=wrong)
        got["said"] = f"{got['service']}, {got['model']}, {price(got)}"
        _keep(base, {"role": role, "service": s["name"], "model": got["model"], "said": price(got), "text": text})
        return got
    raise Nobody("; ".join(wrong) or "no service is ready")


def several(base, role: str, rows: list, text: str) -> dict:
    """All of them at once, each with the same text; the answers stand one below the other. Nobody only when not one of them answered."""
    rows, got, wrong = [r for r in rows if r["service"]["kind"] != "way"][:MANY], {}, {}

    def one(n: int, row: dict) -> None:
        try:
            got[n] = ask(base, role, [row], text)
        except Exception as exc:                      # one that fails does not take the others along
            wrong[n] = f"{names([row])}: {outside_clean.secrets(base, str(exc))}"
    live.say(f"Asking {len(rows)} at once")
    threads = [threading.Thread(target=one, args=[n, r], daemon=True) for n, r in enumerate(rows)]
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads) and not live.stopped():
        time.sleep(.2)
    if not got:
        raise Nobody("; ".join(wrong.values()) or "you stopped it")
    good = [got[n] for n in sorted(got)]
    return {**good[0], "text": good[0]["text"] if len(good) == 1 else "\n\n".join(f"## {names([rows[n]])}\n{got[n]['text']}" for n in sorted(got)), "service": " and ".join(g["service"] for g in good),
            "model": ", ".join(g["model"] for g in good), "said": "; ".join(g["said"] for g in good), "before": list(wrong.values())}


def _file(base):
    return home.kept(base) / "outside_sent.json"


def _keep(base, row: dict) -> None:
    with _lock:
        try:
            activity.asked_outside(base, row)
            plan_view.save(_file(base), [{"at": time.time(), **row}, *plan_view.load(_file(base), [])][:KEPT])
        except (OSError, TypeError, ValueError):
            pass                                      # the list is for looking back; nothing depends on it


def sent(base) -> list[dict]:
    return plan_view.load(_file(base), [])
