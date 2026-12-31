"""THE WORDS OF THE DIARY: what the steps on one website, in one program, with files and with commands come to, as short pieces of a sentence. From the rows of the log only, no model.
A piece: {t: the words, red: it counts, ids: the steps behind it}. Like things are joined ("opened 5 pages"). What counts (paying, sending, deleting, an account, files outside) is always a piece of its own, with what the app knows and no more: it saw a button pressed, not that something was bought."""
from __future__ import annotations

import re

from .activity_rules import HARD, LOOK, SAY
from .did import PLAIN

RED = HARD | {"site_deed", "made_out", "change_out", "change_important", "setting", "stop"}
QUIET = {"program", "program_first", "site", "site_first", "refused", "site_deed", "password"}      # said in another way, or no news
FILES = {"gone_other", "gone_important", "lost", "change_out", "change_system", "change_important", "change_project", "made_out"}
LOOKED = {"read_file", "list_folder", "search_files", "find_files", "code", "query_database"}
TOOLS = {"note": "its notes", "lesson": "its lessons", "roadmap": "the roadmap", "undo": "undo", "program": "the list of background programs", "read_clipboard": "the clipboard", "copy_to_clipboard": "the clipboard", "video": "the video tool", "sandbox": "the sandbox", "timer": "timed jobs", "setting": "the settings", "tool": "its own tools"}
DEED = {"run_command": "a command", "write_file": "write", "edit_file": "change", "delete": "delete", "browser": "in your browser", "computer": "mouse and keyboard", "web_fetch": "read a page", "phone": "write to you"}      # what was not allowed
TRIED = (("opened ", "open "), ("pressed ", "press "), ("wrote into ", "write into "), ("searched for ", "search for "), ("went back", "go back"), ("read ", "read "), ("looked at ", "look at "), ("filled in ", "fill in "), ("clicked ", "click "), ("typed ", "type "), ("made ", "make "))
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def leaf(path: str) -> str:
    return re.split(r"[\\/]", str(path).rstrip("\\/"))[-1]


def folder(path: str) -> str:
    return str(path)[:-len(leaf(path)) - 1] or str(path)[:1]


def times(n: int) -> str:
    return "" if n < 2 else " twice" if n == 2 else f" {n} times"


def few(names: list[str], most: int = 4) -> str:
    """a, b, c and 5 more."""
    names = list(dict.fromkeys(names))
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def piece(t: str, rows: list, red_: bool = False, names: list | None = None) -> dict:
    return {"t": t, "red": red_ or any(r["level"] == LOOK for r in rows), "ids": [r["id"] for r in rows], **({"names": names} if names else {})}


def bad(r: dict) -> bool:
    """It did not come to it: an error, or held back. A command that only found nothing did run."""
    return not r["ok"] or bool(r["said"]) and r["tool"] != "run_command"


def counts(r: dict) -> bool:
    """r["why"] is what is left after his own rules ("This is fine")."""
    return any(w["code"] in RED and not w.get("off") for w in r["why"])


def red(r: dict) -> bool:
    return r["level"] == LOOK or counts(r)


def plain(r: dict) -> str:
    """The sentence of the step; lines from before 12-28 are "op \u00b7 what"."""
    text = " ".join(str(r["what"]).split())
    op, _, rest = text.partition(" \u00b7 ")
    if op == "open":
        return f"opened {rest.split('://', 1)[-1].split('?')[0]}"
    return PLAIN.get(op) or (f"{ {'click': 'pressed', 'fill': 'wrote into'}[op]} number {rest}" if op in ("click", "fill") else text)


def tried(text: str) -> str:
    if text.startswith("tried "):
        return f"{text}, which did not work"
    return next((f"tried to {b}{text[len(a):]}" for a, b in TRIED if text.startswith(a)), f"tried: {text}") + ", which did not work"


def yes(r: dict) -> str:
    return {"you": ", with your yes", "guard": ", the security bot allowed it"}.get(r["allowed"], "")


def _joined(rows: list[tuple[str, dict]]) -> list[dict]:
    """The same words again are one piece with how often."""
    out: dict[tuple, list] = {}
    for text, r in rows:
        out.setdefault((text, red(r)), []).append(r)
    return [piece(t + times(len(rs)), rs, is_red) for (t, is_red), rs in out.items()]


