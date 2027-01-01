"""WHAT COUNTS ON ONE WEBSITE (his word 12-27 14:00): for each website of his list everything can be set apart from the others: paying, sending, an account, terms, cookies, deleting, confirming, and words of his own.
What is not set there follows "All websites" (options browser.*). config/site_own.json: {website: {pay, post, account, terms, delete, confirm, cookies, note, most, left, until, words}}.
Paying has one answer more: "limit" = without a question, but only up to an amount, so many times, until a day, for things with these words. The app holds that, not the model: it reads the price on the page itself, and in doubt he is asked."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import options_fixed, site_rules
from .store import JsonStore

KINDS = ("pay", "post", "account", "close", "terms", "delete", "confirm", "unknown")
ANSWERS = {**{k: ("never", "ask", "words", "yes") for k in KINDS}, "cookies": ("reject", "yes")}
ANSWERS["login"] = ANSWERS["download"] = ("never", "ask", "words", "yes")
ANSWERS["private"] = ("no", "said", "yes")
ANSWERS["forget"] = ("no", "new", "all")              # core/site_forget.py
ANSWERS["clip"] = ("never", "ask", "yes")            # what is on his clipboard, into this website
ANSWERS["hands"] = ("never", "ask", "yes")           # mouse and keyboard in the tab of the job (core/hands.py)
ANSWERS["mine"] = ("keep", "show", "clean")          # cookies of a website he closes himself (core/site_mine.py)
LIMITS = ("most", "left", "until", "words")           # of paying
ANSWERS["pay"] = ("never", "ask", "words", "limit", "yes")
_MONEY = r"(?:[$€£¥]|USD|EUR|GBP|US\$|CHF)"
_NUM = r"(\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d\d?)?|\d[\d.,']*\d|\d)"
PRICE = re.compile(rf"{_MONEY}\s?{_NUM}|(?<![\d.,]){_NUM}\s?{_MONEY}", re.I)
TOTAL = re.compile(r"\b(?:order total|grand total|total|to pay|amount due|you pay|gesamt\w*|summe|zu zahlen|zahlbetrag|montant|importe)\b", re.I)
ON_THE_WAY = re.compile(r"check ?out|basket|cart|warenkorb|kasse|proceed|continue|weiter", re.I)      # the way to the last button: it does not use up one of his times


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_own.json")


def load(base) -> dict:
    out = {}
    for name, d in _store(base).load().items():
        if isinstance(d, dict):
            row = {k: d[k] for k, allowed in ANSWERS.items() if d.get(k) in allowed}
            row.update({k: str(d[k])[:n] for k, n in (("note", 4000), ("flow", 60), ("words", 300), ("until", 10)) if str(d.get(k) or "").strip()})
            row.update({k: d[k] for k in ("most", "left", "wait") if isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool) and d[k] >= 0})
            out[str(name)] = row
    return {k: v for k, v in out.items() if v}


def of(base, host: str) -> dict:
    """What counts for this page: what is set for the website, over it what is set for its part (search.example.com, example.com/search). His words for both are read; the limits for paying go together with the answer for paying."""
    rows, out = load(base), {}
    for name in site_rules.chain(rows, host):
        d = rows[name]
        if "pay" in d:
            out = {k: v for k, v in out.items() if k not in LIMITS}
        both = "\n".join(x for x in (out.get("note"), d.get("note")) if x)
        out = {**out, **{k: v for k, v in d.items() if k not in LIMITS or "pay" in d or "pay" not in out}, **({"note": both} if both else {})}
    return out


def name_of(base, host: str) -> str:
    """The place whose limits for paying count."""
    rows = load(base)
    fit = site_rules.chain(rows, host)
    return next((n for n in reversed(fit) if "pay" in rows[n]), fit[-1] if fit else "")


def opt(base, host: str, usual):
    """The settings as they are on this website: opt("browser.pay") and so on."""
    from . import site_groups
    over = getattr(usual, "over", None) or {}         # for this one step, because he asked for it himself (core/once.py)
    mine, kind = of(base, host), site_groups.opt(base, host, usual)      # first this website, then its kind, then all
    return lambda id_: over[id_] if id_ in over else mine[id_[8:]] if id_.startswith("browser.") and id_ not in options_fixed.FIXED and id_[8:] in mine and mine[id_[8:]] in ANSWERS.get(id_[8:], ()) else kind(id_)


def signs(access, host: str) -> bool:
    """May it sign in there without a question? His word about this website first, then what he allowed before, then the switch for all."""
    mine = of(access.base, host).get("login")
    return mine == "yes" if mine else site_rules.may_sign_in(access.base, access.chat_id, host) or opt(access.base, host, access.opt)("browser.login") == "yes"


def change(base, name: str, put: dict) -> None:
    """put: {kind: answer or "" (as for all websites), note, most, left, until, words}."""
    name = site_rules.place(name)
    now = dict(load(base).get(name) or {})
    for k, v in put.items():
        if k in ANSWERS:
            if v not in (*ANSWERS[k], "", None):
                raise ValueError("There is no such answer.")
        elif k in ("most", "left", "wait"):
            try:
                v = "" if str(v).strip() == "" else float(str(v).replace(",", "."))
            except ValueError:
                raise ValueError("Type a number.") from None
            if v != "" and not 0 <= v < 10_000_000:
                raise ValueError("Type a number from 0 up.")
            v = int(v) if k in ("left", "wait") and v != "" else v
        elif k == "until":
            if v and not re.fullmatch(r"\d{4}-\d\d-\d\d", str(v)):
                raise ValueError("Choose a day.")
        elif k not in ("note", "words", "flow"):
            raise ValueError("That can not be set for a website.")
        now.pop(k, None)
        if v not in ("", None):
            now[k] = v.strip() if isinstance(v, str) else v
    _store(base).change(lambda d: {name: now})


def drop(base, name: str) -> None:
    _store(base).change(lambda d: {name: {}})


# ---------- paying up to a limit ----------
def amount(text: str) -> float | None:
    """1,234.50 and 1.234,50 and 1 234 -> 1234.5"""
    t = re.sub(r"[ '\u00a0]", "", text)
    if m := re.fullmatch(r"(.*\d)[.,](\d{1,2})", t):
        t = re.sub(r"[.,]", "", m[1]) + "." + m[2]
    else:
        t = re.sub(r"[.,]", "", t)
    try:
        return float(t)
    except ValueError:
        return None


def prices(text: str) -> list[float]:
    return [a for m in PRICE.finditer(text) if (a := amount(m[1] or m[2])) is not None]


def cost(around: str, page: str = "") -> float | None:
    """What it will cost: the highest of the totals on the page, else the highest price beside the button. None = it can not be read."""
    totals = [p for m in TOTAL.finditer(f"{page}\n{around}") for p in prices(f"{page}\n{around}"[m.start():m.start() + 90])]
    return max(totals or prices(around), default=None)


def why_not(base, host: str, d: dict, page: str) -> str:
    """Why this payment is not inside his limits; "" = it is."""
    mine, around = of(base, host), f"{d.get('name') or ''}\n{d.get('around') or ''}\n" + "\n".join(f"{n}: {v}" for n, v in d.get("fields") or [])
    if not mine.get("most"):
        return "no amount is set for this website"
    if mine.get("until") and time.strftime("%Y-%m-%d") > mine["until"]:
        return f"your permission ended on {mine['until']}"
    if mine.get("left") == 0:
        return "your permission is used up"
    if (words := [w.strip() for w in str(mine.get("words") or "").split(",") if w.strip()]) and not any(w.lower() in f"{around}\n{page}".lower() for w in words):
        return f"none of your words ({', '.join(words)}) stands on the page"
    price = cost(around, page)
    if price is None:
        return "the app can not read what it costs"
    return "" if price <= mine["most"] else f"it costs {price:g}, your limit is {mine['most']:g}"


def used(base, host: str, button: str) -> None:
    """A payment inside the limit was pressed: one time less."""
    name, left = name_of(base, host), of(base, host).get("left")
    if name and left and not ON_THE_WAY.search(button):
        change(base, name, {"left": left - 1})
