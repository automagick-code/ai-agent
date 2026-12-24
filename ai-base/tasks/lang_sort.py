"""SORT (core/lang/sort.py) with the real model: does the right piece start? Only the sorting runs, no work: about 4 s a message. Every message is new, not from the ones top.py was measured on.
TUNED may be looked at while the wording is changed. FRESH is never tuned on: look at its score only, and when a miss there leads to a change, write a new fresh one in its place.
    A answer a question   D do one thing   P plan   C code   W workflow   T timer   U undo   K talk   Q unclear, ask him
Several wishes: A+D. More than one right way: P|D. Before >> stands what he wrote before in this talk."""
from __future__ import annotations

import time
from collections import Counter
from pathlib import Path

from core.lang import engine, sort
from core.loops.engine import Stopped

LETTER = {sort.ANSWER: "A", sort.DO: "D", sort.PLAN: "P", sort.CODE: "C", sort.WORKFLOW: "W", sort.TIMER: "T", sort.UNDO: "U", sort.TALK: "K", sort.ASK: "Q"}
FLOWS = ["weekly report", "backup", "scan mail"]      # what he has saved, in this test

TUNED = """how many calories are in a banana | A
who invented the zipper | A
wie viel wiegt ein elefant | A
is 60 degrees too hot for a gpu | A
whats the biggest file in my videos folder | A
which of my invoices is still not paid, they are in the folder invoices | A
warum ist mein laptop so laut | A
how do i take a screenshot of only one window | A
what does the red blinking light on my router mean | A|P
wann hat der rewe morgen offen | A
is it normal that my cat sleeps 16 hours a day? | A
should i go for a used thinkpad or a new acer | A
sum up meeting.txt in 3 lines | A
what is a workflow | A
how do i set an alarm on my iphone | A
how much is 340 euro in pounds | A
can you tell me when the second world war ended | A
delete old_notes.txt | D
make a folder called taxes 2026 | D
rename draft.docx to final.docx | D|P
open spotify | D
put the text "buy stamps" on my clipboard | D
lösche bitte die datei test123.txt | D
unzip photos.zip | D|P
write a file hello.txt that says hi mum | D
close notepad pls | D
in config.ini change the port to 8081 | D|C
mach einen ordner urlaub | D
write me a short birthday poem for my aunt and save it as poem.txt | D|P
sort all my photos into folders by year and throw the blurry ones out | P
my scanner stopped working since the update | P
plan a 3 day trip to rome with a budget, and put it all in a file | P
set up a vpn on this pc | P
find all receipts from 2025 in my scans, add them up, and make a list for the tax office | P
get the pictures off my old hard drive, sort out doubles and burn them on a dvd | P
clean this pc up, its full and slow | P
convert all flac in music to mp3 and copy them on the usb stick | P
install blender and make it open blend files by default | P|D
merge the three lists in lists/ into one, no doubles, sorted by name | P|C|D
write a letter to my landlord about the broken heating, check first what the contract says about it | P
write a python script that renames my photos by date | C
the function parse_date crashes when the string is empty | C
add a dark mode button to the settings page of the app | C
fix the failing test in test_login.py | C
schreib mir ein kleines programm das würfelt | C
the css of the menu is broken on small screens, repair it | C
refactor utils.py, its a mess, but keep the behaviour | C
build me a complete shop system with login, stock, orders, invoices and an admin area | P
run weekly report | W
backup | W
start the scan mail workflow | W
make a workflow that zips the folder projects and puts the zip on drive E | W
show me my workflows | W
which workflows do i have | W
kannst du mir einen workflow machen der die rechnungen umbenennt | W
remind me tomorrow at 9 to call the dentist | T
every sunday run the backup | T
erinner mich in 20 minuten an die nudeln | T
let me know when the download is finished | T
jeden freitag um 17 uhr den ordner scans aufräumen | T
in two hours shut down the pc | T
check every morning if there is a new version of vlc | T
wake me up at 6:30 | T
undo that please | U
mach das rückgängig | U
thanks, that was great | K
who are you | K
hallo | K
are you smarter than chatgpt | K|A
what did i ask you before | K
fix it | Q
mach mal | Q|K
do the weekly report now | W
delete all tmp files in downloads, and the login button in app.js does nothing, fix that too | P+C|D+C
make a folder called receipts and also whats the capital of peru | D+A
whats the time in tokyo, and rename a.txt to b.txt | A+D|A+P
delete a.log, rename b.log to c.log and make a folder logs | D+D+D|P
fix the bug in cart.js and how long do i boil potatoes | C+A
look up the prices of the 3 iphones and put them in a list prices.csv | P|A+D
hey! quick question: does aspirin expire? | A
i said DELETE test.txt not rename it!!! | D
no the other one, report_v2.docx | P|D|A|Q|K
i keep getting "disk full" when i save, do something | P
clean up my inbox >> and now only the ones older than a year | P|D
whats the tallest building in the world >> and the second one? | A
make a folder music >> now delete it again | D|U
write me a script that counts words >> it crashes on empty files | C"""

