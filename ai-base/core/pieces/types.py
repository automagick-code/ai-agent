"""What one piece can hand to the next. A small, fixed list: a piece needs some of these and gives one."""
from __future__ import annotations

TYPES = {
    "text": "words (an answer, an explanation, an instruction)",
    "places": "places in files: file, line, what is there",
    "facts": "facts, each with the web page or file it comes from",
    "choice": "one option picked, with the reason",
    "file": "one file, by its path",
    "folder": "a folder, by its path",
    "changed": "files that were changed",
    "output": "what a program or tool printed",
    "table": "figures computed from a data file",
    "passed": "a check that passed",
    "reply": "the user's own answer",
    "list": "several things, one per line (to do something for each)",
}
# what may stand in for what: anything can be read as text; a program's printout or a table is a source of facts
FITS = {"facts": ("output", "table", "places"), "file": ("changed",), "output": ("table",)}


def fits(gives: str, needs: str) -> int:
    """0 = does not fit, 2 = the same thing, 1 = can be used as it."""
    if gives == needs:
        return 2
    return 1 if (needs == "text" and gives != "passed") or gives in FITS.get(needs, ()) else 0


def joins(giver: dict, spec: dict) -> int:
    """fits() for a piece's output and a slot, with the kind of file too: a picture does not go where a recording is needed.
    "ext" on a card's output ("out_ext") or a slot: [".mp3", ".wav"]; not said = any."""
    level = fits(giver.get("out", ""), spec.get("type", ""))
    has, wants = {e.lower() for e in giver.get("out_ext") or []}, {e.lower() for e in spec.get("ext") or []}
    return 0 if level and has and wants and not has & wants else level
