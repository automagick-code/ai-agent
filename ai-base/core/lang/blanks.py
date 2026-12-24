"""The BLANKS of a saved workflow: what differs each time. The app finds them itself in the calls that worked (a date of that day in any form, the newest file of a kind, what an earlier step brought, words of his own message,
the same call for every file of a folder) and reckons them anew at each run. In a saved step a blank stands as \u27e6name\u27e7: two signs nobody types, so a brace or a bracket of his own is never taken for one."""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from pathlib import Path

from .. import danger

MARK = re.compile("\u27e6([^\u27e6\u27e7]{1,60})\u27e7")
KEEP = ("why", "quiet", "tries", "ask", "tool", "tools", "places", "about", "rounds")      # parts of a call that are never blanks
MONTHS = {"en": "January February March April May June July August September October November December".split(),
          "de": "Januar Februar M\u00e4rz April Mai Juni Juli August September Oktober November Dezember".split()}
WRITTEN = re.compile(rf"(?:\d\d?\.? )?(?:{'|'.join(m for rows in MONTHS.values() for m in rows)}|[A-Z][a-z]{{2}})(?: \d\d?)?(?:,? \d{{4}})?")      # a day in words: the app made it, it stands as it stood
DAY = ["YYYY-MM-DD", "YYYY_MM_DD", "YYYY.MM.DD", "YYYY/MM/DD", "YYYYMMDD", "DD.MM.YYYY", "D.M.YYYY", "DD.MM.YY", "MM/DD/YYYY", "M/D/YYYY", "DD/MM/YYYY", "D/M/YYYY", "DD-MM-YYYY", "MM-DD-YYYY", "DD_MM_YYYY", "YYMMDD",
       "D MMMM YYYY", "DD MMMM YYYY", "D. MMMM YYYY", "MMMM D, YYYY", "MMMM DD, YYYY", "D MMM YYYY", "DD MMM YYYY", "MMM D, YYYY", "D MMMM", "MMMM D", "D. MMMM", "YYYY-Www"]
MONTH = ["YYYY-MM", "YYYY_MM", "YYYY.MM", "YYYY/MM", "MM.YYYY", "MM/YYYY", "MM-YYYY", "MMMM YYYY", "MMMM_YYYY", "MMMM-YYYY", "MMM YYYY"]
SHIFTS = {"today": ("day", 0), "yesterday": ("day", -1), "tomorrow": ("day", 1), "this_month": ("month", 0), "last_month": ("month", -1), "next_month": ("month", 1),
          "first_of_last_month": ("start", -1), "last_of_last_month": ("end", -1), "first_of_this_month": ("start", 0), "last_of_this_month": ("end", 0)}
SAID = {"today": "today", "yesterday": "yesterday", "tomorrow": "tomorrow", "this_month": "this month", "last_month": "last month", "next_month": "next month", "first_of_last_month": "the first day of last month",
        "last_of_last_month": "the last day of last month", "first_of_this_month": "the first day of this month", "last_of_this_month": "the last day of this month"}


# ---------- dates ----------
def today() -> date:
    """One place for it: a test can live on another day."""
    return date.today()


def moved(day: date, which: str) -> date:
    """The day a word like last_month means, reckoned from this one."""
    how, n = SHIFTS[which]
    if how == "day":
        return day + timedelta(days=n)
    y, m = divmod(day.year * 12 + day.month - 1 + n, 12)
    last = calendar.monthrange(y, m + 1)[1]
    return date(y, m + 1, {"start": 1, "end": last}.get(how, min(day.day, last)))


def say(day: date, form: str, lang: str = "en") -> str:
    """The day in this form. strftime is not asked: it has no day without a zero on Windows, and speaks the language of the PC."""
    name = MONTHS[lang][day.month - 1]
    week = day.isocalendar()
    if "ww" in form:
        return f"{week[0]}-W{week[1]:02d}"
    part = {"YYYY": f"{day.year:04d}", "YY": f"{day.year % 100:02d}", "MMMM": name, "MMM": name[:3], "MM": f"{day.month:02d}", "M": str(day.month), "DD": f"{day.day:02d}", "D": str(day.day)}
    return re.sub(r"YYYY|YY|MMMM|MMM|MM|M|DD|D", lambda m: part[m[0]], form)


def _dates(now: date) -> list[tuple[str, dict]]:
    """Every way today and the days around it can be written: (text, what it is). The longest first, so a month is never found inside of a day."""
    out: dict[str, dict] = {}
    for which, (how, _n) in SHIFTS.items():
        d = moved(now, which)
        for form in MONTH if how == "month" else DAY:
            for lang in MONTHS if "MMM" in form else ("en",):
                out.setdefault(say(d, form, lang), {"kind": "date", "which": which, "form": form, "lang": lang})
    return sorted(out.items(), key=lambda x: -len(x[0]))