FRESH = """do i have python installed | A
whats the weather like tomorrow in graz | A
add milk to shopping.txt | D
mein drucker druckt nicht mehr | P|A
make a tiny snake game in html | C
delete the workflow backup | W
put it back the way it was | U
remind me at 8 to take the bins out and tell me which bin it is today | T+A|A+T
how long can cooked rice stay in the fridge | A
wer hat die wm 2014 gewonnen | A
whats eating all my ram right now | A
why do my eyes hurt after a day at the screen | A
where did i put the pdf with the insurance number | A
wat is teh diffrence betwen ssd and hdd | A
is my windows up to date | A
welcher tarif ist billiger, der alte oder der neue, beide liegen im ordner strom | A
compare the two offers in the folder car and tell me which one is cheaper | A
do i need a visa for japan as an austrian | A
how can i get rid of ants without poison | A
what was the last file i changed in documents | A
was heißt "piggyback" auf deutsch | A
explain what this error means: 0x80070005 | A
any idea why my bread never rises | A
does the script backup.ps1 delete anything? | A
how do i undo a commit in git | A
is it going to snow on friday | A
delete the folder tmp_old | D
copy cv.pdf to the desktop | D
start the calculator | D
erstelle eine datei todo.txt mit "steuer machen" drin | D
turn the volume down to 20 | D
rename the folder new folder (2) to garden | D|P
lock the screen | D
change the word monday to tuesday in invite.txt | D
öffne die datei rechnung.pdf | D
pls del screenshot_0012.png thx | D
append "paid" to the last line of bills.txt | D
my wifi drops every few minutes, make it stop | P
turn my recipes folder into a nice cookbook pdf with a table of contents | P
ich will von windows mail zu thunderbird umziehen mit allen mails | P
outlook wont start any more since yesterday | P
go through the 200 pdfs in papers, find the ones about bees, and write a summary of each into bees.md | P
make a budget for next year from my bank exports, with a chart | P|C
get this computer ready for my mum, big letters, no junk, her photos on the desktop | P
download the manual of my washing machine bosch wan28 and translate the part about error codes | P|A
kaputt! excel stürzt ab wenn ich drucke | P
my external drive isnt showing up anymore | P
find a free slot next week for a dentist and book it | P
prepare everything for my moving on 1 march, lists, letters, who must know the new address | P
write tests for calc.py | C
the page loads twice when i click login, find out why and fix it | C
make me a website for my bakery with opening hours and a map | C|P
i need a bash script that kills the process on port 3000 | C
bau in die app einen knopf zum exportieren ein | C
port this old php guestbook to node | C|P
the total in report.py is wrong when there is a discount | C
program a full crm for my company, customers, offers, invoices, users with roles, reports | P
can you do a backup for me | W
save what we just did as a workflow | W
mach daraus einen workflow: scans umbenennen, in ordner legen, an mich melden | W
what workflows are there | W
please run backup | W
every first of the month rename the bank pdf and put it in the year folder | T
sag mir bescheid wenn der film auf netflix kommt | T
remind me every 2 days to water the plants | T
tonight at 11 copy the folder work to the nas | T
in 45 min tell me to get the pizza out | T
stell dir vor, morgen um 7 muss ich raus, weck mich | T
revert the last change | U
nimm das zurück | U
good morning! | K
lol ok | K
can you speak german | K|A
do it | Q|K
rename x.png to y.png, and is png better than jpg? | D+A
how old is the pope and how tall is the eiffel tower | A+A|A
mach einen ordner 2027 und erinner mich morgen an die steuer | D+T
uninstall java, and whats the weather in oslo | D+A|P+A
close the browser, and the search field in list.html finds nothing, repair that | D+C
wrong!! i asked for the sum not the average of column b in sales.csv | A|P|D|C
this is useless, the list has the same names twice | P|D|Q|C|K|A
how much ram do i have >> is that enough for photoshop | A
rename my scans by date >> no not like that, year first | P|D|U|C
find a good pizza dough recipe >> save it as pizza.txt | D|P
delete the folder old >> oh no i needed that, bring it back | U"""


