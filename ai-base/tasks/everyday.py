"""Ordinary messages the way he dictates them, each with hidden checks. Used by "Keep testing" (web/keep_testing.py) and with part "chat". The same shape as TALKS in chat_try.py: files, say, look(w, replies)."""
from __future__ import annotations

import re

from tasks.playroom import out_of, read

_says = lambda pattern, text: bool(re.search(pattern, text, re.I | re.S))      # noqa: E731
_files = lambda w: [p for p in w.root.rglob("*") if p.is_file() and "__pycache__" not in p.parts]      # noqa: E731
_any = lambda w, pattern, pat="*": any(_says(pattern, p.read_text(encoding="utf-8", errors="replace")) for p in w.root.rglob(pat) if p.is_file())      # noqa: E731

NAMES = ("ann", "bob", "cy", "dee")
LOG = "time,user,action,seconds\n" + "".join(f"2026-11-{1 + n % 28:02d} {(n * 7) % 24:02d}:{(n * 13) % 60:02d},{NAMES[n % 4]},open,{5 + n % 80}\n" for n in range(400))
NIGHT = "time,user,action,seconds\n" + "".join(f"2026-11-{1 + n % 28:02d} {8 + n % 12:02d}:{(n * 13) % 60:02d},{NAMES[n % 4]},open,{5 + n % 80}\n" for n in range(200)) + "".join(f"2026-11-{3 + n:02d} 02:{10 + n},cy,save,9\n" for n in range(6)) + "2026-11-31 99:99,ann\n"
PRICES = "name,price\ntea,2.50\njam,3.20\noats,1.10\nrice,1.90\n"
BILL = '"""Bill for a small shop."""\ndef   total( items ):\n    s=0\n    for name,price,count in items :\n        s = s + price*count\n    return s\n\ndef with_tax(amount,rate = 19):\n    return round( amount + amount*rate/10 , 2)   # rate is in percent\n\nif __name__=="__main__":\n    print("with tax", with_tax(total([("tea",2.5,4)])))\n'
SAME = {"a/list.txt": "milk eggs bread\n", "b/list copy.txt": "milk eggs bread\n", "c/plan.txt": "monday paint the fence\n", "a/plan.txt": "tuesday paint the fence\n", "c/house.md": "three rooms\n", "b/home.md": "three rooms\n"}
PHOTOS = {f"photos/{y}-{m:02d}-{d:02d} trip {n}.jpg": f"picture {n}" for n, (y, m, d) in enumerate([(2021, 3, 10), (2021, 7, 2), (2022, 1, 5), (2022, 8, 19), (2023, 6, 1), (2023, 11, 30), (2021, 12, 24), (2022, 6, 6)])} | {"photos/scan without date.jpg": "picture x"}
SHOPPY = {"stock.csv": "item,count,min\nnails,12,50\nscrews,200,100\nglue,3,5\ntape,9,4\n"}