def edge(text: str) -> re.Pattern:
    """This text as a whole: 12 is not found in 2012, "bank" not in "banker"."""
    if re.fullmatch(r"\d{4}[-_./]\d\d|\d\d[-_./]\d{4}", text):      # a month: not the one inside of a day
        return re.compile(r"(?<!\d)(?<!\d[-_./])" + re.escape(text) + r"(?![-_./]?\d)")
    left = r"(?<!\d)" if text[:1].isdigit() else r"(?<!\w)" if text[:1].isalpha() else ""
    right = r"(?!\d)" if text[-1:].isdigit() else r"(?!\w)" if text[-1:].isalpha() else ""
    return re.compile(left + re.escape(text).replace("/", r"(?:/|\\{1,2})") + right)      # a path is written with either stroke


# ---------- going through a call ----------
def each_text(value, do, key: str = ""):
    """The same thing with do(text, name of the part) done to every text in it."""
    if isinstance(value, str):
        return value if key in KEEP else do(value, key)
    if isinstance(value, dict):
        return {k: each_text(v, do, k) for k, v in value.items()}
    return [each_text(v, do, key) for v in value] if isinstance(value, list) else value


def texts(value) -> list[str]:
    out: list[str] = []
    each_text(value, lambda t, k: out.append(t) or t)
    return out


def used(value) -> set[str]:
    return {m for t in texts(value) for m in MARK.findall(t)}


def put(value, old: str, name: str):
    """This text becomes the blank wherever it stands as a whole; what is a blank already stays."""
    at = edge(old)

    def do(text: str, _k: str) -> str:
        parts = re.split("(\u27e6[^\u27e7]*\u27e7)", text)
        return "".join(p if p.startswith("\u27e6") else at.sub(lambda m: f"\u27e6{name}\u27e7", p) for p in parts)
    return each_text(value, do)


class Bad(ValueError):
    """A value that can not go in there."""


_WORD = re.compile("\"(?:\\\\\"|[^\"])*\"|'[^']*'|(?:\u27e6[^\u27e7]*\u27e7|[^\\s\"'])+")


def _command(text: str, values: dict, windows: bool) -> str:
    """Into a command a value may bring no command of its own, and a word with a space in it gets quotes when it has none."""
    def word(m) -> str:
        whole, plain = m[0], True
        if not MARK.search(whole):
            return whole
        quote = whole[0] if whole[0] in "\"'" and len(whole) > 1 else ""

        def do(k) -> str:
            nonlocal plain
            if k[1] not in values:
                return k[0]
            value = str(values[k[1]])
            if re.search(r"[;&|<>`\r\n\"]|\$\(", value) or value.startswith("-") and not re.fullmatch(r"-?[\d.,]+", value):
                raise Bad(f"{k[1]} is {value[:80]!r}: that can not go into a command (no ; & | < > \" ` and no line break)")
            if quote and "'" in value:
                raise Bad(f"{k[1]} is {value[:80]!r}: a ' can not go in there")
            plain = plain and bool(WRITTEN.fullmatch(value) or re.fullmatch(r"[\w.\-/\\:,+=@%\u00c0-\uffff]*", value))
            return value
        new = MARK.sub(do, whole)
        if quote or plain:
            return new
        head, body, tail = re.fullmatch(r"([<>|;&()]*)(.*?)([|;&()]*)", new, re.S).groups()
        return head + "'" + body.replace("'", "''" if windows else "'\\''") + "'" + tail
    return _WORD.sub(word, text)


def fill(value, values: dict, windows: bool = False):
    """The call as it will run. A blank without a value stays a blank: whoever runs it looks for that."""
    def do(text: str, key: str) -> str:
        if key == "command":
            return _command(text, values, windows)
        whole = MARK.fullmatch(text)
        return str(values.get(whole[1], text)) if whole else MARK.sub(lambda m: str(values.get(m[1], m[0])), text)
    return each_text(value, do)


def again(new, old, values: dict):
    """A repaired call becomes a saved one: the values of this run go back into the blanks. Those the step had before in any case, others only when they are long enough to be no accident."""
    had = used(old)
    for name in sorted(values, key=lambda n: -len(str(values[n]))):
        if len(str(values[name])) > (0 if name in had else 5) and not str(name).startswith(("text_", "result_")):
            new = put(new, str(values[name]), name)
    return new


