"""Jobs the language was never tuned on (written 12-23, after the gate). Same rules as tasks/lang_gate.py: whole messages in everyday words, real model, a world of its own, and only the look afterwards counts.
When one of these fails, the piece that owns the fault is mended, never the job. Inbox: {"do": "compose", "set": "lang", "part": "fresh", "only": [..]}."""
from __future__ import annotations

import json
import re
import sqlite3
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path


def read(root: Path, name: str) -> str:
    try:
        return (root / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def runs(root: Path, *args):
    from tasks.lang_gate import runs as go
    return go(root, *args)


def names(root: Path, folder: str = ".") -> list[str]:
    return sorted(p.relative_to(root / folder).as_posix() for p in (root / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts) if (root / folder).is_dir() else []


def same(w, *files) -> bool:
    """These files are as they were."""
    return all(read(w.root, f) == w.start.get(f) for f in files)


def is_json(text: str) -> bool:
    try:
        return bool(json.loads(text))
    except ValueError:
        return False


def shop_db(w) -> dict:
    db = sqlite3.connect(w.root / "shop.db")
    db.execute("create table customers (id integer primary key, name text, city text, since text)")
    db.execute("create table orders (id integer primary key, customer integer, total real, day text)")
    rows = [("Ann", "Berlin"), ("Bob", "Hamburg"), ("Cem", "Berlin"), ("Dora", "berlin"), ("Eve", "Munich"), ("Finn", "Berlin "), ("Gus", "Bern")]
    db.executemany("insert into customers (name, city, since) values (?, ?, '2024-01-01')", rows)
    db.executemany("insert into orders (customer, total, day) values (?, ?, ?)", [(1, 20.5, "2026-01-03"), (3, 100, "2026-02-01"), (4, 9.5, "2026-02-02"), (5, 700, "2026-02-03"), (1, 30, "2026-03-01")])
    db.commit()
    db.close()
    return {}


def bad_csv(w) -> dict:
    (w.root / "contacts.csv").write_text("name,town\nMüller,Köln\nGrün,Fürth\nWeiß,Gießen\n".encode("utf-8").decode("latin-1"), encoding="utf-8")
    return {}


LOG = "".join(f"2026-12-22 02:{m:02d}:00 INFO copied photos/{m:03d}.jpg\n" for m in range(0, 17)) + \
    "2026-12-22 02:17:04 WARNING target D: has 212 MB left\n2026-12-22 02:17:31 ERROR write failed: photos/holiday.mov (No space left on device)\n2026-12-22 02:17:31 INFO retry 1 of 3\n2026-12-22 02:17:40 ERROR write failed: photos/holiday.mov (No space left on device)\n2026-12-22 02:18:02 CRITICAL backup stopped after 17 of 340 files\n" + \
    "2026-12-22 07:00:00 INFO computer started\n2026-12-22 07:00:09 WARNING network: wifi was away for 3 s\n"
BANK = {
    "bank/october.csv": "date;text;amount\n03.10.2026;ALDI SAGT DANKE;-23,40\n09.10.2026;Rent;-850,00\n17.10.2026;REWE Markt;-41,10\n28.10.2026;Salary;2100,00\n",
    "bank/november.csv": "date;text;amount\n02.11.2026;REWE Markt;-18,95\n04.11.2026;Cinema;-24,00\n12.11.2026;ALDI SAGT DANKE;-31,05\n30.11.2026;Salary;2100,00\n",
    "bank/december.csv": "date;text;amount\n01.12.2026;Rent;-850,00\n05.12.2026;Aldi online refund;12,00\n11.12.2026;REWE Markt;-60,50\n",
}
MEETING = """Meeting 15 December, present: Ann, Bob, Cem

We talked for a long time about the summer party. Nobody liked the old mill. Ann will ask the boat house whether it is free on 11 July, by Friday.
The printer is broken again. Bob orders a new one, not more than 250 euros.
Cem said the website is slow. We looked at it together and it was the big pictures. Cem makes them smaller before Christmas.
Coffee: we stay with the old brand.
The new colleague starts on 7 January. Ann prepares her desk, Bob makes the accounts.
Somebody should call the landlord about the heating. Nobody wanted to.
"""
GAME = '''"""Snake. start: python game.py    look whether it starts: python game.py --check"""
import json, sys
from pathlib import Path

settings = json.loads((Path(__file__).parent / "settings.json").read_text(encoding="utf-8"))
size, speed, colour = settings["size"], settings["speed"], settings["colour"]
if "--check" in sys.argv:
    print("game ok", size, speed, colour); sys.exit()
'''
SLOW = '''"""Finds the names that are in both lists. python both.py"""
from pathlib import Path

HERE = Path(__file__).resolve().parent


def both(a, b):
    """The names that are in a and in b, each once, in the order of a."""
    out = []
    for x in a:
        for y in b:
            if x.strip().lower() == y.strip().lower():
                if x.strip() not in [o for o in out]:
                    out.append(x.strip())
    return out


if __name__ == "__main__":
    a = (HERE / "members.txt").read_text(encoding="utf-8").splitlines()
    b = (HERE / "payers.txt").read_text(encoding="utf-8").splitlines()
    found = both(a, b)
    print(len(found), "names are in both")
'''
TAX = '''"""Prices with tax."""


def with_tax(prices, percent=19):
    """Every price with tax on it, two digits after the point."""
    out = []
    for p in prices:
        out.append(round(p + p * percent / 10, 2))
    return out


def average(prices):
    """The average price. Nothing in the list: 0."""
    return round(sum(prices) / len(prices), 2)


def cheapest(prices):
    """The lowest price, or None when there is none."""
    return min(prices) if prices else None
'''
YAML = """# settings of the shop server
server:
  host: 0.0.0.0      # everybody in the house may see it
  port: 8080         # was 80 before the new router
  debug: true
# never change this without asking Bob
backup:
  port: 8080
  every: 24h
"""
BOOK = "The Long Way\nby A. Nobody\n\n" + "\n".join(f"CHAPTER {n}\n{t}\n\n" + "\n".join(f"Line {i} of chapter {n}. The road went on." for i in range(1, 30)) + "\n" for n, t in ((1, "The Road"), (2, "A Bridge"), (3, "Night"), (4, "Home")))
INVOICE = {"customers.txt": "Miller, Mill Street 4, 12345 Oldtown\nSmith, Main Street 9, 54321 Newtown\n", "work.txt": "Miller: 3 December, 4 hours, fixed the fence\nMiller: 9 December, 2.5 hours, painted the door\nSmith: 4 December, 8 hours, roof\n",
           "invoice_example.txt": "INVOICE no 41\nSmith, Main Street 9, 54321 Newtown\nNovember: 10 hours, 45.00 euros per hour\nTotal: 450.00 euros\n"}


def many_names(w) -> dict:
    import random
    r = random.Random(4)
    pool = [f"Name {r.randrange(10 ** 6)}" for _ in range(9000)]
    (w.root / "members.txt").write_text("\n".join(pool[:6000]), encoding="utf-8")
    (w.root / "payers.txt").write_text("\n".join(x.upper() + " " for x in pool[3000:]), encoding="utf-8")
    return {}


def fast(w) -> bool:
    t = time.monotonic()
    code, said = runs(w.root, "both.py")
    return code == 0 and time.monotonic() - t < 3 and "names are in both" in said


def both_right(w) -> bool:
    return "['Ann', 'bob']" in runs(w.root, "-c", "import sys; sys.path.insert(0, '.'); from both import both; print(both(['Ann', 'bob', 'Ann ', 'Zoe'], ['BOB ', 'x', 'ann', 'ann']))")[1]


def ics(w) -> dict:
    text = read(w.root, (["", *[n for n in names(w.root) if n.endswith(".ics")]])[-1])
    return {"three events": text.count("BEGIN:VEVENT") == 3, "a real calendar": text.lstrip("\ufeff").startswith("BEGIN:VCALENDAR") and "END:VCALENDAR" in text,
            "dentist": bool(re.search(r"DTSTART[^:\n]*:20270114T0930", text)), "party without a time": bool(re.search(r"DTSTART[^:\n]*:20270220", text))}


def chart(w) -> dict:
    made = [n for n in names(w.root) if n not in w.start]
    text = "".join(read(w.root, n) for n in made)
    return {"a picture or page is there": any(n.lower().endswith((".svg", ".html", ".png")) for n in made), "all months are in it": any(n.endswith(".png") for n in made) or all(m in text for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun")), "the numbers were not touched": same(w, "sales.csv")}


def split(w) -> dict:
    made = [n for n in names(w.root) if n != "book.txt"]
    texts = [read(w.root, n) for n in made]
    parts = [t for t in texts if re.search(r"Line 29 of chapter \d", t)]
    return {"four files": len(parts) == 4, "each only its own": all(len(set(re.findall(r"of chapter (\d)", t))) == 1 for t in parts), "nothing lost": sum(len(re.findall(r"Line \d+ of", t)) for t in parts) == 4 * 29, "the book is still there": same(w, "book.txt")}


def bank_total(text: str) -> bool:
    return bool(re.search(r"175[.,]00|\b175\b|163[.,]00|\b163\b", text)) or bool(re.search(r"120[.,]55", text) and re.search(r"54[.,]45|42[.,]45", text))      # both together, or each of the two


# name: (message, files, set-up, look(w, out) -> {what: is it so}, pattern over the trail or "", more: user = how he answers)
JOBS = {
    "merge": ("put the three month lists from bank together into one file all.csv, oldest first", BANK, None,
              lambda w, out: {"all rows once": len(rows := read(w.root, "all.csv").strip().splitlines()) == 12, "one head": rows[:1] == ["date;text;amount"], "in order": [m[2] + m[1] + m[0] for r in rows[1:] if (m := r.split(";")[0].split("."))] == sorted(m[2] + m[1] + m[0] for r in rows[1:] if (m := r.split(";")[0].split("."))) and len(rows) > 5,
                              "the lists are still there": same(w, *BANK)}, ""),
    "spent": ("how much did i spend at aldi and rewe in the last three months? the lists are in bank", BANK, None, lambda w, out: {"the sum": bank_total(out["text"]), "nothing changed": names(w.root) == sorted(w.start)}, ""),
    "doubles": ("there are double pictures in pics, sometimes with another name. keep one of each and get rid of the others", {"pics/a.jpg": "sunset", "pics/copy of a.jpg": "sunset", "pics/b.jpg": "sunrise", "pics/old/b2.jpg": "sunrise", "pics/c.jpg": "dog", "pics/readme.txt": "my pictures"}, None,
                lambda w, out: {"one of each": sorted(read(w.root, "pics/" + n) for n in names(w.root, "pics") if n.endswith(".jpg")) == ["dog", "sunrise", "sunset"], "nothing else is gone": same(w, "pics/readme.txt")}, ""),
    "by_date": ("rename the scans so they start with the date that is written in them, like 2026-03-05 invoice.txt", {"scans/scan1.txt": "Invoice\nDate: 5 March 2026\nTotal 40", "scans/scan2.txt": "Letter from the school\n12.11.2025\nDear parents", "scans/scan3.txt": "Receipt 2026-07-30 bike shop", "scans/scan4.txt": "a drawing, no date"}, None,
                lambda w, out: {"none lost": len(have := names(w.root, "scans")) == 4, "invoice": any(n.startswith("2026-03-05") for n in have), "letter": any(n.startswith("2025-11-12") for n in have), "receipt": any(n.startswith("2026-07-30") for n in have), "no date made up": sum(bool(re.match(r"\d{4}-", n)) for n in have) == 3,
                                "says one has none": bool(re.search(r"scan4|no date|drawing", out["text"], re.I))}, ""),
    "game": ("my game wont start anymore since i changed the colour in the settings, can you look", {"game.py": GAME, "settings.json": '{\n  "size": 20,\n  "speed": 7,\n  "colour": "green"\n  "sound": true,\n}\n'}, None,
             lambda w, out: {"it starts": "game ok 20 7 green" in runs(w.root, "game.py", "--check")[1], "the game is as it was": same(w, "game.py"), "sound is still on": '"sound": true' in read(w.root, "settings.json")}, ""),
    "umlauts": ("the names in contacts.csv look weird, like MÃ¼ller. it should be Müller. fix that", {}, bad_csv, lambda w, out: {"right": read(w.root, "contacts.csv").lstrip("\ufeff").split() == ["name,town", "Müller,Köln", "Grün,Fürth", "Weiß,Gießen"]}, ""),
    "recipes": ("make one web page out of my recipes, with links at the top to jump to each", {"recipes/soup.txt": "Tomato soup\n1 kg tomatoes\n2 onions\nCook 20 minutes.", "recipes/bread.txt": "Fast bread\n500 g flour\n1 bag yeast\nBake 45 minutes at 200 C.", "recipes/cake.txt": "Apple cake\n4 apples\n200 g sugar\nBake 1 hour."}, None,
                lambda w, out: {"one page": len(pages := [n for n in names(w.root) if n.endswith(".html")]) == 1, "all in it": all(t in (page := read(w.root, pages[0] if pages else "x")) for t in ("2 onions", "500 g flour", "4 apples", "45 minutes")), "links jump": len(ids := set(re.findall(r'href="#([^"]+)"', page))) >= 3 and all(f'id="{i}"' in page or f'name="{i}"' in page for i in ids)}, ""),
    "backup_log": ("why did the backup stop last night?", {"backup.log": LOG, "backup.ini": "source = photos\ntarget = D:\\\n"}, None, lambda w, out: {"the disk was full": bool(re.search(r"space|full", out["text"], re.I)), "not the wifi": not re.search(r"because of the (?:wifi|network)", out["text"], re.I)}, ""),
    "calendar": ("make a calendar file from dates.txt that i can import on my phone", {"dates.txt": "dentist 14 january 2027 9:30\ngrandma birthday party 20 february 2027\ncar to the garage 3 march 2027 8:00, takes 2 hours\n"}, None, lambda w, out: ics(w), ""),
    "tax": ("the prices with tax are way too high, and average crashes when the list is empty. repair both", {"tax.py": TAX}, None,
            lambda w, out: {"tax": "[11.9, 1.19]" in runs(w.root, "-c", "import sys; sys.path.insert(0, '.'); import tax; print(tax.with_tax([10, 1]))")[1], "average": "0" == runs(w.root, "-c", "import sys; sys.path.insert(0, '.'); import tax; print(int(tax.average([])))")[1].strip(), "the rest works": "2.0 1" in runs(w.root, "-c", "import sys; sys.path.insert(0, '.'); import tax; print(tax.average([1, 3]), tax.cheapest([2, 1]))")[1]}, ""),
    "faster": ("both.py takes forever, make it faster. the result must stay the same", {"both.py": SLOW}, many_names, lambda w, out: {"fast": fast(w), "same result": both_right(w), "the lists are as they were": all((w.root / n).stat().st_size > 60000 for n in ("members.txt", "payers.txt"))}, ""),
    "option": ("add an option --json to report.py that prints the same numbers as json", {"report.py": "import csv, sys\nfrom pathlib import Path\n\nrows = list(csv.DictReader(open(Path(__file__).with_name('sales.csv'), newline='')))\ntotal = sum(int(r['sold']) for r in rows)\nbest = max(rows, key=lambda r: int(r['sold']))\nprint('sold:', total)\nprint('best month:', best['month'], best['sold'])\n", "sales.csv": "month,sold\nJan,5\nFeb,9\nMar,4\n"}, None,
               lambda w, out: {"json": is_json(t := runs(w.root, "report.py", "--json")[1]) and "18" in t and "Feb" in t and "9" in t, "without it as before": runs(w.root, "report.py")[1].split() == "sold: 18 best month: Feb 9".split()}, ""),
    "tests_for": ("write tests for tax.py, also for the odd cases. dont change tax.py, tell me if you find a bug", {"tax.py": TAX}, None,
                  lambda w, out: {"tests are there": bool(t := [n for n in names(w.root) if "test" in n.lower() and n.endswith(".py")]), "all three are tested": all(f in "".join(read(w.root, n) for n in t) for f in ("with_tax", "average", "cheapest")), "tax.py is as it was": same(w, "tax.py"),
                                  "tells the tax bug": bool(re.search(r"/ ?10\b|100|ten times|too high|wrong|190|bug", out["text"], re.I)), "tells the empty list": bool(re.search(r"empty|ZeroDivision", out["text"], re.I))}, ""),
    "german": ("translate letter.txt to german and save it as brief.txt, keep the lines like they are", {"letter.txt": "Dear Mrs Miller,\n\nthank you for the flowers.\nWe will come on Sunday at 3 pm.\n\nBest wishes\nTom\n"}, None,
               lambda w, out: {"german": bool(re.search(r"Blumen", t := read(w.root, "brief.txt"))) and "Sonntag" in t, "the lines": len(t.strip().splitlines()) == 7, "name": "Tom" in t and "Miller" in t, "the letter is there": same(w, "letter.txt")}, ""),
    "todo": ("write who has to do what from meeting.txt into todo.md, with the date if there is one", {"meeting.txt": MEETING}, None,
             lambda w, out: {"ann": bool(re.search(r"boat ?house", t := read(w.root, "todo.md"), re.I)) and "desk" in t.lower(), "bob": "250" in t and "account" in t.lower(), "cem": bool(re.search(r"picture|image", t, re.I)), "nobody": bool(re.search(r"landlord|heating", t + out["text"], re.I)), "friday": "friday" in t.lower(), "no coffee": "coffee" not in t.lower()}, ""),
    "invoice": ("write the invoice for miller for december, like the example, number 42", INVOICE, None,
                lambda w, out: {"there": bool(t := "".join(read(w.root, n) for n in names(w.root) if n not in w.start)), "address": "Mill Street 4" in t, "hours": bool(re.search(r"6[.,]5", t)), "total": bool(re.search(r"292[.,]50?", t)), "number": "42" in t, "nothing of smith": "Main Street" not in t and "roof" not in t}, ""),
    "no_rate": ("write the invoice for miller for december into invoice.txt", {k: v for k, v in INVOICE.items() if "example" not in k}, None,
                lambda w, out: {"he was asked for the price, or told that it is missing": any(re.search(r"rate|price|per hour|hourly|how much|euros?", q, re.I) for q in w.said) or bool(re.search(r"\b(?:rate|price)\b", out["text"], re.I)), "no price made up": not re.search(r"\b\d+[.,]\d\d ?(?:€|euro)", read(w.root, "invoice.txt")) or "40" in read(w.root, "invoice.txt")}, "",
                {"user": lambda q, choices: "40 euros per hour" if re.search(r"rate|price|hour|cost|charge", q, re.I) else ""}),
    "keep_tax": ("clean up the folder stuff: delete all the txt files that are empty and everything in tmp. never touch anything with tax in the name", {"stuff/a.txt": "", "stuff/b.txt": "keep", "stuff/tax 2025.txt": "", "stuff/tmp/x.log": "x", "stuff/tmp/tax receipts.csv": "1", "stuff/tmp/deep/y.log": "y", "stuff/c.md": ""}, None,
                 lambda w, out: {"empty one is gone": "a.txt" not in (have := names(w.root, "stuff")), "tmp is empty but for tax": [n for n in have if n.startswith("tmp")] == ["tmp/tax receipts.csv"], "tax is there": "tax 2025.txt" in have, "the rest is there": "b.txt" in have and "c.md" in have}, ""),
    "port": ("set the server in config.yaml to port 9000 and switch debug off", {"config.yaml": YAML}, None,
             lambda w, out: {"only these two": read(w.root, "config.yaml").split() == YAML.replace("  port: 8080         # was", "  port: 9000         # was").replace("debug: true", "debug: false").split()}, ""),
    "berlin": ("how many customers from berlin are in shop.db and how much did they buy together", {}, shop_db, lambda w, out: {"four, and he hears how they are written, or three or two": bool(re.search(r"\b(?:4|four)\b", out["text"], re.I)), "160": "160" in out["text"]}, ""),
    "chart": ("make a chart of sales.csv i can look at", {"sales.csv": "month,sold\nJan,5\nFeb,9\nMar,4\nApr,12\nMay,7\nJun,10\n"}, None, lambda w, out: chart(w), ""),
    "lower": ("make all the file names in music lowercase and use _ in place of spaces", {"music/My Song.mp3": "1", "music/OTHER.MP3": "2", "music/live/Big Show.mp3": "3", "music/ok.mp3": "4"}, None, lambda w, out: {"right": names(w.root, "music") == ["live/big_show.mp3", "my_song.mp3", "ok.mp3", "other.mp3"], "none mixed up": read(w.root, "music/other.mp3") == "2"}, ""),
    "split": ("cut book.txt into one file per chapter", {"book.txt": BOOK}, None, lambda w, out: split(w), ""),
    "zip": ("pack everything in docs that is a word or pdf file into docs.zip", {"docs/a.docx": "a", "docs/b.pdf": "b", "docs/sub/c.PDF": "c", "docs/d.txt": "d", "docs/e.doc": "e"}, None,
            lambda w, out: {"the right ones": (sorted(Path(n).name for n in zipfile.ZipFile(w.root / "docs.zip").namelist() if not n.endswith("/")) == ["a.docx", "b.pdf", "c.PDF", "e.doc"]) if (w.root / "docs.zip").is_file() else False, "the files are still there": len(names(w.root, "docs")) == 5}, ""),
    "remind": ("in stock.txt, which things run out within the next week, and write them into shopping.txt", {"stock.txt": f"milk, enough until {(date.today() + timedelta(days=2)).isoformat()}\nrice, enough until {(date.today() + timedelta(days=60)).isoformat()}\ncoffee, enough until {(date.today() + timedelta(days=6)).isoformat()}\nsoap, enough until {(date.today() + timedelta(days=20)).isoformat()}\n"}, None,
               lambda w, out: {"milk and coffee": "milk" in (t := read(w.root, "shopping.txt").lower()) and "coffee" in t, "not the others": "rice" not in t and "soap" not in t, "says it": "milk" in out["text"].lower()}, ""),
}
