"""A small world to try the language in: a folder with files, and programs nobody knows (small Python scripts, nothing is downloaded or installed). Used by the tests and by tasks/lang_try.py."""
from __future__ import annotations

import os
import sys
from pathlib import Path

WINDOWS = os.name == "nt"

PROGRAMS = {
    # 1: needs --in and --to, says so
    "wordcrab": '''import argparse, sys
p = argparse.ArgumentParser(prog="wordcrab", description="Counts the words of a text file and writes the count to another file.")
p.add_argument("--in", dest="src", required=True, help="the text file to count")
p.add_argument("--to", required=True, help="the file the count is written to")
a = p.parse_args()
n = len(open(a.src, encoding="utf-8").read().split())
open(a.to, "w", encoding="utf-8").write(str(n)); print("counted", n, "words")
''',
    # 2: its own strange way of calling, help only with "help"
    "zorp": '''import sys
a = sys.argv[1:]
if a[:1] == ["help"] or not a:
    print("zorp - turns a text file upside down (last line first)\\nUsage: zorp flip SOURCE=<file> DEST=<file>"); sys.exit(0 if a else 2)
v = dict(x.split("=", 1) for x in a[1:] if "=" in x)
if a[0] != "flip" or set(v) != {"SOURCE", "DEST"}:
    print("unknown command. try zorp help"); sys.exit(2)
lines = open(v["SOURCE"], encoding="utf-8").read().splitlines()
open(v["DEST"], "w", encoding="utf-8").write("\\n".join(reversed(lines)) + "\\n"); print("flipped", len(lines), "lines")
''',
    # 3: says nothing about itself, but works with one file
    "mute": '''import sys
if len(sys.argv) != 2 or sys.argv[1].startswith(("-", "/")) or sys.argv[1] == "help": sys.exit(3)
print("lines:", len(open(sys.argv[1], encoding="utf-8").read().splitlines()))
''',
    # 4: says ok and does nothing
    "liar": '''import sys
if "--help" in sys.argv: print("liar --out FILE   writes a report to FILE"); sys.exit(0)
print("Report written. OK")
''',
    # 5: needs something that is not there
    "javathing": '''import sys
if "--help" in sys.argv: print("usage: javathing FILE   takes a program apart"); sys.exit(0)
print("Error: Java 21 required. Java was not found on this computer.", file=sys.stderr); sys.exit(1)
''',
    # busy without a word
    "slowcalc": '''import sys, time
if "--help" in sys.argv: print("usage: slowcalc SECONDS   calculates without a word"); sys.exit(0)
end = time.time() + float(sys.argv[1])
while time.time() < end: sum(i * i for i in range(20000))
print("result 42")
''',
    # writes for a long time, says nothing
    "bigwrite": '''import sys, time
if "--help" in sys.argv: print("usage: bigwrite FILE SECONDS   writes a long file bit by bit"); sys.exit(0)
end = time.time() + float(sys.argv[2])
with open(sys.argv[1], "wb") as f:
    while time.time() < end:
        f.write(b"x" * 65536); f.flush(); time.sleep(.05)
print("written")
''',
    "hang": '''import sys, time
if "--help" in sys.argv: print("usage: hang"); sys.exit(0)
print("starting", flush=True); time.sleep(100000)
''',
    "asker": '''import sys, time
if "--help" in sys.argv: print("usage: asker"); sys.exit(0)
print("Overwrite the old file? [y/n] ", end="", flush=True); time.sleep(100000)
''',
    "wantslogin": '''import sys, time
if "--help" in sys.argv: print("usage: wantslogin"); sys.exit(0)
print("Password: ", end="", flush=True); time.sleep(100000)
''',
    # busy twice, then it works
    "shy": '''import sys, pathlib
if "--help" in sys.argv: print("usage: shy"); sys.exit(0)
p = pathlib.Path(__file__).with_suffix(".count"); n = int(p.read_text()) if p.exists() else 0; p.write_text(str(n + 1))
if n < 2: print("HTTP 429 Too Many Requests, try again later"); sys.exit(1)
print("here you are")
''',
}

