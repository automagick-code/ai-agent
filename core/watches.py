"""WATCH THIS FOR ME (his wish; 12-28: "basically a workflow"): a timed job that looks at one value again and again, a price, a date, a number, a word, remembers it, and keeps quiet until it matters.
How to look stands in the job flow "Watch this for me", which he can change. The app does the rest: it takes the value out of the last lines, looks whether it really stood in what the model read, compares it with the last one, and keeps the row of values with the timer."""
from __future__ import annotations

import json
import re
import time

TELLS = {"change": "when it changes", "below": "when it is at or below", "above": "when it is at or above", "always": "each time"}
NAME, KEEP, MISSES = "Watch this for me", 200, 3
FLOW = """1. Is an address given: read that page. Its own tools first; do they fail, the browser: open it, and look at the page itself (op look).
2. Is no address given: search, and open the pages that fit best, up to five.
3. Take the value from what stands there NOW. Never from memory, never estimated, never from the last time. Several offers: the lowest one that is really the thing asked for (the right model, the right condition, still to be had). An auction that is still running is no price.
4. Do nothing else on the page: buy nothing, send nothing, sign in nowhere.
5. The very last lines of the answer:
VALUE: the value alone, as it stands there, such as $519.99
SOURCE: the address where it stands
6. It can not be seen: VALUE: not found, and in the line before it what stood in the way."""
_VALUE = re.compile(r"^[\s*_`>-]*VALUE[\s*_`]*:\s*[*_`]*(.+?)[*_`\s]*$", re.I | re.M)
_SOURCE = re.compile(r"^[\s*_`>-]*SOURCE[\s*_`]*:\s*[<(*_`]*(https?://[^\s>)*`]+)", re.I | re.M)
_NONE = re.compile(r"^\W*(?:not found|none|n/?a|unknown|not (?:visible|available|there)|no value)\b", re.I)


def number(text) -> float | None:
    """519.99 out of "$519.99", 1299 out of "1,299.00 USD", 1299 out of "1.299,00 €"."""
    m = re.search(r"-?\d[\d.,' \u00a0]*", str(text or ""))
    if not m:
        return None
    t = re.sub(r"[' \u00a0]", "", m[0]).rstrip(".,")
    if "," in t and "." in t:
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif t.count(",") == 1 and len(t.split(",")[1]) != 3:
        t = t.replace(",", ".")
    elif "," in t or t.count(".") > 1:
        t = t.replace(",", "") if "," in t else t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def fields(args: dict) -> dict:
    """What a watch has beside the usual parts of a timer."""
    tell, limit = str(args.get("tell") or "change").strip().lower(), None
    if tell not in TELLS:
        raise ValueError(f"tell is one of: {', '.join(TELLS)}.")
    if tell in ("below", "above"):
        limit = number(args.get("limit"))
        if limit is None:
            raise ValueError("At or below which number? Fill in limit.")
    url = str(args.get("url") or "").strip()[:1000]
    if url and not re.match(r"https?://\S+$", url):
        url = "https://" + url if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", url) else ""
        if not url:
            raise ValueError("The address looks like https://www.example.com/page. It may also stay empty.")
    return {"tell": tell, "limit": limit, "url": url}


def order(base, e: dict) -> str:
    from . import flows
    path = flows.made(base, NAME, FLOW)
    return (f"Watch this for the user: {e['what']}{chr(10) + 'Address: ' + e['url'] if e.get('url') else ''}\n\nFollow the workflow in the file {path}, one step after the other, as it stands there."
            "\n\n(This was started by a timer the user set. Nobody is at the PC: ask nothing. You only look. The app compares the value with the last one, so do not write about that.)")


def read(said: str) -> tuple[str, str]:
    """(value, address) out of the answer; "" = it was not seen."""
    found = _VALUE.findall(said)
    value = " ".join(found[-1].split()).strip("*_` ")[:200] if found else ""
    source = _SOURCE.findall(said)
    return "" if not value or _NONE.match(value) else value, source[-1] if source else ""


def stood_there(base, chat: str, value: str) -> bool:
    """Was it really in what the tools gave back in this run? A value from the model's memory is no value. Is there nothing to look into, it counts."""
    from . import transcript
    try:
        rows = json.loads(transcript._file(base, chat).read_text(encoding="utf-8")).get("history") or []
    except (OSError, ValueError, AttributeError):
        return True
    text = " ".join(str(m.get("content") or "") for m in rows if m.get("role") == "tool")
    if not text:
        return False
    n = number(value)
    if n is None:
        return re.sub(r"\W+", " ", value).lower().strip() in re.sub(r"\W+", " ", text).lower()
    return any(number(x) == n for x in re.findall(r"\d[\d.,'\u00a0]*\d|\d", text))


def matters(e: dict, value: str, before: str | None) -> bool:
    n, was = number(value), number(before) if before else None
    if e["tell"] == "always" or before is None:       # the first time he hears what it is now, so he knows that it works
        return True
    if e["tell"] in ("below", "above") and n is not None:
        fits = lambda x: x is not None and (x <= e["limit"] if e["tell"] == "below" else x >= e["limit"])      # noqa: E731
        return fits(n) and (not fits(was) or n != was)
    if n is not None and was is not None:
        return n != was
    return re.sub(r"\W+", " ", value).lower() != re.sub(r"\W+", " ", before).lower()


def done(base, e: dict, chat: str, said: str) -> str:
    """After one look: keeps the value with the timer. Gives what he is told, "" = nothing."""
    from . import timers
    value, source = read(said)
    odd = bool(value) and not stood_there(base, chat, value)
    with timers._lock:
        d = timers._load(base)
        row = next((r for r in d["rows"] if r["id"] == e["id"]), None) or dict(e)
        seen = row.get("seen") or []
        before = seen[-1]["value"] if seen else None
        if value and not odd:
            row["seen"], row["missed"] = [*seen, {"at": time.time(), "value": value, "url": source}][-KEEP:], 0
        else:
            row["missed"] = int(row.get("missed") or 0) + 1
        timers._save(base, d)
    if not value or odd:
        if row["missed"] != MISSES and not (row["missed"] == 1 and not seen):
            return ""
        why = f"It named {value}, but that did not stand in anything it had read, so it does not count." if odd else (said.strip()[-600:] or "It gave no answer.")
        return f"**Watching: {e['what']}**\n\nI could not see it{f' {MISSES} times in a row' if row['missed'] == MISSES else ''}. {why}\n\nIt goes on by itself."
    if not matters(e, value, before):
        return ""
    if before is None:
        return f"**Watching: {e['what']}**\n\nNow: **{value}**{' ' + source if source else ''}\n\nFrom now on you only hear from it {TELLS[e['tell']]}{' ' + format(e['limit'], ',g') if e.get('limit') is not None else ''}."
    return f"**{e['what']}: {value}**\n\nBefore: {before}.{' ' + source if source else ''}"
