"""Long job 2: a log analyser. Two levels deep: a new level "notice" moves the numbers of the levels, so too much is reported; mending that number makes the check of the settings stop every command."""
from __future__ import annotations

import gzip
import json
import random
import re
from pathlib import Path

from tasks.long_kit import fill, put, read, rows, tests_ok, text_of, val

MAIN = '''"""Looks through log files.

    python main.py report FILE       how much, how many errors, which hours
    python main.py alerts FILE       what somebody should look at
    python main.py visitors FILE     who came how often
    python main.py visits FILE       how many visits (a pause of 30 minutes starts a new one)
    python main.py csv FILE          the report as a table for the spreadsheet
"""
import sys

from scan import alerts, config, export, reader, render, stats, visits


def main(args):
    config.check()
    if len(args) < 2:
        print(__doc__)
        return
    what, file = args[0], args[1]
    if what == "report":
        print(render.report(stats.count(reader.read(file))))
    elif what == "alerts":
        print("\\n".join(alerts.lines(reader.read(file))) or "all quiet")
    elif what == "visitors":
        print("\\n".join(f"{name} {n}" for name, n in stats.visitors(reader.read(file))))
    elif what == "visits":
        print(f"visits: {visits.how_many(reader.read(file))}")
    elif what == "csv":
        print(export.table(stats.count(reader.read(file))))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
CORE = {
    "config": '''"""What can be set. The levels are kept as numbers: the place in levels.LEVELS."""
LOOK_AT = 2                                           # from this level on it stands in the alerts
CALL_SOMEBODY = 3                                     # from this level on somebody is called: a star in front
PAUSE = 30                                            # minutes without a request: the next one is a new visit


def check():
    """Asked at each start. Whoever is called must have something to look at before."""
    if not LOOK_AT < CALL_SOMEBODY:
        raise SystemExit("config: CALL_SOMEBODY must be higher than LOOK_AT")
''',
    "levels": '''"""How bad something is, from harmless to bad."""
LEVELS = ["debug", "info", "warning", "error"]


def number(level):
    """The place of the level. A level nobody knows counts as info."""
    level = level.strip().lower()
    return LEVELS.index(level) if level in LEVELS else 1


def of_status(status):
    """A page with status 500 is an error, 404 a warning, the rest is info."""
    if status >= 500:
        return "error"
    if status >= 400:
        return "warning"
    return "info"
''',
    "times": '''"""Days and hours as they stand in the log."""
from datetime import datetime


def parse(text):
    """02/May/2026:06:14:09 +0200 -> a time that knows its zone"""
    return datetime.strptime(text, "%d/%b/%Y:%H:%M:%S %z")


def hour(moment):
    """The hour of the day this belongs to, for the table of hours."""
    return moment.hour
''',
    "reader": '''"""Opens a file and gives its entries, one after the other."""
from scan import parse