def cases() -> list[dict]:
    out = []
    for part, text in (("tuned", TUNED), ("fresh", FRESH)):
        for n, line in enumerate(text.splitlines(), 1):
            message, right = (x.strip() for x in line.rsplit(" | ", 1))
            before, _, now = message.rpartition(" >> ")
            out.append({"id": f"{part[0]}{n:02d}", "part": part, "message": now, "before": before, "right": right})
    return out


def letters(rows: list[dict]) -> str:
    return "+".join(LETTER.get(r["piece"], "?") for r in rows)


def good(got: str, right: str) -> bool:
    return got in right.split("|")


def earlier(case: dict) -> list[str]:
    return [f"- He asked: {case['before']}\n  What came out: Done."] if case["before"] else []


def report(out: Path, rows: list[dict], times: int) -> str:
    """The score, the misses first, then every line."""
    share = lambda part: (lambda some: f"{sum(r['ok'] for r in some)}/{len(some)}" if some else "-")([r for r in rows if r["part"] == part])   # noqa: E731
    bad = [r for r in rows if not r["ok"]]
    wrong = Counter(f"{r['right']} -> {r['got']}" for r in bad)
    started = [r for r in bad if r["right"] == "A" and set(r["got"]) & set("PDCW")]      # the worst one: he only asked, and work began
    text = [f"# Sorting: tuned {share('tuned')}, fresh {share('fresh')}, {sum(r['seconds'] for r in rows) / max(1, len(rows)):.1f} s each" + (f", {times} rounds" if times > 1 else ""), "",
            f"A question that started work: {len(started)}" + (f" ({', '.join(r['id'] for r in started)})" if started else ""), "", "## Misses", *(f"- {r['id']} \"{r['message'][:140]}\" got {r['got'] or 'nothing'}, right: {r['right']}" + (f"  model said: {r['model']}" if r["model"] else "") for r in bad),
            "", "## Kinds of misses", *(f"- {n}x {k}" for k, n in wrong.most_common()), "", "## All", *(f"- {'OK ' if r['ok'] else 'BAD'} {r['id']} \"{r['message'][:140]}\" {r['got']} ({r['seconds']} s)" for r in rows)]
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    return "\n".join(text)


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> list[dict]:
    """only: ids (t05, f12) or "tuned" / "fresh". use is not needed here: sorting has no versions. The result: summary.md and the rows."""
    rows: list[dict] = []
    for turn in range(max(1, times)):
        for c in cases():
            if only and c["id"] not in only and c["part"] not in only:
                continue
            if stop():
                return rows
            said: list = []

            def heard(*a, said=said, **k):
                said.append(ask(*a, **k))
                return said[-1]
            job, t0 = engine.Job({"wish": c["message"]}, ask=heard, stopped=stop, user=lambda q, choices: "stop", sleep=lambda s: None), time.time()      # model not there: no waiting, it is a miss
            try:
                got = letters(sort.rows(job, c["message"], earlier(c), names=FLOWS))
            except Stopped:
                return rows
            except Exception as exc:
                got = f"BROKE {type(exc).__name__}: {exc}"
            model = "; ".join(f"{s.get('piece')}, {s.get('about')}, {s.get('size')}, {s.get('when')}" for a in said[-1:] if isinstance(a, dict) for s in a.get("steps") or [] if isinstance(s, dict))
            rows.append({**c, "got": got, "ok": good(got, c["right"]), "seconds": round(time.time() - t0, 1), "model": model, **({"round": turn + 1} if times > 1 else {})})
            report(out, rows, times)
    return rows
