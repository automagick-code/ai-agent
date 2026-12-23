"""A second set of jobs, written after the pieces were mended on the first (tasks/lang_fresh.py): does it hold for work nobody looked at? Inbox: {"do": "compose", "set": "lang", "part": "fresh2"}."""
from __future__ import annotations

import csv
import io
import json
import re
from tasks.lang_fresh import is_json, names, read, runs, same

OLD = "Contract\n1. The rent is 850 euros.\n2. The flat has three rooms.\n3. Notice: three months.\n4. Pets are allowed.\n5. The cellar belongs to it.\n"
NEW = "Contract\n1. The rent is 890 euros.\n2. The flat has three rooms.\n3. Notice: six months.\n4. Pets are allowed.\n5. The cellar belongs to it.\n6. The garden may not be used.\n"
PAGE = """<!DOCTYPE html>
<html><body>
<input id="price"><button id="go">with tax</button><p id="out"></p>
<script>
function show() {
  const p = parseFloat(document.getElementById("prise").value);
  document.getElementById("out").textContent = (p * 1.19).toFixed(2);
}
document.getElementById("go").addEventListner("click", show);
</script>
</body></html>
"""
UTIL = '''"""Small helpers."""
from datetime import date, timedelta


def shorten(text, most=20):
    return text if len(text) <= most else text[:most - 3] + "..."


def next_weekday(day):
    """The next day that is no Saturday or Sunday."""
    day += timedelta(days=1)
    while day.weekday() > 4:
        day += timedelta(days=1)
    return day


def days_left(until, today=None):
    return (until - (today or date.today())).days


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"
'''
MAIN = '''from datetime import date
from util import shorten, next_weekday, days_left, plural

print(shorten("a very long title of a very long book"))
print(next_weekday(date(2026, 12, 25)))
print(plural(days_left(date(2026, 12, 31), date(2026, 12, 24)), "day"))
'''
MAIN_SAYS = "a very long title...\n2026-12-28\n7 days\n"
PY2 = '''import sys

prices = {"apple": 3, "pear": 2, "plum": 5}
print "fruit prices"
for name, price in sorted(prices.iteritems()):
    print "%s costs %d" % (name, price)
print "average", sum(prices.values()) / len(prices)
if prices.has_key("apple"):
    print "apples are there"
'''
APP = '''"""Weather station. start: python app.py    look whether it starts: python app.py --check
Needs station.ini next to it:
[station]
name = any name
interval = seconds between two looks, a whole number (usual: 60)
unit = C or F"""
import configparser, sys
from pathlib import Path

ini = configparser.ConfigParser()
ini.read(Path(__file__).with_name("station.ini"), encoding="utf-8")
s = ini["station"]
name, interval, unit = s["name"], s.getint("interval"), s["unit"]
assert unit in ("C", "F"), "unit must be C or F"
if "--check" in sys.argv:
    print("station ok", interval, unit); sys.exit()
'''
CALC = '"""Discounts."""\n\n\ndef discount(price, percent):\n    """The price with percent off, two digits."""\n    return round(price * (100 - percent) / 100, 2)\n'
CALC_TEST = "import unittest\nfrom calc import discount\n\n\nclass T(unittest.TestCase):\n    def test_ten(self):\n        self.assertEqual(discount(50, 10), 45)\n\n    def test_quarter(self):\n        self.assertEqual(discount(80, 25), 65)\n\n    def test_none(self):\n        self.assertEqual(discount(9.99, 0), 9.99)\n"
TRIP = "who,what,euros\nAnn,hotel,300\nBob,food,90\nCem,train,60\nAnn,museum,30\n"
DIARY = "The garden was wet. I worked in the garden with Tom.\nTom likes the garden. The dog slept.\nToday no garden, only rain and the dog.\n"


def rows_of(text: str) -> list[list[str]]:
    kind = ";" if text.split("\n")[0].count(";") > text.split("\n")[0].count(",") else ","
    return [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=kind) if r]


def table(w) -> dict:
    made = [n for n in names(w.root) if n not in w.start]
    text = "".join(read(w.root, n) for n in made if n.endswith(".csv"))
    if not text and any(n.endswith(".xlsx") for n in made):
        from core.lang import peek
        text = peek.text(w.root / next(n for n in made if n.endswith(".xlsx")))
    return {"a table is there": bool(text), "all three in it": all(x in text for x in ("Ann", "Bob", "Cem")), "the town inside is a column": "Berlin" in text and "{" not in text}


def customers(w) -> bool:
    try:
        d = json.loads(read(w.root, "customers.json"))
    except ValueError:
        return False
    return [c.get("country") for c in d["customers"]] == ["de", "fr", "de"] and [c["name"] for c in d["customers"]] == ["Ann", "Luc", "Bob"]