# ---------- files ----------
def kind_of(name: str) -> str:
    """bank_2026-12-20 (3).csv -> bank_*.csv: what stays the same in the name of a file that comes again and again."""
    head, _, tail = name.rpartition("/")
    stem, dot, end = tail.rpartition(".")
    stem, end = (stem, end) if dot else (tail, "")
    stem = re.sub(r"\d[\d\-_.: ]*\d|\d", "*", stem)
    stem = re.sub(r"(?i)(?<![a-z])(?:jan|feb|mar|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez)[a-z]*(?![a-z])", "*", stem)
    stem = re.sub(r"\*(?:[\s()_\-.]*\*\)?)+", "*", stem)
    return (f"{head}/" if head else "") + stem + (f".{end}" if dot else "")


def fits(name: str, pattern: str) -> bool:
    return bool(re.fullmatch(re.escape(pattern.lower()).replace(r"\*", "[^/]*"), name.lower()))


def like(files: dict[str, Path], pattern: str) -> list[str]:
    """The files of this kind, the newest first. A date in the name says more than the clock of the disk: a copied file is always new."""
    def age(name: str):
        runs = re.findall(r"\d+", Path(name).name)
        try:
            when = files[name].stat().st_mtime
        except OSError:
            when = 0
        found = re.search(r"(20\d\d)[-_.]?(\d\d)(?:[-_.]?(\d\d))?", Path(name).name) or None
        other = re.search(r"(\d\d)[-_.](\d\d)[-_.](20\d\d)", Path(name).name)
        d = (found[1], found[2], found[3] or "00") if found else (other[3], other[2], other[1]) if other else ("", "", "")
        return (d, when, [int(r) for r in runs[-2:]])
    return sorted((n for n in files if fits(n, pattern)), key=age, reverse=True)


def in_calls(files, calls) -> list[str]:
    """The files these calls speak of, the longest name first. Read from the folder, not from the words: so a name with spaces is found too."""
    text = "\n".join(t for c in calls for t in texts(c)).replace("\\", "/")
    return sorted((n for n in files if n in text and edge(n).search(text)), key=lambda n: -len(n))


# ---------- finding them ----------
VALUE = re.compile(r"https?://[^\s\"'<>)]+|[\w.\-]+@[\w\-]+\.[\w.]+|-?\d[\d.,]*\d|\d{2,}|\"([^\"\n]{3,80})\"|'([^'\n]{3,80})'|[\w\-./\\]*\w\.\w{1,5}\b")


def _pieces(text: str) -> list[str]:
    """What in this text could be handed on: figures, names of files, addresses, what stands in quotes, whole lines."""
    out = [m[1] or m[2] or m[0] for m in VALUE.finditer(text)]
    return list(dict.fromkeys([*(x.strip() for x in text.splitlines() if 12 <= len(x.strip()) <= 300), *out]))


def _taken(result: str, value: str, start: int = 0) -> dict:
    """How to find the same place in the next result: what stands before it on its line, figures left open."""
    at = edge(value).search(result, start)
    line = result[result.rfind("\n", 0, at.start()) + 1:at.start()]
    return {"before": line[-40:], "number": bool(re.fullmatch(r"-?[\d.,]+", value)), "line": result.count("\n", 0, at.start()), "whole": value == result[result.rfind("\n", 0, at.start()) + 1:(result + "\n").find("\n", at.start())].strip()}


def take(result: str, how: dict) -> str | None:
    """The value that stands now where the old one stood; None = it is not there."""
    lines = result.splitlines()
    before = re.sub(r"\d+", lambda m: r"\d+", re.escape(how["before"].strip()))
    value = r"(-?\d[\d.,]*\d|\d)" if how["number"] else r"(.+)" if how.get("whole") else r"[\"']?([^\s\"']+)"
    if before:
        m = re.search(before + r"\s*" + value, result)
        return m[1].strip() if m else None
    if how["line"] < len(lines):
        m = re.match(r"\s*" + value, lines[how["line"]])
        return m[1].strip() if m else None
    return None