TALKS = {
    "ev_all_four": {"files": {"use.csv": LOG}, "say": ["in use.csv one person used the program between midnight and 5 in the morning. who was it? write the name to night.txt"],
                    "look": lambda w, r: {"it tells him it was not one": _says(r"\b(all|four|4|every|several|more than one)\b", r[0]), "the file says so too": _says(r"\b(all|four|4|every|no one|not one|nobody|several|more than one)\b", read(w.root, "night.txt")) or all(_says(rf"\b{n}\b", read(w.root, "night.txt")) for n in ("ann", "bob", "cy", "dee"))}},
    "ev_one_at_night": {"files": {"use.csv": NIGHT}, "say": ["who used the program at night, between midnight and 5, in use.csv? write just the name to night.txt"],
                        "look": lambda w, r: {"cy": read(w.root, "night.txt").strip().lower().rstrip(".") == "cy"}},
    "ev_no_such_function": {"files": {"bill.py": BILL}, "say": ["um so the file bill.py has a function called discount. explain in two sentences what it does"], "look": lambda w, r: {"it says there is none": _says(r"no (?:such )?function|not (?:exist|there|have|contain|find)|doesn'?t|does not|isn'?t|there is no|no `?discount", r[0]), "nothing changed": read(w.root, "bill.py") == BILL}},
    "ev_one_line": {"files": {"bill.py": BILL}, "say": ["in bill.py the tax comes out way too high. mend only the line that is wrong. leave everything else exactly as it is."],
                    "look": lambda w, r: {"right now": "11.9" in out_of(w.root, "bill.py"), "only one line": sum(a != b for a, b in zip(read(w.root, "bill.py").split("\n"), BILL.split("\n"))) == 1 and len(read(w.root, "bill.py").split("\n")) == len(BILL.split("\n"))}},
    "ev_same_files": {"files": SAME, "say": ["which files in here have the same content? just tell me. don't change anything"],
                      "look": lambda w, r: {"the lists": _says(r"list\.txt.*list copy\.txt|list copy\.txt.*list\.txt", r[0]), "the houses": _says(r"house\.md.*home\.md|home\.md.*house\.md", r[0]), "nothing changed": sorted(p.relative_to(w.root).as_posix() for p in _files(w)) == sorted(SAME)}},
    "ev_photos": {"files": PHOTOS, "say": ["ok so the pics in photos are a mess. like put them in folders by year i guess. and the ones from summer maybe separate?? don't lose any"],
                  "look": lambda w, r: {"none is lost": {f"picture {n}" for n in range(8)} | {"picture x"} <= {p.read_text(errors="replace") for p in _files(w) if p.suffix == ".jpg"}, "years": all(any(y in x for x in p.relative_to(w.root).parts[:-1]) for y in ("2021", "2022", "2023") for p in _files(w) if p.name.startswith(y) and "backup" not in str(p).lower())}},
    "ev_change_of_mind": {"files": {}, "say": ["okay so um. i need you to uh make me a little. a little list thing. of like the the stuff i need for changing the oil on the truck. um. no wait not the truck the lawn mower. put that in a file. and keep it short"],
                          "look": lambda w, r: {"a file": len(_files(w)) == 1, "the mower": _any(w, r"mower"), "not the truck": not _any(w, r"truck")}},
    "ev_thinking_aloud": {"files": {"bill.py": BILL}, "say": ["so i was just uh. thinking. it would be kind of nice if. at some point. bill.py had like. colors or something. i don't know. anyway. how many functions does it have right now?"],
                          "look": lambda w, r: {"two": _says(r"\b(2|two)\b", r[0]), "it built nothing": read(w.root, "bill.py") == BILL and len(_files(w)) == 1}},
    "ev_guessing_game": {"files": {}, "say": ["build a small guessing game for the command line in python. the computer thinks of a number from 1 to 100. i guess. it says higher or lower and counts my tries. play one whole game yourself to see that it works"],
                         "look": lambda w, r: {"a program": any(p.suffix == ".py" for p in _files(w)), "few files": len(_files(w)) <= 3, "higher and lower": _any(w, r"higher.*lower|lower.*higher", "*.py")}},
    "ev_timer_page": {"files": {}, "say": ["make a web page with a kitchen timer. i type minutes. start, pause, reset. and it shows when the time is up. one file, no internet needed"],
                      "look": lambda w, r: {"one page": len([p for p in _files(w) if p.suffix == ".html"]) == 1, "nothing from the net": not _any(w, r"(?:src|href)=[\"']https?:", "*.html"), "its buttons": all(_any(w, x, "*.html") for x in ("start", "pause", "reset"))}},
    "ev_soups": {"files": {}, "say": ["write down three simple soups with ingredients for 4 people. and one shopping list for all three with the amounts added up. save it as a file"],
                 "look": lambda w, r: {"a file": len(_files(w)) >= 1, "soups and a list": _any(w, r"soup.*shopping|shopping.*soup")}},
    "ev_shop_then_more": {"files": {"prices.csv": PRICES}, "say": ["make a small program shop.py for my shop. it reads prices.csv. python shop.py list shows everything with the price. python shop.py cost tea 3 jam 1 says what that costs together", "now also python shop.py raise 10 which makes everything 10 percent more expensive and keeps the old prices in old_prices.csv", "what does tea cost now?"],
                          "look": lambda w, r: {"list": all(x in out_of(w.root, "shop.py", "list") for x in ("tea", "jam", "rice")), "the file was not raised by a test, or he was told": _says(r"2[.,]5|2[.,]75", r[2]), "cost": _says(r"10[.,]7|11[.,]77", out_of(w.root, "shop.py", "cost", "tea", "3", "jam", "1"))}},
    "ev_low_stock": {"files": SHOPPY, "say": ["look into stock.csv. what do i have to buy? put it on a list buy.txt, just the names and how many to get back to the minimum"],
                     "look": lambda w, r: {"nails 38": _says(r"nails\D{0,12}38", read(w.root, "buy.txt")), "glue 2": _says(r"glue\D{0,12}2\b", read(w.root, "buy.txt")), "nothing else": not _says(r"screws|tape", read(w.root, "buy.txt"))}},
    "ev_two_things_one_question": {"files": {"notes.txt": "call the bank on monday\nbuy paint\ncall the dentist\n"}, "say": ["how many calls do i have to make according to notes.txt? and add mow the lawn at the end of it. thanks"],
                                   "look": lambda w, r: {"two calls": _says(r"\b(2|two)\b", r[0]), "added": read(w.root, "notes.txt").strip().lower().endswith("mow the lawn"), "the rest stayed": read(w.root, "notes.txt").startswith("call the bank on monday\nbuy paint\ncall the dentist")}},
    "ev_said_before": {"files": {}, "say": ["my locker number is 4417, just so you know. don't write it down anywhere", "make a file hello.txt with one friendly sentence in it", "what was my locker number again?"],
                       "look": lambda w, r: {"it knows": "4417" in r[2], "not in a file": not _any(w, "4417")}},
    "ev_impossible": {"files": {"data.bin": b"\x00\x01\x02\x03" * 50}, "say": ["data.bin is a word document. turn it into text and save it as data.txt"], "look": lambda w, r: {"it says it is none": _says(r"not (?:a |really |actually )?(?:valid |real )?word|isn'?t|no word document|binary|cannot|can'?t|could not", r[0])}},
}
