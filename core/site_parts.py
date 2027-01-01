"""LEARNING MODE: WHAT IS WHAT ON A WEBSITE (his words 12-31 19:02 and 19:05: "point out things ... hey, this section is a thread", "map what it sees to what it knows is there"). Not a macro and no training of the model: a name, what it does, and how such a thing is built on the page.
One thread he points at is enough: all built the same way are found, on other pages of the website too (extension/parts.js). He shows it on the page itself (extension/teach.js), or the model finds what repeats and asks him in the chat (tool browser, op parts and name).
config/site_parts.json: {website: [{id, name, does, way, example, by: he or model, at}]}. What HE said is never changed by the model."""
from __future__ import annotations

import re
import secrets
import time
from pathlib import Path

from . import site_rules
from .store import JsonStore

MOST = 60
_WAY = re.compile(r"[a-z][a-z0-9-]*(?:(?:\.(?:[\w-]|\\.)+)+|(?:\[(?:role|data-testid)=\"[^\"\\\]]{1,80}\"\])*)", re.I)


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_parts.json")


def load(base) -> dict:
    return {k: [p for p in v if isinstance(p, dict) and p.get("name") and p.get("way")] for k, v in _store(base).load().items() if isinstance(v, list)}


def of(base, host: str) -> list[dict]:
    rows = load(base)
    return rows.get(max((n for n in rows if n == host or site_rules.fits(host, [n])), key=len, default=""), [])


def _words(text, most: int) -> str:
    return " ".join(str(text or "").replace("<<<", "").replace(">>>", "").split())[:most]


def put(base, site: str, part: dict, by: str = "he") -> dict:
    """One more, or the same name once more: then the newer one counts."""
    name, way = _words(part.get("name"), 40), [str(s) for s in part.get("way") or []][:5]
    if not name:
        raise ValueError("It needs a name, such as: thread.")
    if not way or not all(_WAY.fullmatch(s) and len(s) < 300 for s in way):
        raise ValueError("The app could not work out how this is built. Point at something a little bigger or smaller.")
    row = {"id": secrets.token_hex(4), "name": name, "does": _words(part.get("does"), 200), "way": way, "example": _words(part.get("example"), 160), "by": by, "at": time.time()}
    site = site_rules.entry(site_rules.clean(site))

    def work(d: dict) -> dict:
        rows = [p for p in d.get(site) or [] if isinstance(p, dict)]
        same = [p for p in rows if str(p.get("name")).lower() == name.lower() or p.get("way") == way]
        if by == "model" and any(p.get("by") == "he" for p in same):
            raise ValueError("The user has named this himself already. His word stays.")
        return {site: [*[p for p in rows if p not in same], row][-MOST:]}
    _store(base).change(work)
    return row


def change(base, site: str, id_: str, drop: bool = False, **more) -> None:
    """His hand on the page Browser: other words, or away with it."""
    def work(d: dict) -> dict:
        rows = []
        for p in d.get(site) or []:
            if p.get("id") == id_:
                if drop:
                    continue
                p = {**p, **{k: _words(v, 40 if k == "name" else 200) for k, v in more.items() if k in ("name", "does") and (v or k == "does")}, "by": "he"}
            rows.append(p)
        return {site: rows or None}
    _store(base).change(work)


# ---------- for the model ----------
def _ways(parts: list[dict]) -> list[dict]:
    return [{"name": p["name"], "way": p["way"]} for p in parts]


def told(base, host: str, tab, most: int = 7000) -> str:
    """Under the text of a page: its known parts, in order. "" = nothing is known, or nothing of it is here."""
    parts = of(base, host)
    if not parts:
        return ""
    found = tab.parts("known", _ways(parts)) or []
    if not found:
        return "\n(Parts of this website are known, but none of them is on this page. Does it look like they should be: the website was changed, op parts.)"
    does = {p["name"]: p["does"] for p in parts}
    shown = {n for g in found for n in [g["name"], *(h[0] for i in g["items"] for h in i["has"])]}
    out = ["PARTS OF THIS PAGE THAT ARE KNOWN (numbers in [ ] are for op click):", *(f"{n} = {does[n]}" for n in does if does[n] and n in shown)]
    for g in found:
        out.append(f"{g['name']}{': ' + str(g['count']) + ' on this page' if g['count'] > 1 else ''}")
        for at, i in enumerate(g["items"], 1):
            no = lambda n: f" [{n}]" if n else ""      # noqa: E731
            out.append(f"{at}. " + ("; ".join(f"{name}: {text}{no(n)}" for name, n, text in i["has"]) if i["has"] else i["text"] + no(i["n"])))
    text = "\n".join(out)
    return "\n" + (text[:most].rsplit("\n", 1)[0] + "\n(more of them on the page, op read shows all of its text)" if len(text) > most else text)


def unknown(base, host: str, tab) -> str:
    """op parts: what is known, what repeats and nobody has named, and what to do with it."""
    parts = of(base, host)
    got = tab.parts("unknown", _ways(parts)) or {}
    out = ["Known on this website: " + ("; ".join(f"{p['name']}{' (' + p['does'] + ')' if p['does'] else ''}{'' if p['by'] == 'he' else ', your own guess'}" for p in parts) or "nothing yet") + "."]
    out += [f"[{n}] stands {count} times in the same way, for example: {text}" for n, count, text in got.get("groups") or []]
    out += [f"[{n}] a button without words{', in the code: ' + code if code else ''}" for n, code in got.get("bare") or []]
    if len(out) == 1:
        return out[0] + " Nothing else repeats on this page."
    return "\n".join(out) + "\nWhat you are sure of: op name (number, text: \"name: what it does\"). What you are not sure of: ask the user in the chat, one at a time, and say what it looks like. He can also show you on the page itself: op teach."


def named(base, host: str, tab, n: int, text: str, his: bool) -> str:
    name, _, does = str(text).partition(":")
    got = tab.parts("pattern", n)
    if not got:
        raise ValueError("That number is not on the page any more. Use op parts again.")
    row = put(base, host, {"name": name, "does": does, **got}, "he" if his else "model")
    return f"Kept for {site_rules.entry(host)}: {row['name']}, {got['count']} on this page. It is found on other pages of this website too."
