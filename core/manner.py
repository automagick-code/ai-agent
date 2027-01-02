"""HOW IT USES MOUSE AND KEYBOARD, FOR EACH PLACE (his wish 12-27 23:46: a setting for each program, each web page or the whole browser).
The settings of the group input count everywhere. A program, his browser as a whole and a single website can each have their own; what is not set there follows the wider one: website, then the browser, then everywhere. config/manner.json: {"program notepad": {"way": "natural"}, "browser": {...}, "site example.com": {...}}.
Three ways (his word 01-01 20:52): any = Instant, hands = Mouse and keyboard, natural = Natural. Typing: quick = Instant, natural = Natural. The path, the pace and the spot follow from the way.
What he says in a chat ("in natural mode") counts before all of it. It is there for programs and pages that lose letters or wait for a real mouse, and because he likes to watch along; a check that asks whether a person sits there stays his (page.js, own.human)."""
from __future__ import annotations

import random
import re
from pathlib import Path

from . import his_browser, pointer, program_rules, site_rules, typist
from .store import JsonStore

CHOICES = {"way": ("any", "hands", "natural"), "type": ("quick", "natural"), "enter": ("enter", "shift", "space"),
           "put": ("letters", "paste"), "clip": ("on", "off")}               # put: how his dictated words get there (voice.put)
NUMBERS = {"speed": (1, 200)}
BEFORE = ("even", "range")                            # kinds of typing until 0.64: they are Natural now
USUAL = {"way": "hands", "path": "even", "pace": "quick", "spot": "middle", "type": "quick", "speed": 30, "enter": "shift"}      # without any settings (tests)
NATURAL = {"way": "natural", "path": "natural", "pace": "normal", "spot": "random", "type": "natural"}
OFFICE = {"winword", "excel", "powerpnt", "soffice", "wordpad"}      # there Shift+Enter is something else: a line inside the paragraph, or one cell up
LONGEST = 240                                         # seconds for one box of a website; a longer text goes faster


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "manner.json")


def _old(base) -> None:
    """The list "letter by letter" of before 0.29: each of its programs becomes one that types letter by letter."""
    file = Path(base) / "config" / "program_letters.json"
    if file.exists():
        names = program_rules.old_letters(base)
        _store(base).change(lambda now: {f"program {n}": {"type": "natural", **(now.get(f"program {n}") or {})} for n in names})
        file.unlink(missing_ok=True)


def load(base) -> dict:
    _old(base)
    out = {}
    for place, d in _store(base).load().items():
        if isinstance(d, dict) and (row := {k: v for k, v in _today(d).items() if _fits(k, v)}):
            out[str(place)] = row
    return out


def _today(d: dict) -> dict:
    return {**d, "type": "natural"} if d.get("type") in BEFORE else d


def _fits(k: str, v) -> bool:
    if k in CHOICES:
        return v in CHOICES[k]
    return k in NUMBERS and isinstance(v, (int, float)) and not isinstance(v, bool) and NUMBERS[k][0] <= v <= NUMBERS[k][1]


def place(kind: str, name: str = "") -> str:
    if kind == "browser":
        return "browser"
    if kind == "program":
        name = program_rules.name(name)
        if not re.fullmatch(r"[\w .+()\-]{1,60}", name):
            raise ValueError("Write the name of the program's file, such as notepad.")
        return f"program {name}"
    if kind == "kind":
        from . import site_groups
        if name not in site_groups.GROUPS:
            raise ValueError("There is no such kind of website.")
        return f"kind {name}"
    if kind == "site":
        return f"site {site_rules.place(name)}"
    raise ValueError("program, browser or site.")


def change(base, where: str, put: dict | None) -> None:
    """put: {name: value, "" = as everywhere}; None = all of it goes."""
    now = dict(load(base).get(where) or {})
    for k, v in (put or {}).items():
        if k not in CHOICES and k not in NUMBERS:
            raise ValueError("That can not be set for one place.")
        now.pop(k, None)
        if v in ("", None):
            continue
        if k in NUMBERS:
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                raise ValueError("Type a number.") from None
            v = int(v) if v == int(v) else v
        if not _fits(k, v):
            raise ValueError(f"Type a number from {NUMBERS[k][0]} to {NUMBERS[k][1]}." if k in NUMBERS else "There is no such answer.")
        now[k] = v
    _store(base).change(lambda d: {where: now if put is not None else {}})


def of(base, program: str = "", host: str = "", browser: bool = False) -> dict:
    """What is set apart for this place."""
    rows = load(base)
    if host or browser:
        from . import ladder, site_groups, ways
        group = rows.get(f"kind {site_groups.of(base, host)}", {}) if host and any(n.startswith("kind ") for n in rows) else {}
        learned = {"type": "natural"} if host and ways.letters_on(base, host) else {}      # it was found out that text only gets in there when it is typed
        learned |= {"way": "natural"} if host and ladder.way_of(base, host).get("way") == "natural" else {}      # it was found out that only this works there
        own: dict = {}
        for name in site_rules.chain([n[5:] for n in rows if n.startswith("site ")], host) if host else ():      # the website, then its part
            own |= rows[f"site {name}"]
        return {**rows.get("browser", {}), **group, **learned, **own}
    name = program_rules.name(program) if program else ""
    return {**({"enter": "enter"} if name in OFFICE else {}), **rows.get(f"program {name}", {})} if name else {}


