"""Asks a program for its own help and reads it, by plain code. Only what is harmless: a program with a window is not asked (it would open), nor a script that does not look at its words (it would simply do its work)."""
from __future__ import annotations

import difflib
import re
import struct
from pathlib import Path

from . import desk_build as build, desk_sort as sort

SECONDS, KEEP = 15, 6000
SYSTEM = "You read the help of a program and say briefly what it is for. You only use what stands in the help. Answer in English."
SHAPE = {"type": "object", "required": ["about", "calls"], "properties": {"about": {"type": "string", "maxLength": 200}, "calls": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 160}}}}
_DASH = re.compile(r"(?<![\w\-./\\])--?[A-Za-z?][\w?]*(?:-\w+)*")
_SLASH = re.compile(r"(?<![\w:./\\<>])/[A-Za-z?][\w?]*(?![\w/\\])")
_ROW = re.compile(r"^[ \t]*\[?(?:--?|/)[A-Za-z?]", re.M)
_LISTENS = re.compile(r"%\*|\$@|\bshift\b|--help|/\?|\busage\b|argparse|sys\.exit\(\s*\w+\(\)", re.I)


# ---------- may it be asked? ----------
def stamp(place: Path) -> str:
    """Another file = another version. No program has to be started to see that."""
    try:
        s = place.stat()
        return f"{place}|{s.st_size}|{int(s.st_mtime)}"
    except OSError:
        return str(place)


def silent(place: Path, windows: bool) -> str:
    """Why this program is not asked, "" = it can be asked without anything happening."""
    try:
        with place.open("rb") as f:
            head = f.read(200_000)
    except OSError:
        return "the app can not see what kind of program it is"
    if place.suffix.lower() == ".ps1":
        return "a PowerShell script would do its work"
    if place.suffix.lower() in (".cmd", ".bat") or head[:2] == b"#!":
        return "" if _LISTENS.search(head.decode("utf-8", "replace")) else "it is a script that looks at no words, so it would simply do its work"
    if windows and head[:2] == b"MZ":
        try:
            at = struct.unpack_from("<I", head, 0x3C)[0]
            if head[at:at + 4] == b"PE\0\0" and struct.unpack_from("<H", head, at + 24 + 68)[0] == 2:
                return "it is a program with a window"
        except struct.error:
            return "the app can not see what kind of program it is"
    return ""


# ---------- asking ----------
def learn(desk, call, place: Path, built) -> dict | str:
    """What is known about the program now, or a text: why it was not allowed to be asked."""
    known = {"about": "", "usage": "", "calls": [], "flags": [], "help": "", "asked": "", "version": "", "where": str(place), "whole": False}
    why = silent(place, desk.windows)
    if why:
        return dict(known, silent=why)
    asked, best, heard = {"yes": False}, "", ""
    system = bool(re.search(r"[\\/]Windows[\\/]", str(place), re.I))
    for word in ("/?",) if system else ("--help", "/?", "-h") if desk.windows else ("--help", "-h"):
        text, more = _ask(desk, call, word, built, asked)
        if not more and text is None:
            return asked["no"]
        heard += f"{text or ''}\n"
        if reads(text) and len(text) > len(best):
            best, known["asked"] = text, word
        if best and len(flags(best)) > 1 or not more:
            break
    if not best and more and not system and re.search(rf"\b{re.escape(call.name)} help\b", heard, re.I):
        text, more = _ask(desk, call, "help", built, asked)       # only when it says so itself: for another program "help" is the name of a file
        if text and reads(text):
            best, known["asked"] = text, "help"
    if not best:
        return dict(known, silent="it says nothing about itself" if more else "it did not end when it was asked")
    known.update(about=about(best, call.name), usage=usage(best), calls=examples(best, call.name), flags=flags(best)[:400], help=best[:KEEP], version=version(best, call.name),
                 whole=len(flags(best)) <= 400 and "characters cut ...]" not in best)
    if not known["version"] and "--version" in known["flags"]:
        text, _more = _ask(desk, call, "--version", built, asked)
        known["version"] = version(text or "", call.name, True)
    if desk.ask and not (known["about"] and known["calls"]) and desk.left() > 30:
        by_model(desk, call.name, known, best)
    return known


