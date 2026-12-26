"""FEWER STEPS (12-26): "run the tests", "check it", "a last look", "is Python there" are no steps of a new plan, they stand in DONE WHEN of the step they belong to. The worker had done them already when they opened (docs/3-STEPS.md, Work done ahead).
Plain code, no model is asked. What he asked for in his own words ("play one whole game yourself") stays a step he sees and carries his words. In doubt a step stays."""
from __future__ import annotations

import re

from . import own_words

FEWEST = 2                                            # a plan never gets shorter than this by it: with one step there would be no plan, and the check would be gone
CHECK = re.compile(r"^\W*(?:re-?run|(?:run|start|execute) (?:the |all |every |your |its )*(?:\w+ )?(?:tests?|test suite|suite|programs?|scripts?|game|app)\b|run it\b|verify|double-check|check|confirm|make sure|review|count|play\b|"
                   r"(?:test|try)(?: out)? (?!file)|(?:do )?(?:a |the |one )?(?:final|last)\b|open \S+ .{0,30}\b(?:check|test|confirm|verify)\b)", re.I)
WORK = re.compile(r"\b(?:cop(?:y|ies) (?!of\b)|back ?up|delete|remove|install|download|convert|render|rename|move|zip|write|create|save|update|build|implement|publish|send|draw|report to|tell (?:him|the user)|ask|produces?|generates?|find out|if (?:it|one|not|there|no|some))\b", re.I)
RUNS = re.compile(r"^\W*(?:run|start|execute) (?:the |its |your )?(?:\w+ )?(?:programs?|scripts?|game|app)\b|^\W*run it\b", re.I)      # running a program is the work itself, unless it is said to be a try
TRIAL = re.compile(r"\b(?:sample|small|example|test|whole game|to (?:see|check)|confirm|verify)\b", re.I)
ALL = re.compile(r"\b(?:each|every|all) (?:of the )?(?!tests?\b|expected\b)\S+", re.I)
PYTHON = re.compile(r"\bpython\b(?! -m).{0,60}\b(?:version|available|installed|already|is there|on (?:the|this) pc)\b|\b(?:version|available|installed)\b.{0,30}\bpython\b", re.I)      # the app brings a Python of its own
OTHERS = re.compile(r"\b(?:git|node|java|ffmpeg|pandoc|npm|dotnet|docker|librar(?:y|ies)|packages?|modules?|fonts?)\b", re.I)
HIS = re.compile(r"\b(?:play|try|verify|make sure|look whether|see (?:that|if|whether)|(?<!the )(?<!a )(?<!that )(?<!one )(?:test|check))\b(?! files?\b)", re.I)
FIRST = re.compile(r"^\W*(?:look|read|list|decide|find|figure out|investigate|open|learn|plan|determine|see)\b", re.I)
MAKES = re.compile(r"\b(?:write (?!down)|create|build|add|implement|apply)\b", re.I)
NUMBERS = re.compile(r"\b(steps?\s+)(\d+(?:(?:\s*,\s*|\s+and\s+|\s+to\s+|\s*-\s*)\d+)*)", re.I)


def words(card: dict) -> str:
    return str((card.get("blanks") or {}).get("what") or card["title"])


def stems(text: str) -> set[str]:
    return {w.rstrip("s")[:5] for w in own_words.words(text) if len(w) > 3 and w not in ("that", "this", "with", "then", "work", "works", "make", "sure", "test", "check", "yourself", "whether", "from")}


def his_tests(asked: str) -> list[str]:
    """The pieces of his message in which he wants something tried."""
    return [p for x in re.split(r"[.;!?\n]\s*|,\s+|:\s+|\band (?:then )?(?=test|try|play|check)", str(asked)) if HIS.search(p := x.strip()) and len(p) > 5]


def only_python(card: dict, asked: str) -> bool:
    text = words(card)
    return bool(PYTHON.search(text[:150])) and len(text) < 330 and not OTHERS.search(text) and not re.search(r"\b(?:write (?:the|a)|build the|module|draft|tests?|pytest)\b", text, re.I) and not re.search(r"\b(?:versions?|install\w*)\b", str(asked), re.I)


def only_checks(card: dict) -> bool:
    text = words(card)
    if card["card"] in ("research", "choose", "workflow", "use", "timer", "get_ready") or not CHECK.match(text) or WORK.search(re.sub(r"\([^)]*\)", "", text)):
        return False
    return not RUNS.match(text) or bool(TRIAL.search(text)) and not ALL.search(text)


def home(check: dict, before: list[dict]) -> dict | None:
    """The step it belongs to: the last one before it that makes something. Never an earlier one: it could speak of things that are not there yet."""
    makes = [c for c in before if (c["card"] in ("coding", "run", "other", "write") or c["card"] == "choose" and MAKES.search(words(c)) and c["blanks"].get("who") != "he") and (not FIRST.match(words(c)) or MAKES.search(words(c))) and not c.get("his")]
    return makes[-1] if makes else None


def join(card: dict, check: dict, more: str = "") -> None:
    more = more or check["done_when"].strip().rstrip(".")
    more = more if len(more) > 5 and more != "it is there and was looked at" else words(check)[:200].strip().rstrip(".")
    if more.lower() not in card["done_when"].lower():
        card["done_when"] = f"{card['done_when'].strip().rstrip('.')}; and {more[:300]}"


def fold(cards: list[dict], asked: str) -> list[dict]:
    """The cards of a new plan, without those that only check. The numbers they name in their words are mended."""
    mine, old = his_tests(asked), list(cards)
    for wish in mine:                                 # each of them gets one step: the one that has most of its words, else ("test it") the first that only tries
        fits = [(len(stems(wish) & stems(words(c))), -n, c) for n, c in enumerate(cards) if only_checks(c) and not only_python(c, asked) and not c.get("his") and (home(c, cards[:n]) or stems(wish) & stems(words(c)))]
        best = max(fits, key=lambda x: x[:2], default=None)
        if best and (best[0] or not stems(wish) or re.search(r"\b(?:test|try|check|play|verify) (?:it|them|this)\b", wish, re.I)):
            best[2]["his"] = wish
    out, gone = list(cards), {}
    for card in old:
        if len(out) <= FEWEST:
            break
        n = next(i for i, c in enumerate(out) if c is card)
        to, more = None, ""
        if only_python(card, asked):
            rest = [c for c in out[n + 1:] if not c.get("his")]
            to, more = next((c for c in rest if c["card"] == "coding"), None) or home(card, out[:n]) or (rest or [None])[0], "`python --version` prints a number"
        elif not card.get("his") and only_checks(card):
            to = home(card, out[:n])
        if to is not None:
            join(to, card, more)
            gone[id(card)] = to
            del out[n]
    if gone:
        place = {i: next(k for k, c in enumerate(out, 1) if c is gone.get(id(card), card)) for i, card in enumerate(old, 1)}
        new = lambda m: m[1] + re.sub(r"\d+", lambda d: str(place.get(int(d[0]), d[0])), m[2])      # noqa: E731
        for c in out:
            c.update(title=NUMBERS.sub(new, c["title"]), done_when=NUMBERS.sub(new, c["done_when"]), blanks={k: NUMBERS.sub(new, v) for k, v in c["blanks"].items()})
    return out