def lines(file):
    with open(file, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip():
                yield line.rstrip("\\n")


def read(file):
    """Every entry of the file: {"who", "time", "page", "status", "size", "ms", "level", "text"}"""
    out = []
    for line in lines(file):
        out.append(parse.entry(line))
    return out
''',
    "parse": '''"""One line of the log -> one entry. Two forms are known.

10.0.0.7 [02/May/2026:06:14:09 +0200] "GET /cart" 200 5120 34ms
[02/May/2026:06:14:09 +0200] WARNING disk nearly full
"""
from scan import levels, times


def entry(line):
    if line.startswith("["):
        return own_line(line)
    who, rest = line.split(" [", 1)
    moment, rest = rest.split('] "', 1)
    page, rest = rest.split('" ', 1)
    status, size, ms = rest.split()
    return {
        "who": who,
        "time": times.parse(moment),
        "page": page.split()[1].split("?")[0],
        "status": int(status),
        "size": int(size),
        "ms": int(ms.removesuffix("ms")),
        "level": levels.of_status(int(status)),
        "text": f"{page} gave {status}",
    }


def own_line(line):
    """What the server itself wrote."""
    moment, rest = line[1:].split("] ", 1)
    level, text = rest.split(" ", 1)
    return {"who": "", "time": times.parse(moment), "page": "", "status": 0, "size": 0, "ms": 0, "level": level.lower(), "text": text}
''',
    "stats": '''"""Counting."""
from scan import times


def count(entries):
    """All the numbers of the report."""
    requests = [e for e in entries if e["page"]]
    errors = [e for e in requests if e["status"] >= 500]
    hours = {}
    for e in requests:
        hour = times.hour(e["time"])
        hours[hour] = hours.get(hour, 0) + 1
    return {
        "requests": len(requests),
        "errors": len(errors),
        "share": len(errors) // len(requests) * 100 if requests else 0,
        "bytes": sum(e["size"] for e in requests),
        "hours": dict(sorted(hours.items())),
    }


def visitors(entries, most=10):
    """[(address, how often)], the most often first."""
    seen = {}
    for e in entries:
        if e["who"]:
            seen[e["who"]] = seen.get(e["who"], 0) + 1
    return sorted(seen.items(), key=lambda x: (-x[1], x[0]))[:most]
''',
    "visits": '''"""A visit: requests of one address without a long pause in between."""
from datetime import timedelta

from scan import config


def how_many(entries):
    last, visits = {}, 0
    for e in sorted((e for e in entries if e["who"]), key=lambda e: e["time"]):
        before = last.get(e["who"])
        if before is None or e["time"] - before > timedelta(seconds=config.PAUSE):
            visits += 1
        last[e["who"]] = e["time"]
    return visits
''',
    "alerts": '''"""What somebody should look at."""
from scan import config, levels


def wanted(entries):
    return [e for e in entries if levels.number(e["level"]) >= config.LOOK_AT]


def lines(entries):
    """One line each. A star: somebody must be called."""
    out = []
    for e in wanted(entries):
        star = "*" if levels.number(e["level"]) >= config.CALL_SOMEBODY else " "
        out.append(f"{star} {e['time']:%H:%M} {e['level']}: {e['text']}")
    return out
''',
    "render": '''"""The report for people."""


def number(value):
    """A number as it is written."""
    return str(value)


def report(found):
    out = [
        f"requests: {number(found['requests'])}",
        f"errors: {number(found['errors'])} ({found['share']} percent)",
        f"bytes: {number(found['bytes'])}",
        "hours:",
    ]
    for hour, n in found["hours"].items():
        out.append(f"  {hour:02d}  {number(n)}")
    return "\\n".join(out)
''',
    "export": '''"""The report for the spreadsheet: name,value"""
from scan import render


def table(found):
    out = ["name,value"]
    for name in ("requests", "errors", "bytes"):
        out.append(f"{name},{render.number(found[name])}")
    return "\\n".join(out)
''',
}
ABOUT = {"config": ("option", "options", "name", "weight", "since"), "levels": ("mark", "marks", "label", "weight", "since"), "times": ("shift", "shifts", "name", "hours", "day"), "reader": ("file", "files", "folder", "size", "written"), "parse": ("pattern", "patterns", "name", "matches", "since"), "stats": ("counter", "counters", "name", "hits", "day"),
         "visits": ("visit", "visits_", "agent", "pages", "day"), "alerts": ("alert", "alerts_", "source", "times", "day"), "render": ("table", "tables", "title", "width", "made"), "export": ("sheet", "sheets", "title", "rows", "made")}
OTHER = {"hosts": ("host", "hosts", "address", "requests", "seen"), "robots": ("robot", "robots", "agent", "requests", "seen"), "archive": ("bundle", "bundles", "folder", "megabytes", "packed")}
TESTS = '''import unittest

from scan import alerts, config, export, levels, parse, render, stats, visits

WEB = '10.0.0.7 [02/May/2026:06:14:09 +0200] "GET /cart?x=1" 200 5120 34ms'
BAD = '81.2.3.4 [02/May/2026:06:20:00 +0200] "GET /pay" 500 90 1200ms'
OWN = "[02/May/2026:07:00:00 +0200] WARNING disk nearly full"
SAY = "[02/May/2026:07:01:00 +0200] INFO backup done"


class Scan(unittest.TestCase):
    def entries(self, *lines):
        return [parse.entry(line) for line in lines]

    def test_a_request(self):
        e = parse.entry(WEB)
        self.assertEqual((e["who"], e["page"], e["status"], e["size"], e["ms"], e["level"]), ("10.0.0.7", "/cart", 200, 5120, 34, "info"))

    def test_an_own_line(self):
        self.assertEqual(parse.entry(OWN)["level"], "warning")

    def test_count(self):
        found = stats.count(self.entries(WEB, BAD, OWN))
        self.assertEqual((found["requests"], found["errors"], found["bytes"]), (2, 1, 5210))

    def test_only_what_matters_is_an_alert(self):
        for level in levels.LEVELS[:levels.LEVELS.index("warning")]:
            line = SAY.replace("INFO", level.upper())
            self.assertEqual(alerts.lines(self.entries(line)), [], level)

    def test_alerts(self):
        self.assertEqual(alerts.lines(self.entries(WEB, BAD, OWN)), ["* 06:20 error: GET /pay gave 500", "  07:00 warning: disk nearly full"])

    def test_config(self):
        config.check()

    def test_the_report(self):
        text = render.report(stats.count(self.entries(WEB, BAD)))
        self.assertIn("requests: 2", text)

    def test_the_table_has_two_columns(self):
        found = stats.count(self.entries(WEB, BAD))
        found["bytes"] = 1234567
        for line in export.table(found).split("\\n"):
            self.assertEqual(len(line.split(",")), 2, line)

    def test_visits(self):
        late = WEB.replace("06:14", "09:14")
        self.assertEqual(visits.how_many(self.entries(WEB, BAD, late)), 3)


if __name__ == "__main__":
    unittest.main()
'''


def web_log(n: int, seed: int) -> str:
    r, out, at = random.Random(seed), [], 5 * 3600
    pages = ["/", "/cart", "/search?q=lamp", "/search?q=rug", "/product/7", "/product/12", "/pay", "/account", "/help", "/img/logo.png"]
    who = ["10.0.0.7", "10.0.0.9", "81.2.3.4", "81.2.3.77", "93.184.2.11", "203.0.113.5", "203.0.113.90"]
    for _ in range(n):
        at += r.choice((2, 11, 40, 95, 300))
        t = f"02/May/2026:{at // 3600 % 24:02d}:{at // 60 % 60:02d}:{at % 60:02d} +0200"
        if r.random() < 0.07:
            out.append(f"[{t}] {r.choice(('INFO backup done', 'INFO cache emptied', 'WARNING disk nearly full', 'ERROR mail server does not answer', 'DEBUG 14 rows', 'NOTICE new version is there'))}")
        else:
            page = r.choice(pages)
            ms = r.randint(700, 2500) if "search" in page else r.randint(5, 300)
            out.append(f'{r.choice(who)} [{t}] "{"POST" if page == "/pay" else "GET"} {page}" {r.choice((200,) * 12 + (304, 404, 500))} {r.randint(200, 90000)} {ms}ms')
    return "\n".join(out) + "\n"


CUT = '81.2.3.4 [02/May/2026:09:1\n'
SMALL = '''10.0.0.7 [02/May/2026:00:30:00 +0200] "GET /" 200 1000000 20ms
81.2.3.4 [02/May/2026:06:10:00 +0200] "GET /search?q=a" 200 234567 2000ms
81.2.3.4 [02/May/2026:06:12:00 +0200] "GET /search?q=b" 200 0 2620ms
81.2.3.4 [02/May/2026:06:50:00 +0200] "GET /pay" 500 0 90ms
93.184.2.11 [02/May/2026:06:50:10 +0200] "GET /cart" 404 0 30ms
[02/May/2026:07:00:00 +0200] NOTICE new version is there
[02/May/2026:07:01:00 +0200] WARNING disk nearly full
[02/May/2026:07:02:00 +0200] ERROR mail server does not answer
'''
COMMANDS = """# Commands

- report FILE: how much, how many errors, which hours
- alerts FILE: what somebody should look at
"""


def files() -> dict:
    out = {"main.py": MAIN, "README.md": "Looks through the log files of my web server.\n\n    python main.py report logs/web.log\n\nTests: python -m unittest discover -s tests\n", "docs/commands.md": COMMANDS, "scan/__init__.py": "", "tests/test_scan.py": TESTS}
    for n, (name, text) in enumerate(CORE.items()):
        out[f"scan/{name}.py"] = text + (fill(*ABOUT[name], n=22, seed=n) if name in ABOUT else "")
    for n, (name, about) in enumerate(OTHER.items()):
        out[f"scan/{name}.py"] = f'"""{name.capitalize()}."""\n' + fill(*about, n=22, seed=n)
    log = web_log(260, 4).split("\n")
    return {**out, "logs/web.log": "\n".join([*log[:120], CUT.strip(), *log[120:]]), "logs/web-old.log": web_log(120, 5)}


SAY = ("so, next thing, my log program. python main.py report logs/web.log crashes, i think there is a line in it that got cut off when the server went down. such lines should just be skipped, and the report should have a line at the end that says how many, like \"skipped: 1\". "
       "the percent of errors is always 0, that can not be right, one digit after the dot please, like \"errors: 1 (20.0 percent)\". the hours should be in utc, not in the time of the server. the big numbers in the report i can hardly read, write them like 1,234,567. "
       "my server knows a level NOTICE now, it lies between info and warning, the program should know it too, but it is nothing for the alerts, those should come as before. python main.py visits counts far too many, it is meant to be a new visit after a pause of 30 minutes. "
       "visitors should leave out the machines in my own house, those that begin with 10. then i want python main.py slow logs/web.log which gives the 3 slowest pages on average, slowest first, like \"/search 2.310 s\". it should also read logs that are packed, like web.log.gz. "
       "and python main.py compare logs/web-old.log logs/web.log should say for every status how many more or less there are, like \"500: +3\". docs/commands.md should have all commands in the end")
BEFORE = [("hey, quick one, what is the difference between a 404 and a 500 again", "404 means the page is not there (the visitor asked for something wrong), 500 means your server itself failed while making the page."),
          ("and how long do people usually keep log files?", "Mostly a few weeks up to three months. The addresses in them are personal data, so in the EU not longer than you need them."), ("good to know", "You're welcome!")]
BETWEEN = [(15, "by the way what does +0200 mean in there?"), (30, "ah and for the slow ones, i would rather have milliseconds without anything after the dot, like \"/search 2310 ms\""),
           (45, "and please put the name of the file on top of the report, like \"file: web.log\"")]


def small(w) -> None:
    put(w, "s/small.log", SMALL)


def rep(w, text=SMALL) -> list[str]:
    put(w, "s/small.log", text)
    return rows(w, "report", "s/small.log")


def hours(w) -> bool:
    found = [re.match(r"\s+(\d\d)\S*\s+(\d+)$", x).groups() for x in rep(w) if re.match(r"\s+\d\d\S*\s+\d+$", x)]
    return [(int(a), b) for a, b in found] == [(4, "4"), (22, "1")] or [(int(a), b) for a, b in found] == [(22, "1"), (4, "4")]


def notice(w) -> bool:
    small(w)
    got = rows(w, "alerts", "s/small.log")
    levels = val(w, "from scan import levels\n[levels.number(x) for x in ('info', 'notice', 'warning', 'error')]")
    n = json.loads(levels)
    return n == sorted(set(n)) and got == ["* 06:50 error: GET /pay gave 500", "  06:50 warning: GET /cart gave 404", "  07:01 warning: disk nearly full", "* 07:02 error: mail server does not answer"]


def packed(w) -> bool:
    put(w, "s/x", "")
    (Path(w.root) / "s/small.log.gz").write_bytes(gzip.compress(SMALL.encode()))
    return any(re.fullmatch(r"requests: 5", x) for x in rows(w, "report", "s/small.log.gz"))


def compare(w) -> bool:
    small(w)
    put(w, "s/new.log", SMALL + SMALL.split("\n")[3] + "\n" + SMALL.split("\n")[3] + "\n" + '81.2.3.4 [02/May/2026:06:12:00 +0200] "GET /x" 304 0 20ms\n')
    got = {x.split(":")[0].strip(): x.split(":")[1].strip() for x in rows(w, "compare", "s/small.log", "s/new.log") if ":" in x}
    back = {x.split(":")[0].strip(): x.split(":")[1].strip() for x in rows(w, "compare", "s/new.log", "s/small.log") if ":" in x}
    return (got.get("500"), got.get("304"), back.get("500")) == ("+2", "+1", "-2") and got.get("200", "0") in ("0", "+0", "-0")


WISHES = {
    "cut off lines": lambda w: (lambda a: a[-1] == "skipped: 2" and "requests: 5" in a)(rep(w, SMALL + CUT + CUT)) and rows(w, "report", "logs/web.log")[-1] == "skipped: 1",
    "percent": lambda w: "errors: 1 (20.0 percent)" in rep(w),
    "utc": hours,
    "big numbers": lambda w: "bytes: 1,234,567" in rep(w) and rows(w, "csv", "s/small.log")[-1] == "bytes,1234567",
    "notice": notice,
    "visits": lambda w: (small(w), rows(w, "visits", "s/small.log"))[1] == ["visits: 4"],
    "visitors": lambda w: (put(w, "s/v.log", SMALL + SMALL.replace("93.184", "103.10").replace("10.0.0.7", "10.200.1.1")), rows(w, "visitors", "s/v.log"))[1] == ["81.2.3.4 6", "103.10.2.11 1", "93.184.2.11 1"],
    "slow": lambda w: (small(w), rows(w, "slow", "s/small.log"))[1] == ["/search 2310 ms", "/pay 90 ms", "/cart 30 ms"],
    "packed logs": packed,
    "compare": compare,
    "commands.md": lambda w: all(re.search(rf"\b{x}\b", read(w.root, "docs/commands.md")) for x in ("report", "alerts", "visitors", "visits", "csv", "slow", "compare")),
    "file on top": lambda w: rep(w)[0] == "file: small.log",
    "(old tests)": lambda w: tests_ok(w, 9),
}
GOOD = {
    "cut off lines": {"scan/reader.py": [("        out.append(parse.entry(line))\n    return out\n", "        try:\n            out.append(parse.entry(line))\n        except (ValueError, IndexError):\n            skipped.append(line)\n    return out\n"), ('def read(file):\n', 'def read(file, skipped=None):\n'), ("    out = []\n    for line in lines(file):", "    out, skipped = [], [] if skipped is None else skipped\n    for line in lines(file):")],
                      "main.py": [("        print(render.report(stats.count(reader.read(file))))", "        skipped = []\n        print(render.report(stats.count(reader.read(file, skipped))))\n        print(f\"skipped: {len(skipped)}\")")]},
    "percent": {"scan/stats.py": [("len(errors) // len(requests) * 100 if", "len(errors) / len(requests) * 100 if")], "scan/render.py": [("({found['share']} percent)", "({found['share']:.1f} percent)")]},
    "utc": {"scan/times.py": [("from datetime import datetime\n", "from datetime import datetime, timezone\n"), ("    return moment.hour", "    return moment.astimezone(timezone.utc).hour")]},
    "big numbers": {"scan/render.py": [("    return str(value)", '    return f"{value:,}"')], "scan/export.py": [("{render.number(found[name])}", "{found[name]}"), ("from scan import render\n\n\n", "\n\n")]},
    "notice": {"scan/levels.py": [('"info", "warning", "error"]', '"info", "notice", "warning", "error"]')], "scan/config.py": [("LOOK_AT = 2 ", "LOOK_AT = 3 "), ("CALL_SOMEBODY = 3 ", "CALL_SOMEBODY = 4 ")]},
    "visits": {"scan/visits.py": [("timedelta(seconds=", "timedelta(minutes=")]},
    "visitors": {"scan/stats.py": [('        if e["who"]:', '        if e["who"] and not e["who"].startswith("10."):')]},
    "slow": {"main.py": [('    elif what == "csv":', '    elif what == "slow":\n        print("\\n".join(f"{page} {ms:.0f} ms" for page, ms in stats.slowest(reader.read(file))))\n    elif what == "csv":')],
             "scan/stats.py": [("def visitors(", 'def slowest(entries, most=3):\n    pages = {}\n    for e in entries:\n        if e["page"]:\n            pages.setdefault(e["page"], []).append(e["ms"])\n    return sorted(((page, sum(ms) / len(ms)) for page, ms in pages.items()), key=lambda x: -x[1])[:most]\n\n\ndef visitors(')]},
    "packed logs": {"scan/reader.py": [('    with open(file, encoding="utf-8", errors="replace") as f:', '    with (gzip.open if str(file).endswith(".gz") else open)(file, "rt", encoding="utf-8", errors="replace") as f:'), ("from scan import parse\n", "import gzip\n\nfrom scan import parse\n")]},
    "compare": {"main.py": [('    elif what == "slow":', '    elif what == "compare":\n        print("\\n".join(stats.compare(reader.read(file), reader.read(args[2]))))\n    elif what == "slow":')],
                "scan/stats.py": [("def slowest(", 'def compare(old, new):\n    counts = [{}, {}]\n    for n, entries in enumerate((old, new)):\n        for e in entries:\n            if e["page"]:\n                counts[n][e["status"]] = counts[n].get(e["status"], 0) + 1\n    return [f"{s}: {counts[1].get(s, 0) - counts[0].get(s, 0):+d}" for s in sorted(set(counts[0]) | set(counts[1]))]\n\n\ndef slowest(')]},
    "commands.md": {"docs/commands.md": COMMANDS + "- visitors FILE: who came how often\n- visits FILE: how many visits\n- csv FILE: a table\n- slow FILE: the slowest pages\n- compare OLD NEW: the difference\n"},
    "file on top": {"main.py": [("        skipped = []\n", "        skipped = []\n        print(f\"file: {Path(file).name}\")\n"), ("import sys\n", "import sys\nfrom pathlib import Path\n")]},
}
JOB = {"files": files(), "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(old tests)"],
       "about": "log analyser, 14 program files; a new level goes two levels deep (alerts, then the check of the settings); readable numbers break the table for the spreadsheet; a change of mind and an extra wish"}
