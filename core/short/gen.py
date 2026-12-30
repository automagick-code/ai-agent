"""Words and small helpers the short tests are made from. Names and things say nothing by themselves: what counts always stands in the question."""
from __future__ import annotations

import re

NAMES = ("Alma Berik Cleo Dario Edda Falk Greta Hanno Ilse Jarek Kira Leif Mona Nils Olga Pavel Quinn Runa Sven Tilda Udo Vera Wim Yara Zeno Bruno Carla Dunja Emil Fenna Gustav Hedda Ivo Jule Knut Lotte Marek Nadja Otto Petra").split()
LAST = "Adler Brandt Corvin Dahl Ekholm Fuchs Garner Holt Iversen Jansen Keller Lindt Moreau Novak Osborn Pohl Quist Renner Sauer Tamm Ulrich Vogt Weber Zoller".split()
TOWNS = "Arlow Benfield Corsten Dunmore Eastby Farnley Gilden Harrowby Ivelton Kestwick Lowmere Marsden Norwell Oakham Pendry Ravensby Selwick Thornby Upwell Westrow".split()
THINGS = "lamp chair kettle mirror blanket clock basket ladder pillow vase radio scale bucket hammer curtain frame broom candle tray stool".split()
FOODS = "apples pears plums carrots onions beans lentils rice oats walnuts raisins honey butter cheese eggs flour".split()
FILES = "orders stock people prices letters photos songs maps notes bills trips plans tests drafts reports labels".split()
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTHS = "January February March April May June July August September October November December".split()
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def form(**props) -> dict:
    """A JSON shape. A value: a type as text, a list (one of these), or a finished shape."""
    made = {k: {"type": v} if isinstance(v, str) else {"type": "string", "enum": list(v)} if isinstance(v, (list, tuple)) else v for k, v in props.items()}
    return {"type": "object", "additionalProperties": False, "required": list(made), "properties": made}


def many(of) -> dict:
    return {"type": "array", "items": {"type": of} if isinstance(of, str) else {"type": "string", "enum": list(of)} if isinstance(of, (list, tuple)) else of}


def lines(rows) -> str:
    return "\n".join(rows)


def clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minutes(text) -> int:
    """"9:05", "09:05", "9:05 am", "2 pm" -> minutes since midnight; ValueError when it is no time."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?(?::00)?\s*(am|pm|h|o'clock)?\.?\s*", str(text).lower())
    if not m or not m[2] and not m[3]:
        raise ValueError(f"no time: {text!r}")
    hour = int(m[1]) % 12 + 12 * (m[3] == "pm") if m[3] in ("am", "pm") else int(m[1])
    return hour * 60 + int(m[2] or 0)


def number(text) -> float:
    """"1,250.50", "$12", 12.0, "12 pieces" -> 1250.5, 12, 12, 12; ValueError when there is none or more than one."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    got = re.findall(r"-?\d+(?:,\d{3})*(?:\.\d+)?", str(text))
    if len(got) != 1:
        raise ValueError(f"not one number: {text!r}")
    return float(got[0].replace(",", ""))


def low(text) -> str:
    """For comparing names and short answers: small letters, single blanks, no sign at the end or around it."""
    return " ".join(str(text).lower().split()).strip(" .,;:!\"'`*")


def words(text: str) -> list[str]:
    """As a person counts them: "well-known" and "3:30" and "don't" are one."""
    return re.findall(r"[^\W_]+(?:[-'’.,:/@][^\W_]+)*", text)


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])[\"')]*\s+", text.strip()) if words(s)]


def has(text: str, word: str) -> bool:
    """The word stands in it as a word of its own, large or small letters."""
    return bool(re.search(rf"(?<![\w]){re.escape(word)}(?![\w])", text, re.I))


def same_list(got, want) -> bool:
    return [low(x) for x in got] == [low(x) for x in want]


def same_set(got, want) -> bool:
    return len(got) == len(want) and sorted(low(x) for x in got) == sorted(low(x) for x in want)


def n_(count: int, thing: str) -> str:
    return f"{count} {thing}{'' if count == 1 else 's'}"


def and_(rows) -> str:
    rows = list(rows)
    return rows[0] if len(rows) == 1 else ", ".join(rows[:-1]) + " and " + rows[-1]
