"""WHAT STANDS BEHIND A PAGE (his word 12-31 18:58: "allow us to see what's going on behind the site"): the data a page fetches while it loads, and what lies in it for its own scripts. Tool browser, op behind.
The extension listens (extension/behind.js); headers, cookies and what was sent never come along. Here keys and passwords are taken out, and it is cut into pieces a model can read.
Not a way around a check: where a page asks whether a human is there, nothing is listened to."""
from __future__ import annotations

import json
import re
from urllib.parse import parse_qsl, urlsplit

PART, FOUND = 9000, 12
SECRET = re.compile(r"token|secret|passw|passwd|pwd|(?<![a-z])auth(?!or)|authoriz|session|sess_?id|csrf|xsrf|cookie|api_?-?key|credential|signature|jwt|bearer|(?<![a-z])otp|cvc|cvv|iban|card_?-?num|(?<![a-z])ssn", re.I)
LONGKEY = re.compile(r"(?=[^\s]*\d)(?=[^\s]*[A-Za-z])[A-Za-z0-9+/=_\-.]{40,}")
GONE = "(left out)"


def _plain(text: str) -> str:
    return LONGKEY.sub(lambda m: m[0] if "/" in m[0] and re.search(r"\.\w{2,5}$", m[0]) else GONE, text)


def clean(x, key: str = ""):
    """The same data without keys, passwords and card numbers. Addresses keep their place, not what stands behind the question mark when it is a key."""
    if isinstance(x, dict):
        return {str(k): clean(v, str(k)) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v, key) for v in x]
    if key and SECRET.search(re.sub(r"([a-z])([A-Z])", r"\1_\2", key)) and not isinstance(x, bool) and x not in (None, "", 0):
        return GONE
    if isinstance(x, str):
        if re.match(r"https?://\S+$", x):
            return address(x, 300)
        return _plain(x)
    return x


def address(url: str, most: int = 160) -> str:
    try:
        u = urlsplit(url)
        asks = "&".join(f"{k}={GONE if SECRET.search(k) or LONGKEY.fullmatch(v) else v[:60]}" for k, v in parse_qsl(u.query, keep_blank_values=True)[:12])
    except ValueError:
        return GONE
    return _plain(f"{u.scheme}://{u.hostname or ''}{u.path}")[:most] + (f"?{asks}"[:most] if asks else "")


def _data(text: str):
    text = re.sub(r"^\s*(?:\)\]\}',?|for\s*\(;;\);|while\s*\(1\);)\s*", "", text)      # what some websites put in front
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _holds(x) -> str:
    """In a few words what is in it, so that the model takes the right one."""
    if isinstance(x, list):
        return f"a list of {len(x)}" + (f", each with {', '.join(list(x[0])[:10])}" if x and isinstance(x[0], dict) else "")
    if isinstance(x, dict):
        big, todo = ("", 0), [("", x, 0)]
        while todo:
            at, now, deep = todo.pop()
            for k, v in now.items():
                if isinstance(v, list) and len(v) > big[1]:
                    big = (f"{at}{k}", len(v))
                elif isinstance(v, dict) and deep < 4:
                    todo.append((f"{at}{k}.", v, deep + 1))
        return ", ".join(list(x)[:10]) + (f"; longest list: {big[0]}, {big[1]}" if big[1] > 1 else "")
    return "text"


def rows(got: dict) -> list[dict]:
    """What came back from the extension, cleaned. The same answer twice stands once."""
    out, had = [], set()
    for where, text, cut in [(f"in the page: {name}", text, False) for name, text in got.get("inside") or []] + [(address(r["url"]), r["text"], r.get("cut")) for r in got.get("rows") or []]:
        data = _data(text)
        if data is None:
            if len(text) < 40 or hash(text) in had:
                continue
            shown = re.sub(r'("[\w\-]*(?:token|secret|passw|auth|session|csrf|cookie|key)[\w\-]*"\s*:\s*)"[^"]*"', rf'\1"{GONE}"', _plain(text), flags=re.I)
            holds = "data that is cut off" if cut else "text"
        else:
            data = clean(data)
            shown, holds = json.dumps(data, ensure_ascii=False, separators=(",", ":")), _holds(data)
            if len(shown) < 40:
                continue
        if hash(text) in had:
            continue
        had.add(hash(text))
        out.append({"where": where, "holds": holds, "text": shown, "data": data})
    return out