def letters(base) -> list[str]:
    """Programs in which letters are typed one by one: his key can be kept to these."""
    return sorted(n[8:] for n, d in load(base).items() if n.startswith("program ") and d.get("type", "quick") != "quick")


def put_way(base, desk, opt) -> str:
    """letters or paste: how his dictated words get into the program in front."""
    try:
        program = str(desk.program(desk.active()) or "")
        web = his_browser.is_browser(program)
        apart = web and any("put" in d for n, d in load(base).items() if not n.startswith("program "))      # only then the browser is asked which website it is
        own = of(base, program, typist.front_site() if apart else "", web).get("put") or (of(base, program).get("put") if web else None)
    except (OSError, AttributeError, ValueError):
        own = None
    return str(own or opt("voice.put"))


def new_line(base, desk) -> str:
    """How a new line is made in the program in front: Shift+Enter, which sends nothing in a chat; in Word and Excel it is Enter."""
    try:
        return str(of(base, str(desk.program(desk.active()) or "")).get("enter") or "shift")
    except (OSError, AttributeError, ValueError):
        return "shift"


def clips(base) -> bool:
    """Is there a place of its own where Ctrl+V types?"""
    return any(d.get("clip") == "on" for d in load(base).values())


class Manner:
    """What counts now at one place. said: what he said in this chat ("" = nothing), usual: the settings (id -> value) or None."""

    def __init__(self, own: dict, usual=None, said: str = "", way: str = "", text: str = "") -> None:
        self.own, self.usual = {**own, **({"letters": {"type": "natural"}, "once": {"type": "quick"}}.get(text, {}))}, usual      # text: a line "Ways for typing: letters" in his message or job flow
        self.way = said or own.get("way") or way or self._usual("way")
        self.said = said

    def _usual(self, k: str):
        got = self.usual(f"input.{k}") if self.usual else None
        return USUAL[k] if got is None else got

    def __call__(self, k: str):
        if self.said == "natural" and k in NATURAL:
            return NATURAL[k]
        if k in ("path", "pace", "spot"):              # they follow the way: no settings of their own
            return NATURAL[k] if self.way == "natural" else USUAL[k]
        got = self.own.get(k)
        got = self._usual(k) if got is None else got
        return "natural" if k == "type" and got == "quick" and self.way == "natural" else got

    def typing(self, style: str = "", speed=None, enter: str = "", letters: bool = False) -> tuple | None:
        """(seconds for a letter, new line), None = at once. style: natural or instant. What the model was told to give comes first."""
        kind = {"instant": "quick", "": str(self("type")), **dict.fromkeys(BEFORE, "natural")}.get(style.lower().strip(), style.lower().strip())
        new, enter = enter, enter.lower() or str(self("enter"))
        if kind not in CHOICES["type"] or enter not in CHOICES["enter"]:
            raise ValueError("style is natural or instant; speed is in letters a second; new_line is enter, shift (Shift+Enter) or space.")
        if kind == "quick" and not (letters or speed or new):
            return None
        return 1 / max(.5, min(float(speed or self("speed")), 500)), enter

    # ---------- for the tool browser: the same, sent to the extension ----------
    def press(self, start: tuple, box: dict) -> dict:
        """How to go to a button of a page and press it. box: its middle, width and height in the page's points."""
        c = {"type": box.get("type") or "Button", "rect": [box["x"] - box["w"] / 2, box["y"] - box["h"] / 2, box["x"] + box["w"] / 2, box["y"] + box["h"] / 2]}
        x, y = pointer.spot(c, self("spot")) if box["w"] > 6 and box["h"] > 6 else (box["x"], box["y"])
        way = pointer.path((round(start[0]), round(start[1])), (round(x), round(y)), self("path"), self("pace"))
        return {"way": [[a, b, round(s * 1000)] for a, b, s in way], "dx": x - box["x"], "dy": y - box["y"], "hold": round(random.uniform(50, 130)) if self("path") == "natural" else 40}

    def rests(self, text: str) -> list[int]:
        """Milliseconds after each letter; [] = at once."""
        how = self.typing()
        if how is None:
            return []
        out = [typist.rest(c, how[0]) * 1000 for c in text]
        less = min(1.0, LONGEST * 1000 / max(1.0, sum(out)))
        return [round(x * less) for x in out]


def said_text(access) -> str:
    return ((getattr(access, "ways_said", None) or {}).get("text") or [""])[0]


def here(access, way: str = "", program: str = "", host: str = "", browser: bool = False) -> Manner:
    from . import hands
    return Manner(of(access.base, program, host, browser) if access else {}, access.opt if access else None, hands._way.get(getattr(access, "chat_id", ""), "") if access else "", way, said_text(access))
