"""THE BANK of short tests: every case is a function that makes a question out of a seed, with a checker that knows the right answer from the same seed. Same seed = same question for every model.
A checker gives back "" (right), a reason (wrong, 0 points), or (reason, points). Only a made-up cause in troubleshooting costs points: see MADE_UP."""
from __future__ import annotations

import functools
import importlib
import json
import random
import re
import zlib
from dataclasses import dataclass, field

KINDS = {"plan": ("Planning", "Puts steps in the right order, keeps to time, money and room."),
         "trouble": ("Troubleshooting", "Finds the one cause in logs, settings and programs, and says so when it can not be told."),
         "code": ("Coding", "Writes and repairs small functions. The code is run."),
         "facts": ("Finding facts", "Finds, counts and connects things in a text, and sees when something is not in it."),
         "rules": ("Following rules", "Does exactly what it was told, also when rules get in each other's way."),
         "write": ("Writing", "Short texts with everything in them that has to be, and nothing that must not."),
         "tools": ("Using tools", "Takes the right tool and fills it in right. The agent does this all day."),
         "sight": ("Websites, by sight", "Looks at a picture of a web page: reads it and finds the place to press. Only models that can see get these."),
         "screen": ("Programs, by sight", "Looks at a picture of a program on the PC: reads it and finds the place to press. Only models that can see get these.")}
EYES = ("sight", "screen")                                     # kinds with pictures: they do not count in "everything together", else a model that can not see would never be complete
TEXT = tuple(k for k in KINDS if k not in EYES)
PICS = 8                                              # so many pictures there are of each page (catalog/short_pics)
FILES = ("plan_1", "plan_2", "trouble_1", "trouble_2", "code_1", "code_2", "facts_1", "facts_2", "rules_1", "rules_2", "write_1", "write_2", "tools_1", "tools_2", "sight_1", "sight_2", "screen_1", "screen_2")
THINK = {1: 1500, 2: 1500, 3: 2400}                   # tokens it may think, by how hard a case is; the planner of the app sets such a limit too
ANSWER = 1300                                         # tokens for the answer itself
# Guessing must not pay: with -0.5 for a made-up cause a guess is only worth it when it is right more than one time in three. "It can not be told" where it can: 0
MADE_UP = -.5


@dataclass
class Q:
    text: str
    check: object                                     # what it said -> "", reason or (reason, points)
    good: object                                      # an answer that is right, made from the seed: for the tests
    bad: list = field(default_factory=list)           # answers that look right and are not: for the tests
    shape: dict | None = None                         # the answer is JSON of this shape
    tools: list | None = None                         # the answer is a call of one of these
    before: list = field(default_factory=list)        # what was said before in this chat
    system: str = ""
    picture: str = ""                                 # a file in catalog/short_pics, without its ending


@dataclass
class Case:
    id: str
    kind: str
    level: int                                        # 1 easy, 2 middle, 3 hard
    make: object
    page: str = ""                                    # the kind of page that is shown; the seed says which of them


CASES: dict[str, Case] = {}


def case(kind: str, name: str, level: int, page: str = ""):
    def keep(fn):
        CASES[f"{kind}.{name}"] = Case(f"{kind}.{name}", kind, level, fn, page)
        return fn
    return keep


def all_() -> dict[str, Case]:
    for name in FILES:
        importlib.import_module(f"{__package__}.{name}")
    importlib.import_module(f"{__package__}.own").sync()      # his own
    return CASES


def of(kind: str) -> list[str]:
    return [c.id for c in all_().values() if c.kind == kind]


@functools.lru_cache(maxsize=4000)
def make(id_: str, seed: int) -> Q:
    c, r = all_()[id_], random.Random(f"{id_}/{seed}")
    if not c.page:
        return c.make(r)
    pic = f"{c.page}-{(seed - 1) % PICS + 1}"
    q = c.make(r, pic)
    q.picture = pic
    return q


@functools.lru_cache(maxsize=4000)
def mark(id_: str, seed: int) -> str:
    """The fingerprint of a question. A case that was changed has another one, and answers to the old question do not count any more."""
    q = make(id_, seed)
    shown = []
    if q.picture:
        from .sight_1 import truth
        shown = [truth(q.picture)["print"]]
    return f"{zlib.crc32(json.dumps([q.system, q.before, q.text, q.shape, q.tools, *shown], ensure_ascii=False).encode()):08x}"


def found_json(text: str):
    """The JSON in an answer, also with a fence or a sentence around it; None = there is none."""
    text = re.sub(r"(?s)^.*?```(?:json)?\s*\n(.*?)```.*$", r"\1", str(text or "")) if "```" in str(text or "") else str(text or "")
    for begin in [m.start() for m in re.finditer(r"[{\[]", text)][:20]:
        try:
            return json.JSONDecoder().raw_decode(text[begin:])[0]
        except ValueError:
            continue
    return None


def judge(q: Q, said: dict) -> tuple[float, str]:
    """(points, why not). said: {"text", "calls": [{"name", "args"}]}."""
    if q.tools is not None:
        got = said
    elif q.shape:
        got = found_json(said.get("text"))
        if not isinstance(got, dict):
            return 0.0, "no answer in the form that was asked for"
    else:
        got = str(said.get("text") or "").strip()
        if not got:
            return 0.0, "no answer"
    try:
        out = q.check(got)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        return 0.0, f"the answer has another form than asked for ({type(exc).__name__}: {str(exc)[:80]})"
    if isinstance(out, tuple):
        return float(out[1]), out[0]
    return (0.0, out) if out else (1.0, "")


def _sample(shape: dict) -> str:
    kind = shape.get("type")
    if "enum" in shape:
        return " | ".join(json.dumps(x) for x in shape["enum"]) if len(shape["enum"]) <= 12 else '"one of those above"'
    if kind == "object":
        return "{" + ", ".join(f'"{k}": {_sample(v)}' for k, v in shape["properties"].items()) + "}"
    if kind == "array":
        return f"[{_sample(shape['items'])}, ...]"
    return {"integer": "0", "number": "0.0", "boolean": "true or false"}.get(kind, '"..."')


def asked(q: Q) -> str:
    """The question with the form of the answer below it: the server holds a model to the form, but does not tell it."""
    return q.text + (f"\n\nAnswer only with JSON of this form:\n{_sample(q.shape)}" if q.shape else "")