def listed(found: list[dict]) -> str:
    if not found:
        return "Nothing stands behind this page that is not in its text: it loads no data of its own. Use op read or op look."
    return "Behind this page:\n" + "\n".join(f"{n}. {r['where']} ({len(r['text']):,} characters): {r['holds']}"[:420] for n, r in enumerate(found[:40], 1)) + "\nop behind with a number shows one (part for more of it), with text only the entries in which these words stand."


def short(found: list[dict], most: int = 1300) -> str:
    """The list under every page: what lies there, not what is in it."""
    if not found:
        return ""
    lines = [f"{n}. {r['where'][:110]}: {r['holds'][:150]}" for n, r in enumerate(found, 1)]
    text = "\n".join(lines)
    return "DATA BEHIND THIS PAGE (op behind with a number shows one, with text finds the entries with these words; no new load):\n" + (text[:most].rsplit("\n", 1)[0] + f"\n(and more, {len(found)} in all: op behind)" if len(text) > most else text)


def find(found: list[dict], text: str) -> str:
    """The smallest entries in which all the words stand."""
    words = text.lower().split()
    hits: list = []

    def go(x, n):
        """True = something in here fits already."""
        inner = [go(v, n) for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ()) if isinstance(v, (dict, list))]
        if any(inner):
            return True
        if isinstance(x, dict) and all(w in json.dumps(x, ensure_ascii=False).lower() for w in words):
            hits.append((n, x))
            return True
        return False
    for n, r in enumerate(found, 1):
        if isinstance(r["data"], (dict, list)):
            go(r["data"], n)
        elif all(w in r["text"].lower() for w in words):
            at = max(0, r["text"].lower().find(words[0]) - 200)
            hits.append((n, r["text"][at:at + 700]))
    if not hits:
        return f"These words stand in nothing behind this page: {text[:100]!r}. op behind without text lists what is there."
    out = [f"{len(hits)} entries fit" + (f", the first {FOUND}:" if len(hits) > FOUND else ":")]
    for n, x in hits[:FOUND]:
        t = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, separators=(",", ":"))
        out.append(f"(from {n}) {t[:1200]}{' ... cut' if len(t) > 1200 else ''}")
    return "\n".join(out)[:PART * 2]


def one(found: list[dict], number: int, part) -> str:
    if not 1 <= number <= len(found):
        raise ValueError(f"There is no number {number} behind this page. op behind without a number lists what is there." if found else "Nothing stands behind this page.")
    text = found[number - 1]["text"]
    parts = max(1, -(-len(text) // PART))
    at = min(max(int(part) if str(part or "").isdigit() else 1, 1), parts)
    return f"{found[number - 1]['where']}, part {at} of {parts}:\n{text[(at - 1) * PART:at * PART]}"


def show(tab, args: dict) -> str:
    """tab.behind is kept for the page it was taken from: asking for one entry does not load the page again."""
    kept = getattr(tab, "behind", None)
    asks = args.get("number") not in (None, "") or bool(str(args.get("text") or "").strip())
    if not kept or kept[0] != tab.document() or not asks and not kept[1]:      # heard while it loaded: no second load
        kept = tab.overhear()
        kept = tab.behind = (tab.document(), rows(kept))
    if args.get("number") not in (None, ""):
        try:
            return one(kept[1], int(args["number"]), args.get("part"))
        except (TypeError, OverflowError):
            raise ValueError("number: which one of the list, such as 2.") from None
    return find(kept[1], str(args["text"]).strip()) if asks else listed(kept[1])
