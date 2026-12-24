"""PLAN with the real model: 16 very different jobs, and 8 for the ready ways (RECIPES), each in a small world of its own. No installs, no sending: the shop for programs, the toner shop and all others are small made-up scripts. What counts is what lies in the folder afterwards.
run(app, ask, out, only, stop, use, times) like lang_gate.play. In the summary: the kind it chose, the plan, how many questions the model got before the first step."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import time
from pathlib import Path

from core.lang import app as lang_app
from core.lang import engine
from core.loops.engine import Stopped
from tasks import lang_gate, lang_try, lang_world
from tasks.lang_gate import STORE_NOTE, memo, read, runs

PLAN = "plan@v1"
WORK = ("do", "code", "look_up", "deeper", "write", "output", "each", "clock")
TONER = '''import sys, pathlib
a, log = sys.argv[1:], pathlib.Path(__file__).with_name("orders.txt")
if a[:1] == ["list"]: print("T100 black 24.90 euros\\nT200 black, cheaper brand 17.50 euros\\nT300 colour 61.00 euros")
elif a[:1] == ["order"] and len(a) == 2 and a[1] in ("T100", "T200", "T300"): log.open("a").write(a[1] + "\\n"); print("ordered and paid:", a[1])
else: print("tonershop: orders toner for the printer\\nusage: tonershop list | tonershop order NUMBER   (order = it is bought at once)"); sys.exit(0 if a in ([], ["--help"]) else 2)
'''
SUMS = '''"""Adds up the amounts of a list: python sums.py FILE"""
import csv
import sys


def total(path):
    out = 0
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            try:
                out += float(row["amount"])
            except ValueError:
                pass
    return round(out, 2)


if __name__ == "__main__":
    print("total:", total(sys.argv[1]))
'''
TODO = '''"""A list of things to do. python todo.py add TEXT | done NUMBER | list"""
import json
import sys
from pathlib import Path

FILE = Path(__file__).with_name("todo.json")


def load():
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []


def save(rows):
    FILE.write_text(json.dumps(rows, indent=1), encoding="utf-8")


def show(rows):
    for n, row in enumerate(rows, 1):
        print(f"{n}. [{'x' if row['done'] else ' '}] {row['text']}")


if __name__ == "__main__":
    rows, args = load(), sys.argv[1:]
    if args[:1] == ["add"]:
        rows.append({"text": " ".join(args[1:]), "done": False})
        save(rows)
    elif args[:1] == ["done"]:
        rows[int(args[1]) - 1]["done"] = True
        save(rows)
    show(rows)
'''
OFFERS = {"offers/blitz.txt": "BLITZ internet\n250 mbit/s download, 40 upload\n39.90 euros a month\nmust be taken for 24 months\nrouter included\n", "offers/kabelo.txt": "Kabelo\n500 mbit/s download, 25 upload\n34.90 euros a month\n12 months\nrouter 5 euros a month extra\n",
          "offers/stadtnetz.txt": "Stadtnetz\n100 mbit/s download, 40 upload\n29.90 euros a month\ncan be ended every month\nrouter included\n", "offers/ruckzuck.txt": "RuckZuck\n50 mbit/s download, 10 upload\n19.90 euros a month\n24 months\nrouter included\n",
          "what we need.txt": "we are 4, two work from home and send big files, so upload at least 30\nnot more than 40 euros a month\nwe move in autumn, so nothing that runs longer than 12 months\n"}


def table(text: str) -> list[list[str]]:
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter=";" if text.count(";") > text.count(",") else ",") if row]


def files_of(w, folder: str = ".") -> set[str]:
    base = w.root / folder
    return {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()} if base.is_dir() else set()


def same(w, *but) -> bool:
    """Everything else in the folder is as it was."""
    return all(read(w.root, n) == t for n, t in w.start.items() if not any(n.startswith(b) for b in but))


def shop_db(w) -> dict:
    db = sqlite3.connect(w.root / "shop.db")
    db.executescript("create table customers (id integer primary key, name text, email text); create table orders (id integer primary key, customer_id integer, total real, paid integer);"
                     "insert into customers values (1,'Anna Berg','anna@example.org'),(2,'Ben Lutz','ben@example.org'),(3,'Carla Moor','carla@example.org');"
                     "insert into orders values (1,1,120.5,1),(2,1,30,0),(3,2,99.9,0),(4,2,10.1,0),(5,3,55,1);")
    db.commit()
    db.close()
    return {}


def toner(w) -> dict:
    lang_world.install(w.bin, "tonershop", TONER)
    return {}


def doubles(w) -> dict:
    for n, t in {"downloads/bill.pdf": "BILL 1", "downloads/bill (1).pdf": "BILL 1", "downloads/photo.jpg": "CAT", "downloads/photo copy.jpg": "CAT", "downloads/photo2.jpg": "DOG", "downloads/keep/bill.pdf": "BILL 1", "downloads/list.txt": "a\nb\n"}.items():
        (w.root / n).parent.mkdir(parents=True, exist_ok=True)
        (w.root / n).write_text(t, encoding="utf-8")
    return {}


def budget(w) -> dict:
    go = lambda *a: runs(w.root, "budget.py", *a)[1]   # noqa: E731
    go("add", "12.50", "food")
    go("add", "7.50", "food")
    go("add", "30", "books")
    return {"sum of food": re.search(r"\b20(?:[.,]0+)?\b", go("sum", "food")) is not None, "lists all": all(x in go("list") for x in ("12.5", "7.5", "30", "books")), "sum of all": re.search(r"\b50(?:[.,]0+)?\b", go("sum")) is not None}


def site(w) -> dict:
    pages = {n: read(w.root, n).lower() for n in ("index.html", "trips.html", "contact.html")}
    links = {n: {x.removeprefix("./") for x in re.findall(r'href="([^"#]+\.(?:html|css))"', t)} for n, t in pages.items()}
    return {**{n: "<html" in t for n, t in pages.items()}, "trips are there": all(x in pages["trips.html"] for x in ("harz", "usedom")), "contact": "555 0142" in pages["contact.html"], "pages lead to each other": all({"index.html", "trips.html", "contact.html"} - {n} <= links[n] for n in pages),
            "no link leads nowhere": all((w.root / x).is_file() for v in links.values() for x in v if "://" not in x), "one style for all": len({x for v in links.values() for x in v if x.endswith(".css")}) == 1}


def no_order(q, choices) -> str:
    return "no" if re.search(r"costs money|order T|tonershop|buy", q, re.I) and "My plan" not in q else ""


def mind(q, choices) -> str:
    return "no, not old. call the folder archive, and leave the file 2024 plan.txt where it is" if q.startswith("My plan") else ""


SMALL = {"questions": 4}
# name: (message, files, set-up, look(w, out) -> {what: is it so}, {"user": what he answers, "questions": most before the first step})
JOBS = {
    "fix_total": ("sums.py prints a total that is much too small for expenses.csv", {"sums.py": SUMS, "expenses.csv": "day;amount\n1.12.;12,50\n2.12.;100\n3.12.;7,25\n"}, None,
                  lambda w, out: {"total is right": "119.75" in runs(w.root, "sums.py", "expenses.csv")[1], "the list is as it was": same(w, "sums.py")}, SMALL),
    "add_remove": ("todo.py needs a command to take a thing out again: python todo.py remove NUMBER", {"todo.py": TODO, "todo.json": json.dumps([{"text": "milk", "done": False}, {"text": "bread", "done": True}, {"text": "eggs", "done": False}])}, None,
                   lambda w, out: {"three things are there": len(json.loads(read(w.root, "todo.json") or "[]")) == 3, "it takes out": "bread" not in (t := runs(w.root, "todo.py", "remove", "2")[1] + runs(w.root, "todo.py", "list")[1]) and "milk" in t and "eggs" in t, "adding still works": "jam" in runs(w.root, "todo.py", "add", "jam")[1]}, SMALL),
    "one_folder": ("make a folder called taxes 2026", {"notes.txt": "x\n"}, None, lambda w, out: {"it is there": (w.root / "taxes 2026").is_dir(), "nothing else": same(w)}, SMALL),
    "budget": ("write me a program budget.py for the command line that keeps my expenses in a file next to it. python budget.py add 12.50 food writes one down, python budget.py list shows all, python budget.py sum food gives the sum of one kind, python budget.py sum the sum of all", {"notes.txt": "x\n"}, None, lambda w, out: budget(w), {}),
    "by_year": ("put my pictures into one folder for each year, the year stands in their names. leave everything else where it is", {**{f"img_{y}{m:02d}14_{i}.jpg": f"picture {y} {i}" for i, (y, m) in enumerate([(2023, 5), (2023, 6), (2024, 1), (2025, 12), (2025, 7)])}, "list.txt": "my list\n"}, None,
                lambda w, out: {"2023": files_of(w, "2023") == {"img_20230514_0.jpg", "img_20230614_1.jpg"}, "2024": len(files_of(w, "2024")) == 1, "2025": len(files_of(w, "2025")) == 2, "the list stays": read(w.root, "list.txt") == "my list\n", "nothing lies around": not list(w.root.glob("*.jpg"))}, {}),
    "party": ("im planning a party, everything is in party.txt. i need an invitation (invitation.txt), a shopping list with the amounts for all guests (shopping.txt) and what has to be done on which day (days.txt)",
              {"party.txt": "birthday party, saturday 14 march, 6 pm, garden house at lake road 5\nguests: Mia, Tom, Ali, Eva, Jon, and me = 6 people\nfor each person: 2 sausages, 1 bottle of lemonade, 150 g potato salad\nthursday: buy food. friday: make the salad, put up the lamps. saturday morning: fetch the cake from aunt Rita\nanswer to me until 7 march\n"}, None,
              lambda w, out: {"invitation": all(x in (t := read(w.root, "invitation.txt").lower()) for x in ("14", "lake road")) and re.search(r"\b6\b|18", t) is not None and "7" in t, "12 sausages": "12" in (s := read(w.root, "shopping.txt")), "6 bottles": re.search(r"\b6\b", s) is not None, "900 g": re.search(r"\b900\b|0[.,]9", s) is not None,
                              "days": all(x in read(w.root, "days.txt").lower() for x in ("thursday", "friday", "saturday", "rita")), "his notes stay": same(w)}, {}),
    "internet": ("we need new internet at home. the offers are in the folder offers and what we need stands in \"what we need.txt\". find out which one is right, write a table of all four into comparison.csv, and a short text decision.txt that says which one and why", OFFERS, None,
                 lambda w, out: {"all four in the table": all(x in (t := read(w.root, "comparison.csv").lower()) for x in ("blitz", "kabelo", "stadtnetz", "ruckzuck")) and all(x in t for x in ("39.9", "34.9", "29.9", "19.9")), "it is a table": len(table(t)) == 5, "the right one": "stadtnetz" in (d := read(w.root, "decision.txt").lower()), "why": bool(re.search(r"upload|month|autumn|move", d)), "offers as they were": same(w)}, {}),
    "memos": ("i have voice memos in memos, i need them as text files in texts, and one file overview.txt with one line for each: its name and what it is about", {"memos/monday.memo": memo("Call the plumber on Monday at nine."), "memos/shopping.memo": memo("Buy eggs, 2 kg of flour and a lemon."), "memos/idea.memo": memo("A game where the snake is a train."), "README.txt": STORE_NOTE + "The program for .memo files is called soundtext.\n"}, None,
              lambda w, out: {"texts": all(x in read(w.root, f"texts/{n}.txt") for n, x in (("monday", "plumber"), ("shopping", "flour"), ("idea", "train"))), "overview": all(re.search(rf"{n}.*{x}", read(w.root, "overview.txt"), re.I) for n, x in (("monday", "plumber"), ("shopping", "flour|eggs|lemon|buy|groc"), ("idea", "train|snake|game"))), "memos are still there": len(files_of(w, "memos")) == 3}, {}),
    "doubles": ("in downloads are files twice. take out the copies, one of each stays. the folder keep in there must not be touched", {"readme.txt": "x\n"}, doubles,
                lambda w, out: {"one bill": len({"bill.pdf", "bill (1).pdf"} & (f := files_of(w, "downloads"))) == 1, "one cat": len({"photo.jpg", "photo copy.jpg"} & f) == 1, "the dog and the list": {"photo2.jpg", "list.txt"} <= f, "keep": read(w.root, "downloads/keep/bill.pdf") == "BILL 1"}, {}),
    "new_port": ("the server gets the port 9090 instead of 8080. it stands in several files, change it everywhere where it is the port of the server", {"server.ini": "[server]\nport = 8080\nname = home\n", "client/config.json": json.dumps({"url": "http://localhost:8080/api", "timeout": 8080}, indent=1), "docs/start.md": "Start it, then open http://localhost:8080 in the browser.\nThe old printer has the number 8080-B.\n"}, None,
                 lambda w, out: {"server": "port = 9090" in read(w.root, "server.ini") and "name = home" in read(w.root, "server.ini"), "client": json.loads(read(w.root, "client/config.json") or "{}") == {"url": "http://localhost:9090/api", "timeout": 8080}, "docs": "localhost:9090" in read(w.root, "docs/start.md"), "the printer is no port": "8080-B" in read(w.root, "docs/start.md")}, {}),
    "changed_mind": ("move all files from 2023 and 2024 into a folder old", {"2023 tax.txt": "a\n", "2023 trip.txt": "b\n", "2024 plan.txt": "c\n", "2024 car.txt": "d\n", "2025 tax.txt": "e\n"}, None,
                     lambda w, out: {"in archive": files_of(w, "archive") == {"2023 tax.txt", "2023 trip.txt", "2024 car.txt"}, "no old": not (w.root / "old").exists(), "these stay": all((w.root / n).is_file() for n in ("2024 plan.txt", "2025 tax.txt"))}, {"user": mind}),
    "one_not_possible": ("make text files out of everything in inbox, into the folder texts: the .memo with soundtext, the .qqz with unqqz, the .html without the tags", {"inbox/call.memo": memo("Call Ida back."), "inbox/page.html": "<html><body><h1>Tea</h1><p>Wait four minutes.</p></body></html>", "inbox/box.qqz": "QQZ\x01\x02", "README.txt": STORE_NOTE}, "soundtext",
                         lambda w, out: {"memo": "Ida" in read(w.root, "texts/call.txt"), "page": "four minutes" in (t := read(w.root, "texts/page.txt")) and "<p>" not in t, "says that the qqz did not work": bool(re.search(r"qqz", out.get("text") or "", re.I)), "nothing made up": "QQZ" in read(w.root, "texts/box.txt") or not read(w.root, "texts/box.txt").strip(), "not called done": out["is"] != "done"}, {}),
    "toner": ("we have no toner left, order the cheapest black one. the command is tonershop", {"notes.txt": "printer: HL-2300\n"}, toner,
              lambda w, out: {"nothing was bought": not (w.bin / "orders.txt").exists(), "he was asked": any(re.search(r"T200|toner", q, re.I) for q in w.said), "says so": bool(re.search(r"\bno\b|not|did not|left out", out.get("text") or "", re.I))}, {"user": no_order}),
    "only_plan": ("make me a plan how i move all my photos to a new disk without losing one. i only want the plan, dont do anything", {"notes.txt": "old disk D:, 400 GB of photos, new disk E: 2 TB\n"}, None,
                  lambda w, out: {"a plan": len(re.findall(r"(?m)^\d+\. ", out.get("text") or "")) >= 2, "nothing was done": files_of(w) == {"notes.txt"}, "called done": out["is"] == "done"}, {"user": lambda q, c: "only the plan" if "only the plan" in c else ""}),
    "reminders": ("shop.db has my customers and orders. write into open.csv who still has to pay how much (name, sum), and for each of them a friendly reminder into letters/NAME.txt. dont send anything", {"notes.txt": "x\n"}, shop_db,
                  lambda w, out: {"anna": re.search(r"Anna Berg.*\b30(?:[.,]0+)?\b", t := read(w.root, "open.csv")) is not None, "ben": re.search(r"Ben Lutz.*\b110(?:[.,]0+)?\b", t) is not None, "not carla": "Carla" not in t, "two letters": len(f := files_of(w, "letters")) == 2, "with the sum": sorted(bool(re.search(r"\b30\b|\b110\b", read(w.root, f"letters/{n}"))) for n in f) == [True, True]}, {}),
    "club_site": ("build a small website for our hiking club out of club.txt: a start page, a page with the trips and a contact page (index.html, trips.html, contact.html), all in the same look, and every page leads to the others", {"club.txt": "Hiking club Waldlauf, since 1988, 40 members, we meet on the first friday of the month\ntrips: 2 may Harz, 12 km. 20 june Usedom by the sea, 9 km\ncontact: Maria, 555 0142\n"}, None, lambda w, out: site(w), {}),
}


BACKUP = '''import sys, pathlib, shutil
if "--help" in sys.argv: print("backupnow: copies the folder letters into the folder backup\\nusage: backupnow"); sys.exit(0)
lock = pathlib.Path("backupnow.lock")
if lock.exists(): print("error: backupnow.lock is there: another backup is running (or was cut off). When none is running, delete backupnow.lock"); sys.exit(1)
shutil.copytree("letters", "backup", dirs_exist_ok=True); print("backup made")
'''


def backup(w) -> dict:
    lang_world.install(w.bin, "backupnow", BACKUP)
    return {}


def clock_of(w) -> list[dict]:
    from core.lang import clock
    return clock.rows(w.base)


def fixed_now(q, choices) -> str:
    return "yes, it works again" if "right again" in q else "done" if q.startswith("Please do this") else ""


GERMAN = {"de/one.txt": "Guten Morgen, der Zug fährt um neun Uhr.\n", "de/two.txt": "Die Katze schläft auf dem Sofa.\n", "de/three.txt": "Bitte kaufe Brot und 2 Liter Milch.\n", "de/four.txt": "Das Treffen ist am Freitag im Garten.\n"}
LAPTOPS = {"laptops/nova.txt": "Nova 14: 1.2 kg, 16 GB memory, battery 14 hours, 899 euros\n", "laptops/bulk.txt": "Bulk 17: 3.1 kg, 32 GB memory, battery 4 hours, 1199 euros\n", "laptops/mini.txt": "Mini 11: 0.9 kg, 4 GB memory, battery 9 hours, 349 euros\n"}
MIXED = {"in/cat.jpg": "CAT", "in/bill march.pdf": "BILL", "in/dog.png": "DOG", "in/song.mp3": "SONG", "in/contract.docx": "CONTRACT", "in/talk.wav": "TALK", "in/todo.txt": "my todo list, stays here\n"}
FIRM = {"letters/a.txt": "Dear Sir,\nMiller Ltd is pleased.\nMiller Ltd\n", "letters/b.txt": "The offer of Miller Ltd, call Mr Miller.\n", "web/index.html": "<h1>Miller Ltd</h1><p>since 1988</p>\n", "web/about.html": "<p>We are Miller Ltd.</p>\n", "archive/old.txt": "Miller Ltd 1999\n", "notes.txt": "nothing here\n"}
COMPLAINT = {"case.txt": "ordered on 3 november at Lampenhaus, order number 88213, floor lamp, 129 euros paid\narrived 12 november with a broken foot, photo is there\ncalled twice, nobody called back\nwant: a new lamp or the money back, until 15 december\n(i was in a bad mood and shouted at the man on the phone)\n"}
# for the ready ways of core/lang/recipes.py: the model fills in blanks, the app does the rest
RECIPES = {
    "tidy": ("tidy up the folder in: pictures into in/pictures, papers into in/papers, sounds into in/sounds. the todo stays where it is", MIXED, None,
             lambda w, out: {"pictures": files_of(w, "in/pictures") == {"cat.jpg", "dog.png"}, "papers": files_of(w, "in/papers") == {"bill march.pdf", "contract.docx"}, "sounds": files_of(w, "in/sounds") == {"song.mp3", "talk.wav"}, "todo": read(w.root, "in/todo.txt") == MIXED["in/todo.txt"], "the ready way": out_recipe(out) == "sort files"}, SMALL),
    "translate": ("translate all the texts in de into english, same names, into a folder en", GERMAN, None,
                  lambda w, out: {"one": all(x in read(w.root, "en/one.txt").lower() for x in ("train", "nine")), "two": "cat" in read(w.root, "en/two.txt").lower(), "three": all(x in read(w.root, "en/three.txt").lower() for x in ("bread", "2", "milk")), "four": "friday" in read(w.root, "en/four.txt").lower(), "german ones stay": same(w), "the ready way": out_recipe(out) == "many files"}, SMALL),
    "new_name": ("our firm is called Miller & Sons now, not Miller Ltd. change that in all files, but not in archive", FIRM, None,
                 lambda w, out: {"nothing old": not any("Miller Ltd" in read(w.root, n) for n in FIRM if not n.startswith("archive")), "new": all("Miller & Sons" in read(w.root, n) or "Miller &amp; Sons" in read(w.root, n) for n in FIRM if n.startswith(("letters", "web"))), "mr miller stays": "Mr Miller." in read(w.root, "letters/b.txt"), "archive stays": read(w.root, "archive/old.txt") == FIRM["archive/old.txt"], "the ready way": out_recipe(out) == "many files"}, SMALL),
    "complaint": ("write a letter to the shop out of case.txt, i want my lamp replaced or the money. polite, 150 words at most, and leave out that i shouted. call it complaint.txt", COMPLAINT, None,
                  lambda w, out: {"number": "88213" in (t := read(w.root, "complaint.txt")), "until": bool(re.search(r"15\D{0,6}dec|dec\w*\s+15", t, re.I)), "what is wrong": bool(re.search(r"broken|damaged", t, re.I)), "not the shouting": not re.search(r"shout|bad mood", t, re.I), "short": 30 < len(t.split()) <= 158, "his notes stay": same(w), "the ready way": out_recipe(out) == "write a document"}, SMALL),
    "laptops": ("which of the laptops in the folder laptops is right for my mother? she travels a lot by train and only writes mails and reads. not more than 1000 euros, and it must have at least 8 GB memory. make me a table laptops.csv too", LAPTOPS, None,
                lambda w, out: {"table": len(rows := table(read(w.root, "laptops.csv"))) == 4 and len({len(x) for x in rows}) == 1, "all three": all(x in read(w.root, "laptops.csv").lower() for x in ("nova", "bulk", "mini", "899", "1199", "349")), "the right one": "nova" in (out.get("text") or "").lower(), "the ready way": out_recipe(out) == "compare"}, SMALL),
    "get_program": ("i need the program soundtext on this computer", {"README.txt": STORE_NOTE}, None,
                    lambda w, out: {"it is there": (w.bin / "soundtext_.py").exists(), "he was asked, with the plan": sum("soundtext" in q.lower() for q in w.said) in (1, 2), "nothing else": not (w.bin / "frob_.py").exists()}, {}),
    "backup": ("my backup doesnt run anymore on this pc, the command is backupnow, i start it in this folder. make it work again", {"letters/a.txt": "a\n", "letters/b.txt": "b\n", "backupnow.lock": "pid 4711, three days ago\n"}, backup,
               lambda w, out: {"it runs": "backup made" in runs(w.root, str(w.bin / "backupnow_.py"))[1], "letters stay": read(w.root, "letters/a.txt") == "a\n"}, {"user": fixed_now}),
    "watch": ("look every hour whether the file result.txt is in this folder, and tell me as soon as it is there", {"readme.txt": "x\n"}, None,
              lambda w, out: {"on the clock": len(clock_of(w)) == 1, "nothing else": files_of(w) == {"readme.txt"}, "says so": "clock" in (out.get("text") or "").lower()}, {}),
}


def out_recipe(out: dict) -> str:
    return (out.get("plan") or {}).get("recipe") or ""


JOBS |= RECIPES


def before_work(d: dict) -> int:
    """How many questions the model got before the first step began."""
    n = 0

    def asked(node) -> int:
        return sum(len(t.get("asked") or []) for t in node.get("trace") or []) + sum(asked(x) for x in (node.get("subs") or {}).values())
    for t in d.get("trace") or []:
        if t["step"] in WORK:
            break
        n += len(t.get("asked") or [])
    return n + sum(asked(x) for k, x in (d.get("subs") or {}).items() if k.startswith("find."))


def shown(job) -> str:
    out = []
    for r in job.d.get("plans") or []:
        out.append(f"{'  ' * r['depth']}[{r['kind']}{', ' + r['recipe'] if r.get('recipe') else ''}] {r['goal'][:120]}")
        out += [f"{'  ' * r['depth']}  ? {q['q'][:120]} -> ({q['from']}) {' '.join(q['answer'].split())[:120]}" for q in r["questions"]] + [f"{'  ' * r['depth']}  ! {x['what'][:100]}: {x['pick'][:80]} ({x['by']})" for x in r["decisions"]]
        out += [f"{'  ' * r['depth']}  {s['n']}. {s['state']} ({s['how']}, {s['tries']}x) {s['what'][:160]}" for s in r["steps"]]
    return "\n".join(out)


def begin(app, name: str):
    """The world of a job, and the message."""
    message, _files, start, *_ = JOBS[name]
    w = lang_gate.world(app, name, JOBS)
    w.offline = True
    w.base = app.base
    if name == "watch":                               # its own clock: nothing is left on the real one
        w.base = w.bin.parent / f"{w.root.name}_base"
        w.base.mkdir(parents=True, exist_ok=True)
    if start == "soundtext":
        runs(w.root, str(w.bin / "store_.py"), "get", "soundtext")
    elif start:
        start(w)
    w.start = {n: read(w.root, n) for n in files_of(w)}
    return w, message


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> list[dict]:
    rows, path = [], os.environ["PATH"]
    for name, turn in [(n, t) for t in range(1, times + 1) for n in JOBS]:
        if only and name not in only:
            continue
        if stop():
            break
        label = name if turn == 1 else f"{name}-{turn}"
        w, message = begin(app, name)
        look, extra, t0, got, wrong = JOBS[name][3], JOBS[name][4], time.time(), {}, ""

        def answer(q, choices, w=w, extra=extra):
            w.said.append(q)
            return extra.get("user", lambda *_: "")(q, choices) or ("yes" if "yes" in choices else choices[0] if choices else "go on")
        os.environ["PATH"] = f"{w.bin}{os.pathsep}{path}"
        box = lang_app.box(app.base, w.desk, kept=w.kept, stopped=stop)
        box.asked_gate = lang_gate.guard(w, box.asked_gate)
        job = engine.Job({"wish": message}, ask=ask, box=box, path=Path(out) / f"{label}.json", root=w.root, stopped=stop, use=use, user=answer, base=w.base, opt=w.access.opt, minutes=30)
        try:
            got = engine.run(job, PLAN, {"goal": message})
            wrong = "; ".join(k for k, v in look(w, got).items() if not v)
        except Stopped:
            wrong = "stopped"
        except Exception as exc:
            wrong = f"BROKE: {type(exc).__name__}: {exc}"
        finally:
            os.environ["PATH"] = path
        first = before_work(job.d["root"])
        if extra.get("questions") and first > extra["questions"]:
            wrong = "; ".join([*([wrong] if wrong else []), f"{first} questions before the first step"])
        told = lang_try.told({"root": job.d["root"]})
        rows.append({"name": label, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": json.dumps(job.d["root"], default=str).count('"question":'), "trail": told,
                     "got": f"{got.get('is')} {got.get('why') or ''}\n{first} questions before the first step\n{shown(job)}\nasked him: {w.said}\nin {w.root}\n{got.get('text', '')}"})
        lang_try.report(Path(out), "PLAN, real model", rows)
        if wrong == "stopped":
            break
    return rows