def _ask(desk, call, word: str, built, asked: dict) -> tuple[str | None, bool]:
    """(what it said, go on asking). None = not allowed, the reason is in asked["no"]."""
    one = build.Built(build.line([call.word, word], desk.windows), built.cwd, [call.word, word])
    refused = desk.allowed(one, f"the app wants to ask {call.name} for its help first, to learn how it is called", asked)
    if refused:
        asked["no"] = " ".join(refused.removeprefix("NOT RUN:").split())[:200]
        return None, False
    ok, output = desk.quietly(one, SECONDS)
    if m := re.search(r"^It is program (\d+): use the program tool", output, re.M):      # it stays open: closed again, the app started it itself
        try:
            desk.execute("program", {"op": "stop", "number": int(m[1])})
        except Exception as exc:
            desk.log(f"DESK: {call.name} could not be closed again: {exc}")
        return "", False
    if output.startswith("Stopped after"):
        return "", False
    return sort.clean(output).replace("\0", "").strip(), True


# ---------- reading ----------
def reads(text: str | None) -> bool:
    """Is this a help text, not an error message?"""
    return bool(text) and len(text) > 40 and "Traceback (most recent call last)" not in text and (bool(re.search(r"^[ \t]*(?:\S+: )?usage\b", text, re.I | re.M)) or len(_ROW.findall(text)) > 1)


def flags(text: str) -> list[str]:
    text = re.sub(r"--\[(no-?)\]([\w-]+)", r"--\1\2 --\2", text)
    dash = [*_DASH.findall(text), *("-" + c for several in re.findall(r"\[-(\w{2,})\]", text) for c in several)]      # ssh [-46AaC]
    slash = _SLASH.findall(text) if len(re.findall(r"^\s*\[?/[A-Za-z?]", text, re.M)) > 1 or not dash else []
    return list(dict.fromkeys([*dash, *slash]))


def usage(text: str) -> str:
    m = re.search(r"^[ \t]*usage\b(?: is)?[ \t]*:?[ \t]*([^\n]*)\n?[ \t]*\n?([^\n]*)", text, re.I | re.M)
    return " ".join((m[1].strip() or m[2]).split())[:200] if m else ""


def about(text: str, name: str) -> str:
    """The first sentence in it that is no call, no switch, no version and no copyright. Its own words, so nothing is made up."""
    for row in text.split("\n")[:40]:
        row = " ".join(row.split())
        if re.match(r"(?:options|arguments|commands|flags)\b", row, re.I):
            break
        if len(re.findall(r"[^\W\d_]{2,}", row)) < 3 or re.match(rf"usage\b|[-/\[<$>]|(?:\S*[\\/])?{re.escape(name)}(?:\.exe)?\s+[-\[<]", row, re.I) or re.match(r"[\w ]+:|\d|(?:run|see|try|type|for)\b", row, re.I) or re.search(r"copyright|\busage\b|\S@\S|\(c\)|\berror\b|unrecognized|unknown|invalid|https?://|\bversion\b", row, re.I):
            continue
        return row[:200]
    return ""


def examples(text: str, name: str) -> list[str]:
    """Calls the help shows itself, below its word "example"."""
    m = re.search(r"^[ \t]*examples?\b[^\n]*\n(.*)", text, re.I | re.M | re.S)
    rows = re.findall(rf"^[ \t]*(?:[$>#][ \t]*)?((?:\S*[\\/])?{re.escape(name)}(?:\.exe)?[ \t]+\S[^\n]*)", m[1], re.I | re.M) if m else []
    return [" ".join(r.split())[:160] for r in rows[:3]]


def version(text: str, name: str, alone: bool = False) -> str:
    """alone: the text is the answer to --version."""
    head = "\n".join(text.split("\n")[:4])
    m = re.search(rf"(?:\bversion\b|\b{re.escape(name)}\b)[^\n\d]{{0,20}}(\d+\.\d+[\w.+-]*)", head, re.I) or alone and re.search(r"(?<![\w.])v?(\d+\.\d+[\w.+-]*)", head)
    return m[1].rstrip(".") if m else ""


