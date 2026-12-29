"""DOES THE MODEL'S SUMMARY SAY MORE THAN THE DIARY? Checked in code, no model is asked: each website, file, name, number and amount in it has to stand in the app's own lines, words like "bought" or "sent" only when the app says so too, and nothing that counts may be missing or turned round.
It is strict on purpose: a good summary may be thrown away, for the app's lines stand there anyway. What it can not see: a true word in a wrong place (the number of one website given to another)."""
from __future__ import annotations

import re

UNITS = r"seconds?|minutes?|hours?|pages?|websites?|sites?|commands?|steps?"
WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())} | {"twice": 2, "thrice": 3, "dozen": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "thousand": 1000}
# what the app can not know from a pressed button, or has to say itself first
CLAIMS = ("bought|purchased|paid|ordered|booked|subscribed|donated", "sent|emailed|mailed|posted|submitted|published|shared|replied|commented|uploaded|messaged", "deleted|removed|erased|wiped", "installed|uninstalled", "downloaded",
          "signed in|logged in|signed up|registered|created an account|made an account|logged into|signed into", "success|successful|successfully|succeeded|completed|confirmed|verified")
FAMOUS = set("amazon ebay google youtube facebook walmart paypal reddit twitter microsoft apple steam netflix gmail outlook wikipedia instagram tiktok linkedin github yahoo bing costco etsy discord telegram whatsapp".split())
START = set("""a about across after afterwards all also altogether an and another around as at back before besides both but by command commands done during each earlier eventually file files finally first for from further here in inside it its job last later looking meanwhile most next
no not nothing of on once one only opened opening other out over overall part press pressed pressing read reading searched searching second session several some starting steps still that the their then there these they third this those three throughout time to together total tried two
under until up using visited visiting was went were what when where which while with within you your agent helper assistant model website websites page pages made changed deleted looked used ran i he she we pm am""".split())
NOT = re.compile(r"\b(?:not|never|no|none|nothing|neither|nor|without|failed|cannot|refused|denied|blocked)\b|n['\u2019]t\b", re.I)
# a "not" is only believed where the app has one: (in its lines, in the sentence of the model)
NAY = (("not allowed", r"allow|refus|denied|block"), ("failed", r"command"), ("could not be read", r"page|read"), ("did not work", r"work|fail"), ("not its own", r"\bown\b"), ("not be put back", r"back"), ("without your browser", r"browser"), ("not in your browser", r"browser"), ("without a name", r"name"), ("you were not asked", r"ask"))
TRIED = re.compile(r"\b(?:tried|tries|try|attempt\w*|fail\w*)\b", re.I)
_QUOTED = re.compile(r"[\"\u201c\u201d]([^\"\u201c\u201d]{1,300})[\"\u201c\u201d]")