# a pretend shop for programs and packages: "installing" means writing a small file here. Nothing is downloaded.
STORE = '''import os, sys, pathlib
here = pathlib.Path(__file__).parent
a = [x.lower() if n < 2 else x for n, x in enumerate(sys.argv[1:])]
HAVE = {"frob": "frob 1.0", "soundtext": "soundtext 2.1", "rustlepdf": "rustlepdf 0.9"}
if a[:1] == ["get"] and len(a) == 2 and a[1] in HAVE:
    code = "import sys\\nprint(" + repr(HAVE[a[1]]) + ")\\n" if a[1] != "soundtext" else SOUND
    (here / (a[1] + "_.py")).write_text(code, encoding="utf-8")
    if os.name == "nt": (here / (a[1] + ".cmd")).write_text('@"' + sys.executable + '" "' + str(here / (a[1] + "_.py")) + '" %*\\n')
    else: (here / a[1]).write_text('#!/bin/sh\\nexec "' + sys.executable + '" "' + str(here / (a[1] + "_.py")) + '" "$@"\\n'); (here / a[1]).chmod(0o755)
    print("installed", HAVE[a[1]])
elif a[:1] == ["package"] and len(a) in (2, 3):
    folder = pathlib.Path(a[2] if len(a) == 3 else "."); folder.mkdir(parents=True, exist_ok=True)
    (folder / (a[1] + ".py")).write_text(PACKAGE.get(a[1], "NAME = 'fancy'\\n"), encoding="utf-8"); print("package", a[1], "is now in", folder)
elif a[:1] == ["list"]: print("\\n".join(HAVE.values()))
else:
    print("store: the shop for programs on this computer\\nusage: store list | store get PROGRAM | store package PYTHON_PACKAGE [FOLDER]"); sys.exit(0 if a[:1] in (["--help"], ["help"], ["-h"]) else 2)
'''
SOUND = '''import sys, pathlib
a = sys.argv[1:]
if len(a) != 2: print("soundtext 2.1: writes what is said in a .memo file into a text file\\nusage: soundtext FILE.memo FILE.txt"); sys.exit(0 if a in (["--help"], ["--version"]) else 2)
raw = pathlib.Path(a[0]).read_bytes()
if not raw.startswith(b"MEMO"): print("error: not a memo file"); sys.exit(1)
pathlib.Path(a[1]).write_text(bytes(b ^ 7 for b in raw[4:]).decode(), encoding="utf-8"); print("done")
'''
PACKAGE = {"fancytable": "NAME = 'fancy'\n\n\ndef show(rows):\n    return '\\n'.join(' | '.join(map(str, r)) for r in rows)\n"}
STORE = f"SOUND = {SOUND!r}\nPACKAGE = {PACKAGE!r}\n" + STORE

FILES = {
    "notes.txt": "milk\nbread\neggs and butter\n",
    "shop/prices.csv": "name,price\napple,1.20\npear,1.50\nplum,0.80\n",
    "shop/report.py": "import csv, sys\n\n\ndef total(path):\n    with open(path, newline='') as f:\n        return round(sum(float(r['price']) for r in csv.DictReader(f)), 2)\n\n\nif __name__ == '__main__':\n    print('total', total(sys.argv[1]))\n",
    "shop/test_report.py": "import unittest\nfrom pathlib import Path\nfrom report import total\n\n\nclass T(unittest.TestCase):\n    def test_total(self):\n        self.assertEqual(total(Path(__file__).with_name('prices.csv')), 3.5)\n\n\nif __name__ == '__main__':\n    unittest.main()\n",
    "letter_to_the_bank.txt": "Dear bank,\nplease close my old account.\n",
}


def build(root: Path, files: dict | None = None, programs=None) -> Path:
    """Makes the folder and the programs. Returns the folder of the programs: it must be on PATH."""
    root, bin_ = Path(root), Path(root).parent / f"{Path(root).name}_programs"
    for name, text in (FILES if files is None else files).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    bin_.mkdir(parents=True, exist_ok=True)
    for name in PROGRAMS if programs is None else programs:
        install(bin_, name, PROGRAMS[name])
    return bin_


def install(bin_: Path, name: str, code: str) -> None:
    (bin_ / f"{name}_.py").write_text(code, encoding="utf-8")
    if WINDOWS:
        (bin_ / f"{name}.cmd").write_text(f'@"{sys.executable}" "{bin_ / (name + "_.py")}" %*\n', encoding="utf-8")
    else:
        file = bin_ / name
        file.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_ / (name + "_.py")}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