# ---------- a model may fill what is missing ----------
def by_model(desk, name: str, known: dict, text: str) -> None:
    """One question. What does not stand in the help itself is dropped."""
    try:
        got = desk.ask(f"This is the help of the program {name}:\n{text[:3000]}\n\nabout: what is it for? Copy the words of the help that say it, \"\" when it does not say. "
                       f"calls: the at most three calls that are most likely needed, each beginning with {name}, only with switches and words of the help, with its own words for what has to be filled in.", SHAPE, SYSTEM)
        said, rows = " ".join(str(got.get("about") or "").split())[:200], [" ".join(str(c).split()) for c in got.get("calls") or [] if isinstance(c, str)]
    except Exception as exc:                          # the card is good without it
        desk.log(f"DESK: no answer about {name}: {type(exc).__name__}")
        return
    flat = " ".join(text.split()).lower()
    if not known["about"] and len(said) > 10 and said.rstrip(".").lower() in flat:
        known["about"] = said
    have = set(re.findall(r"\w+", flat))
    good = [c for c in rows if re.match(rf"{re.escape(name)}\s+\S", c, re.I) and len(c) <= 160 and not missing(known["flags"], c.split()[1:]) and set(re.findall(r"\w+", c.lower())) <= have | {name}]
    known["calls"] = known["calls"] or good[:3]


# ---------- switches ----------
def missing(have: list[str], args: list[str]) -> list[str]:
    """The switches in args that the help does not name. Every way in which it may still be right counts as named."""
    out, slashes, short = [], any(f.startswith("/") for f in have), {f[1] for f in have if re.fullmatch(r"-\w", f)}
    low = {f.lower() for f in have}
    for word in args:
        if word == "--":
            break
        flag = re.split(r"[=:]", word)[0]
        if not re.fullmatch(r"--?[A-Za-z][\w-]*" + (r"|/[A-Za-z]\w*" if slashes else ""), flag) or flag.lower() in low:
            continue
        if any(f.startswith(flag.lower()) for f in low) or flag.startswith("--no-") and "--" + flag[5:].lower() in low:
            continue                                  # --verb for --verbose
        if re.match(r"-\w", flag) and flag[1] in short:
            continue                                  # -xvf, -j8, -Ifolder
        out.append(flag)
    return out


def strange(name: str, known: dict, args: list[str]) -> str:
    """For a command that did not work. Says only what is so: what the help names. With few switches, or with a sub-command that has a help of its own, nothing is said."""
    if not known.get("whole") or len(known["flags"]) < 3 or args and re.search(rf"^[ \t]+{re.escape(args[0])}\b[ \t]*(?:[ \t]{{2}}|:|$)", known["help"], re.M) and not args[0].startswith(("-", "/")):
        return ""
    out = []
    for flag in missing(known["flags"], args)[:3]:
        near = difflib.get_close_matches(flag, known["flags"], 3, 0.6)
        out.append(f"{flag}" + (f" (it has: {', '.join(near)})" if near else ""))
    return f"[The help of {name} ({known['asked']}) does not name {'; '.join(out)}.]" if out else ""


def short(name: str, known: dict, fixes: list[dict] = ()) -> str:
    """The card in a few lines, for the worker."""
    where = f"{name}{' ' + known['version'] if known['version'] else ''}, {known['where']}"
    if not known["help"]:
        rows = [f"Its help could not be read: {known.get('silent') or 'no answer'}. So the app knows nothing about its switches."]
    else:
        some = known["flags"][:16]
        rows = [f"For: {known['about']}" if known["about"] else "", f"Called: {known['usage']}" if known["usage"] else "", f"Likely calls: {' | '.join(known['calls'])}" if known["calls"] else "",
                f"Switches: {' '.join(some)}{f' and {len(known_more)} more' if (known_more := known['flags'][16:]) else ''}. All of it: {name} {known['asked']}" if some else ""]
    rows += [f"Slow: it took {known['slow']} seconds here before; say seconds, or let it run in the background." if known.get("slow") else "",
             "Wrong before, and right: " + "; ".join(f"{f['find']} -> {f['put']}" for f in fixes[-3:]) if fixes else ""]
    return "\n".join([f"[Tool card, shown once: {where}", *(r for r in rows if r)]) + "]"