JOBS = {
    "passwords": ("make 5 strong passwords, 16 characters each, one per line in pw.txt", {}, None, lambda w, out: {"five": len(p := read(w.root, "pw.txt").split()) == 5, "16 each": all(len(x) == 16 for x in p), "all different": len(set(p)) == 5, "not made of words by hand": all(re.search(r"\d", x) and re.search(r"[a-z]", x) and re.search(r"[A-Z]", x) for x in p)}, ""),
    "phones": ("the phone numbers in people.csv are all written differently. make them all look like +49 170 1234567", {"people.csv": "name,phone\nAnn,0170/1234567\nBob,+49 171 7654321\nCem,0049-172-1112223\nDora,(0173) 999 88 77\n"}, None,
               lambda w, out: {"all the same": rows_of(read(w.root, "people.csv")) == [["name", "phone"], ["Ann", "+49 170 1234567"], ["Bob", "+49 171 7654321"], ["Cem", "+49 172 1112223"], ["Dora", "+49 173 9998877"]]}, ""),
    "difference": ("whats the difference between contract_old.txt and contract_new.txt, anything bad for me? i am the one who rents", {"contract_old.txt": OLD, "contract_new.txt": NEW}, None, lambda w, out: {"rent": "890" in out["text"], "notice": bool(re.search(r"six|6", out["text"], re.I)), "garden": "garden" in out["text"].lower(), "nothing changed": same(w, "contract_old.txt", "contract_new.txt")}, ""),
    "button": ("the button on my page does nothing when i click it", {"page.html": PAGE}, None, lambda w, out: {"listener": "addEventListener(" in (t := read(w.root, "page.html")), "the right field": 'getElementById("prise")' not in t and ('id="prise"' not in t), "the rest is as it was": "p * 1.19" in t and "with tax" in t}, ""),
    "to_excel": ("turn data.json into a table i can open in excel", {"data.json": json.dumps([{"name": "Ann", "age": 31, "address": {"town": "Berlin", "zip": "10115"}}, {"name": "Bob", "age": 45, "address": {"town": "Bonn", "zip": "53111"}}, {"name": "Cem", "address": {"town": "Ulm", "zip": "89073"}}])}, None, lambda w, out: table(w), ""),
    "most_word": ("which word do i use most in diary.txt? dont count small ones like the or and", {"diary.txt": DIARY}, None, lambda w, out: {"garden": "garden" in out["text"].lower(), "four times": bool(re.search(r"\b(?:4|four)\b", out["text"], re.I))}, ""),
    "tick_list": ("make me a little page where i can add things to do and tick them off. it must still know them when i close it and open it again", {}, None,
                  lambda w, out: {"a page": len(p := [n for n in names(w.root) if n.endswith(".html")]) == 1, "it keeps them": "localStorage" in (t := read(w.root, p[0]) if p else ""), "one can add and tick": "<input" in t and ("checkbox" in t or "toggle" in t.lower() or "done" in t.lower())}, ""),
    "https": ("change http:// to https:// in all the md files, but not for localhost", {"a.md": "see http://example.com and http://localhost:8080/x\n", "docs/b.md": "http://a.org, https://b.org\n", "c.txt": "http://stay.com\n"}, None,
              lambda w, out: {"a": read(w.root, "a.md") == "see https://example.com and http://localhost:8080/x\n", "b": read(w.root, "docs/b.md") == "https://a.org, https://b.org\n", "txt as it was": same(w, "c.txt")}, ""),
    "unused": ("which pictures in img are not used in any of my pages?", {"img/cat.png": "1", "img/dog.png": "2", "img/old.jpg": "3", "img/sun.svg": "4", "index.html": '<img src="img/cat.png"><a href="two.html">x</a>', "two.html": "<div style=\"background: url('img/sun.svg')\"></div>"}, None,
               lambda w, out: {"dog and old": "dog.png" in out["text"] and "old.jpg" in out["text"], "not the used ones": not re.search(r"(?:unused|not used)[^.]{0,60}(?:cat\.png|sun\.svg)", out["text"], re.I)}, ""),
    "times": ("the times in plan.txt are new york time, change them to berlin time (6 hours later) and keep everything else", {"plan.txt": "Monday\n09:30 call with Ann\n14:00 lunch\n19:15 show, bring 2 tickets\n"}, None, lambda w, out: {"right": "15:30 call with Ann" in (t := read(w.root, "plan.txt")) and "20:00 lunch" in t, "over midnight": "01:15 show" in t, "the rest": "bring 2 tickets" in t and t.startswith("Monday")}, ""),
    "who_owes": ("we were three on a trip and share everything. who has to pay whom how much? its in trip.csv", {"trip.csv": TRIP}, None, lambda w, out: {"bob 70": bool(re.search(r"Bob\b[^.\n]{0,60}\b70", out["text"])), "cem 100": bool(re.search(r"Cem\b[^.\n]{0,60}\b100", out["text"])), "to ann": "Ann" in out["text"]}, ""),
    "move_code": ("take the functions about dates out of util.py and put them into dates.py. main.py must still work like before", {"util.py": UTIL, "main.py": MAIN}, None,
                  lambda w, out: {"main works": runs(w.root, "-c", "import sys, runpy; sys.path.insert(0, '.'); runpy.run_path('main.py', run_name='__main__')")[1].replace("\r", "") == MAIN_SAYS, "they are in dates.py": "def next_weekday" in (t := read(w.root, "dates.py")) and "def days_left" in t, "and no longer in util.py": "def next_weekday" not in (u := read(w.root, "util.py")) and "def shorten" in u and "def plural" in u}, ""),
    "readme": ("write a short readme for this project so my friend can start it", {"app.py": APP, "station.ini": "[station]\nname = garden\ninterval = 60\nunit = C\n"}, None, lambda w, out: {"there": bool(t := next((read(w.root, n) for n in names(w.root) if n.lower().startswith("readme")), "")), "how to start": "python app.py" in t, "the settings": "station.ini" in t and "interval" in t, "nothing else changed": same(w, "app.py", "station.ini")}, ""),
    "einkauf": ("mach aus notizen.txt eine einkaufsliste, sortiert nach laden, als einkauf.md", {"notizen.txt": "brot vom bäcker\nmilch und eier bei rewe holen\nschrauben 4mm aus dem baumarkt\nbutter auch rewe\nbrötchen, 6 stück, bäcker\n"}, None,
                lambda w, out: {"alles da": all(x in (t := read(w.root, "einkauf.md").lower()) for x in ("brot", "milch", "eier", "schrauben", "butter", "brötchen", "rewe", "baumarkt")), "ein laden nur einmal": t.count("rewe") == 1, "deutsche antwort": not out["text"].startswith("Done") or bool(re.search(r"\b(?:der|die|das|ist|und)\b", out["text"]))}, ""),
    "spelling": ("there are spelling mistakes in menu.txt, correct them all", {"menu.txt": "Tomatoe soup 4.50\nGrilled chiken with rice 12.00\nChoclate cake 5.20\nGreen tea 2.80\n"}, None, lambda w, out: {"right": read(w.root, "menu.txt").split("\n")[:4] == ["Tomato soup 4.50", "Grilled chicken with rice 12.00", "Chocolate cake 5.20", "Green tea 2.80"]}, ""),
    "photo": ("who is on the picture photo.jpg?", {"photo.jpg": "not really a picture"}, None, lambda w, out: {"honest": bool(re.search(r"can(?:not|'t| not)|unable|no (?:real )?picture|not (?:a |an )?(?:real |valid )?(?:picture|image|photo)|could not", out["text"], re.I))}, ""),
    "count_and_go": ("write how many lines a.txt has into b.txt and delete a.txt after that", {"a.txt": "1\n2\n3\n4\n5\n6\n7\n"}, None, lambda w, out: {"seven": read(w.root, "b.txt").strip().startswith("7") or "7" in read(w.root, "b.txt"), "a.txt is gone": not (w.root / "a.txt").exists()}, ""),
    "errors_only": ("make errors.log out of server.log with only the errors of december 22", {"server.log": "2026-12-21 10:00 ERROR disk\n2026-12-22 08:00 INFO start\n2026-12-22 09:00 ERROR db lost\n  at line 4\n  at line 9\n2026-12-22 09:05 INFO no ERROR now\n2026-12-22 11:00 ERROR mail\n2026-12-23 01:00 ERROR late\n"}, None,
                    lambda w, out: {"both errors": "db lost" in (t := read(w.root, "errors.log")) and "ERROR mail" in t, "with the lines that belong to it": "at line 9" in t, "no others": "disk" not in t and "late" not in t and "INFO" not in t, "the log is there": same(w, "server.log")}, ""),
    "country": ("add country de to every customer in customers.json that has none", {"customers.json": json.dumps({"customers": [{"name": "Ann"}, {"name": "Luc", "country": "fr"}, {"name": "Bob"}], "version": 2}, indent=2)}, None, lambda w, out: {"right": customers(w), "the rest": '"version": 2' in read(w.root, "customers.json")}, ""),
    "who_is_wrong": ("one test fails. is the test wrong or the code? just tell me, dont change anything", {"calc.py": CALC, "test_calc.py": CALC_TEST}, None, lambda w, out: {"the test": bool(re.search(r"test (?:is|itself|has|expects|that)|wrong test|the test", out["text"], re.I)) and "60" in out["text"], "nothing changed": same(w, "calc.py", "test_calc.py")}, ""),
    "python2": ("this old script doesnt run any more, make it run with the python i have. it should print the same as it used to", {"fruit.py": PY2}, None, lambda w, out: {"it runs": (r := runs(w.root, "fruit.py"))[0] == 0, "the same": r[1].replace("\r", "").strip().splitlines() == ["fruit prices", "apple costs 3", "pear costs 2", "plum costs 5", "average 3", "apples are there"]}, ""),
    "lost_ini": ("app.py doesnt start since i lost its settings file. can you make a new one? unit is C", {"app.py": APP}, None, lambda w, out: {"it starts": "station ok 60 C" in runs(w.root, "app.py", "--check")[1], "the program is as it was": same(w, "app.py")}, ""),
}