def place(rows: list[dict]) -> list[dict]:
    """What was done on one website or in one program."""
    kinds: dict[str, list] = {}
    apart, failed = [], []
    for r in rows:
        text, codes = plain(r), {c["code"]: c for c in r["codes"]}
        if bad(r):
            text = tried(text)
        elif r["tool"] == "computer" and r["subject"]:
            text = re.sub(r" in \"[^\"]*\"$", "", text)      # the window: the program stands before it
        led = f"it led to {r['led']}" if r.get("led") else ""
        if "site_deed" in codes:
            apart.append((f"{text} (counts as: {codes['site_deed'].get('of') or 'something that counts'}{yes(r)}{led and '; ' + led})", r))
        elif "password" in codes or counts(r) or r.get("led"):
            apart.append((text + yes(r) * ("password" in codes) + (f" ({led})" if led else ""), r))
        elif bad(r) or text.startswith("tried "):
            failed.append((text if bad(r) else f"{text}, which did not work", r))
        else:
            kind = next((k for k in ("opened ", "searched for ", "pressed ", "wrote into ", "clicked ", "typed ", "went back", "read ", "looked at ") if text.startswith(k)), text)
            kinds.setdefault({"read ": "seen", "looked at ": "seen"}.get(kind, kind), []).append((text.removeprefix(kind) if kind.endswith(" ") else text, r))
    out = []
    for kind, found in kinds.items():
        rs, n = [r for _t, r in found], len(found)
        if kind == "opened ":
            out.append(piece(f"opened {n} page{'s' if n > 1 else ''}", rs))
        elif kind == "seen":
            out.append(piece("read or looked at the page" + times(n), rs))
        elif kind in ("went back",):
            out.append(piece("went back" + times(n), rs))
        elif kind.endswith(" "):
            count: dict[str, int] = {}
            for t, _r in found:
                count[t] = count.get(t, 0) + 1
            out.append(piece(kind + few([t + times(c) for t, c in count.items()]), rs))
        else:
            out.append(piece(kind + times(n), rs))
    return [*out, *_joined(apart)]                    # what did not work stands in a part of its own (failed)


def failed(rows: list[dict]) -> list[dict]:
    """What it tried and what did not come to it, each with where and why (his word 12-29 00:18). What counts, such as paying, is said where it happened."""
    out = []
    for r in rows:
        if not bad(r) or r["tool"] not in ("browser", "computer", "web_fetch", "web_search") or any(c["code"] in ("site_deed", "password") for c in r["codes"]) or counts(r):
            continue
        text = tried(plain(r)) if r["tool"] in ("browser", "computer") else f"tried to read a page of {where(r['what'])}, which did not work" if r["tool"] == "web_fetch" else "tried to search the web, which did not work"
        at = r.get("site") if r["tool"] == "browser" else ""
        out.append((f"{at + ': ' if at else ''}{text}{': ' + r['not'] if r.get('not') else ''}", r))
    return _joined(out)


def net(rows: list[dict]) -> list[dict]:
    """The internet without his browser."""
    out, asked = [], [r for r in rows if r["tool"] == "web_search"]
    read = [r for r in rows if r["tool"] == "web_fetch"]
    if asked:
        out.append(piece("searched for " + few([f"\"{' '.join(r['what'].split())[:80]}\"" for r in asked]), asked))
    if good := [r for r in read if not bad(r)]:
        out.append(piece(f"read {len(good)} page{'s' if len(good) > 1 else ''} ({few([where(r['what']) for r in good], 6)})", good))
    return out


def where(url: str) -> str:
    return re.split(r"[/?#]", str(url).split("://", 1)[-1])[0].removeprefix("www.")[:80]


def commands(rows: list[dict]) -> str:
    n, wrong = len(rows), sum(bad(r) for r in rows)
    return f"{n}" + (f", {NUMBERS[wrong] if wrong < len(NUMBERS) else wrong} failed" if wrong else "")


def others(rows: list[dict]) -> list[dict]:
    """What counts and is no file and no website: a command that sends something, a setting changed, a message. In its own words."""
    out = []
    for r in rows:
        codes = [c["code"] for c in r["codes"] if c["code"] not in QUIET | FILES]
        what = " ".join(r["what"].split())[:160]
        if r["tool"] == "phone":
            out.append((f"wrote to you outside the app: {what}" + (" (did not work)" if bad(r) else ""), r))
        elif codes:
            words = " and ".join(SAY[c][0].lower() + SAY[c][1:] for c in dict.fromkeys(codes))
            out.append((f"{words}{' (did not work)' if bad(r) else ''}: {what}{yes(r) if r['allowed'] == 'you' else ''}", r))
    return _joined(out)


def rest(rows: list[dict]) -> list[dict]:
    """The small tools, only counted."""
    out, count = [], {}
    if looked := [r for r in rows if r["tool"] in LOOKED]:
        out.append(piece(f"looked into files and folders{times(len(looked))}", looked))
    for r in rows:
        if r["tool"] not in LOOKED:
            count.setdefault(TOOLS.get(r["tool"], r["tool"].replace("_", " ")), []).append(r)
    return out + [piece(f"used {name}{times(len(rs))}", rs) for name, rs in count.items()]