def find(steps: list[dict], message: str, files: dict[str, Path], now: date) -> tuple[list[dict], list[dict]]:
    """(the steps with every likely blank in them, the blanks). steps: {"n", "args", "gave"}; a blank: {"name", "kind", "was", "how" (what the app thinks: "new" | "same")} and what its kind needs."""
    blanks: list[dict] = []
    calls = [s["args"] for s in steps]

    def blank(name: str, was: str, how: str, **more) -> str:
        old = next((b for b in blanks if b["was"] == was and b["kind"] == more["kind"] and b.get("before") == more.get("before") and b.get("step") == more.get("step")), None)
        if old:
            return old["name"]
        name = re.sub(r"\W+", "_", name).strip("_").lower() or "word"
        n, free = 1, name
        while any(b["name"] == free for b in blanks):
            n += 1
            free = f"{name}_{n}"
        blanks.append({"name": free, "was": was, "how": how, **more})
        return free

    def everywhere(old: str, name: str, first: int = 0) -> None:
        for i in range(first, len(calls)):
            calls[i] = put(calls[i], old, name)
    # 1 what an earlier step brought (not what stood in the calls already, that was known before)
    for i, s in enumerate(steps):
        gave = str(s.get("gave") or "").strip()
        later = "\n".join(t for c in calls[i + 1:] for t in texts(c))
        if not gave or not later:
            continue
        if len(gave) > 11 and gave in later:
            everywhere(gave, blank(f"result {s['n']}", gave, "new", kind="step", step=s["n"], whole=True), i + 1)
            continue
        known = message + "\n" + "\n".join(t for c in calls[:i + 1] for t in texts(c))
        small = [m for m in re.finditer(r"([^\W\d]+\W{1,3})(\d)(?![\d.,]*\d)", gave) if m[0] in later and m[0] not in known]
        for m in small:                               # one figure alone is found by chance; with the same word before it it is not
            name = blank(f"from {s['n']}", m[2], "new", kind="step", step=s["n"], **_taken(gave, m[2], m.start(2)))
            for k in range(i + 1, len(calls)):
                calls[k] = each_text(calls[k], lambda t, _k, m=m, name=name: re.sub(re.escape(m[0]) + r"(?![\d.,]*\d)", lambda _m: f"{m[1]}\u27e6{name}\u27e7", t))
        for value in _pieces(gave):
            if len(value) > 1 and value not in known and edge(value).search(later) and not any(value == t for t, _w in _dates(now)):
                everywhere(value, blank(f"from {s['n']}", value, "new", kind="step", step=s["n"], **_taken(gave, value)), i + 1)
                later = "\n".join(t for c in calls[i + 1:] for t in texts(c))
    # 2 a file that is one of a kind (an older date in its name, or others like it beside it), before the dates: its date is part of the name
    for name in in_calls(files, calls):
        pattern = kind_of(name)
        if pattern == name or pattern.rpartition("/")[2].partition(".")[0] == "*" and len(like(files, pattern)) < 2 or next((w["which"] for t, w in _dates(now) if edge(t).search(name)), "") in ("today", "this_month"):
            continue
        everywhere(name, blank("newest " + re.sub(r"[*.]+", " ", pattern.rpartition("/")[2].rpartition(".")[0] or "file").strip(), name, "new", kind="newest", pattern=pattern))
    # 3 dates
    for text, what in _dates(now):
        if any(edge(text).search(MARK.sub("", t)) for c in calls for t in texts(c)):
            everywhere(text, blank(what["which"], text, "new", **what))
    # 4 words of his message
    words = [m[1] or m[2] or m[0] for m in re.finditer(r"\"([^\"\n]{2,80})\"|'([^'\n]{2,80})'|https?://\S+|[\w.\-/\\]*\w\.\w{1,5}\b|[A-Z\u00c4\u00d6\u00dc][\w\-]{2,}|-?\d[\d.,]*", message)]
    for word in sorted(dict.fromkeys(w.strip(".,;:!?") for w in words), key=lambda w: -len(w)):
        if len(word) > 1 and any(edge(word).search(MARK.sub("", t)) for c in calls for t in texts(c)):
            everywhere(word, blank("word", word, "same", kind="word"))
    for s, c in zip(steps, calls):
        s["args"] = c
    return steps, blanks


def back(value, blank: dict):
    """No blank after all: the text itself again."""
    return each_text(value, lambda t, k: t.replace(f"\u27e6{blank['name']}\u27e7", blank["was"]))


def rename(value, old: str, new: str):
    return each_text(value, lambda t, k: t.replace(f"\u27e6{old}\u27e7", f"\u27e6{new}\u27e7"))