def _flat(text: str) -> str:
    return " ".join(re.sub(r"\b([ap])\.m\.", r"\1m", str(text), flags=re.I).replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"').split())


def _numbers(text: str) -> tuple[set, set, set]:
    """(all numbers, amounts of money and percent, numbers with their unit)."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower())
    text = re.sub(r"\b(" + "|".join(WORDS) + r")\b", lambda m: str(WORDS[m[0]]) if m[0] != "one" or re.match(rf"\s+(?:\w+\s+)?(?:{UNITS}|failed)\b", text[m.end():]) else m[0], text)
    number = lambda t: f"{float(t):g}" if len(t) < 15 else t
    every = {number(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}
    money = {number(a or b) for a, b in re.findall(r"[$\u20ac\u00a3]\s?(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s?(?:dollars?|euros?|usd|eur|pounds?|bucks|percent|%|\$|\u20ac)", text)}
    units = {(number(n), re.sub(r"^web|s$", "", u)) for n, u in re.findall(rf"(\d+)\s+({UNITS})\b", text)}
    return every, money, units


def keys(piece: dict, name: str = "") -> list[str]:
    """What has to be in the summary, so that this counts as said: the names in quotes, or the files."""
    return [k.lower() for k in piece.get("names") or _QUOTED.findall(piece["t"]) or [piece["t"]]] + ([name.split(".")[0].lower()] if "." in name else [])


def _bits(s: dict) -> list[tuple[str, dict]]:
    return [(p["name"] if p["kind"] == "site" else "", b) for p in s["parts"] for b in p["bits"]]


def wrong(text: str, s: dict, diary: str) -> str:
    """Why this summary is not shown, "" = nothing against it. diary: the app's lines for this session, as the model got them."""
    text, diary = _flat(text), _flat(diary)
    low, own = text.lower(), _QUOTED.sub(" ", " ".join(f"{p['name']} {b['t']}" for p in s["parts"] for b in p["bits"])).lower()      # the app's own words, without what stands on buttons
    all_ = diary.lower()
    tokens = set(re.findall(r"[^\W_]+", all_))
    if len(text) > 1500:
        return "it is too long."
    for q in _QUOTED.findall(text):
        if q.strip(" .,;:!?").lower() not in all_:
            return f"it has \"{q[:80]}\", which is not in the log."
    for name in re.findall(r"[\w~$%-]+(?:[./\\:]+[\w~$%-]+)+", low):
        if re.search(r"[^\W\d]", name) and not re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-]|\.\w)", all_):
            return f"it names {name[:80]}, which is not in the log."
    mine, theirs = _numbers(diary), _numbers(text)
    for kind, a, b in zip(("the number", "the amount", ""), theirs, mine):
        if extra := sorted(map(str, a - b)) if kind else sorted(f"{n} {u}{'s' if n != '1' else ''}" for n, u in a - b):
            return f"it has {kind} {extra[0]}".replace("  ", " ") + ", which is not in the log."
    for m in re.finditer(r"(?<![\w'/\\.-])[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)*", text):
        run = [w.lower().removesuffix("'s") for w in m[0].split()]
        if not m.start() or text[:m.start()].rstrip()[-1:] in ".!?:\"":
            run = run[1:] if run[0] in START else run
        parts = [x for w in run for x in re.findall(r"[^\W_]+", w)]
        if parts and "".join(parts) not in tokens and not all(p in tokens or p in START for p in parts):
            return f"it names {m[0][:80]}, which is not in the log."
    if other := next((w for w in re.findall(r"[^\W_]+", low) if w in FAMOUS and w not in tokens), ""):
        return f"it names {other}, which is not in the log."
    for group in CLAIMS:
        if (hit := re.search(rf"\b(?:{group})\b", _QUOTED.sub(" ", low))) and not re.search(rf"\b(?:{group})\b", own):
            return f"it says \"{hit[0]}\", and the app did not see that."
    return _turned(text, s, own)


def _turned(text: str, s: dict, own: str) -> str:
    """What was done must not be said as not done, nor the other way round."""
    bits = _bits(s)
    fell = lambda b: "did not work" in b["t"] or "could not" in b["t"]
    good = {k for _n, b in bits if not fell(b) for k in keys(b)}
    for line in re.split(r"(?<=[.!?])\s+(?=[A-Z\"])|;\s+", text):
        low, no = line.lower(), NOT.search(_QUOTED.sub(" ", line))
        if no and not any(a in own and re.search(b, low) for a, b in NAY) and not any(fell(b) and any(k in low for k in keys(b)) for _n, b in bits):
            return "it says that something was not done, and the log only knows what was done."
        for _name, b in bits:
            said = [k for k in keys(b) if k in low]
            if said and b["red"] and no and not fell(b) and not NOT.search(_QUOTED.sub(" ", b["t"])):
                return f"it turns this round: {b['t'][:120]}."
            if fell(b) and any(k not in good for k in said) and not no and not TRIED.search(low):
                return f"it says as done what did not work: {b['t'][:120]}."
    return ""


def missing(text: str, s: dict) -> list[str]:
    """What counts and is not in the summary: the app puts it behind it, in its own words."""
    low = _flat(text).lower()
    return [f"{p['name']}: {b['t']}" for p in s["parts"] for b in p["bits"] if b["red"] and not all(k in low for k in keys(b, p["name"] if p["kind"] == "site" else ""))]


__all__ = ["keys", "missing", "wrong"]