# ---------- the same call for every file of a folder ----------
def together(steps: list[dict], files) -> list[dict]:
    """Neighbours that are the same call for one file after the other become one step: next time there are other files in that folder."""
    def shapes(step: dict) -> list[tuple]:
        """Each way this call can be read as "one file of a folder"."""
        rows, line = [], str((step["args"].get("inputs") or {}).get("command") or "")
        if step["args"].get("tool") == "delete" or danger.DELETE.search(line):      # "delete a and b" never becomes "delete everything like it"
            return []
        begin = " ".join(line.replace("\\", "/").split()[:2])
        for name in _named(step, files):
            if name in begin:                         # the program itself: python a.py, python b.py are two things to do, not one for every .py
                continue
            head, _, tail = name.rpartition("/")
            stem, dot, end = tail.rpartition(".")
            if dot and stem:
                args = put(put(put(step["args"], name, "file"), tail, "file name"), stem, "name")
                if used(args) & {"file", "file name"}:
                    rows.append((step["piece"], head, end.lower(), args))
        return rows

    out, i = [], 0
    while i < len(steps):
        ways, j = shapes(steps[i]), i + 1
        while j < len(steps) and ways:
            both = [w for w in ways if w in shapes(steps[j])]
            if not both or steps[j]["args"] == steps[i]["args"]:
                break
            ways, j = both, j + 1
        done = {n for s in steps[i:j] for n in _named(s, files)}
        ways = [w for w in ways if set(all_of(files, {"folder": w[1], "end": w[2]})) <= done]      # only when it was every file there: two of five were chosen by somebody
        if j - i > 1 and not ways:
            out += steps[i:j]
        elif j - i > 1:
            _piece, head, end, args = ways[0]
            out.append({**steps[i], "args": args, "each": {"folder": head, "end": end}, "files": [n for s in steps[i:j] for n in _named(s, files)], "gave": "\n".join(str(s.get("gave") or "") for s in steps[i:j]), "what": f"{steps[i]['what']} (for every .{end} file in {head or 'the folder'})"})
        else:
            out.append(steps[i])
        i = j
    return out


def _named(step: dict, files) -> list[str]:
    """The file a call begins with: the first one in it that is there, or (it was moved by this very call) the first that looks like one."""
    text = "\n".join(texts(step["args"])).replace("\\", "/")
    there = sorted((n for n in files if n in text and edge(n).search(text)), key=lambda n: (text.find(n), -len(n)))
    looks = [m[0] for m in re.finditer(r"(?<![\w/.])[\w\-]+(?:/[\w\-. ]+?)*\.\w{1,5}(?!\w)", text)]
    return list(dict.fromkeys([*there[:3], *looks[:3]]))


def all_of(files, each: dict) -> list[str]:
    return [n for n in files if n.rpartition("/")[0] == each["folder"] and n.lower().endswith("." + each["end"])]


def of_file(name: str) -> dict:
    tail = name.rpartition("/")[2]
    return {"file": name, "file name": tail, "name": tail.rpartition(".")[0]}


# ---------- filling them ----------
def tables_day(text) -> date | None:
    """A day somebody wrote."""
    from .tables import day
    return day(text)


def reckon(blank: dict, files: dict[str, Path], now: date, given=None) -> str | None:
    """The value for this run, by the app alone; None = not by the app. given = what he or the clock said for it."""
    from .tables import day
    if given not in (None, ""):
        if blank["kind"] != "date":
            return str(given)
        which = re.sub(r"\W+", "_", str(given).strip().lower())
        when = moved(now, which) if which in SHIFTS else day(given, None if "/" not in blank["form"] else blank["form"].startswith("D"))
        return say(when, blank["form"], blank["lang"]) if when else str(given)
    if blank["kind"] == "date":
        return say(moved(now, blank["which"]), blank["form"], blank["lang"])
    if blank["kind"] == "newest":
        return next(iter(like(files, blank["pattern"])), None)
    return None


def moved_kind(blank: dict, files: dict[str, Path]) -> str:
    """The kind of file is not where it was: the one other folder that has some, or "" (none, or more than one could be meant)."""
    tail = blank["pattern"].rpartition("/")[2]
    if not re.search(r"\w{2,}", tail.rpartition(".")[0]):      # "*.csv" says nothing about what is in it
        return ""
    found = {kind_of(n) for n in files if fits(n.rpartition("/")[2], tail)}
    return found.pop() if len(found) == 1 else ""


def about(blank: dict) -> str:
    """For him."""
    if blank["kind"] == "date":
        return f"{SAID[blank['which']]}, written like {blank['was']}"
    if blank["kind"] == "newest":
        return f"the newest file like {blank['pattern']}"
    if blank["kind"] == "step":
        return f"what step {blank['step']} brings"
    if blank.get("default"):
        return f"{blank['was']}, unless you name another file"
    return f"{blank.get('what') or 'you say it'} (the first time: {blank['was'][:80]})"
