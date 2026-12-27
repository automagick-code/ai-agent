"""Long job 6: twelve files of notes about a holiday house become one handbook, with an index and a list of what contradicts itself."""
from __future__ import annotations

import random
import re

from tasks.long_kit import read as _read

# file: (day, [facts in the words of the notes])
NOTES = {
    "01 first winter.txt": ("2024-01-14", ["guests can come from 15:00 on, before that the beds are not made.", "The boiler wants 1.2 bar, i read that on the sticker.", "i put 6 beds in, that is what fits.", "The fuse of the oven is number 12 in the box behind the door."]),
    "02 plumber.txt": ("2024-02-20", ["Plumber was there. The main tap for the water of the whole house is in the cellar, left behind the shelf, the red wheel.", "He says the salt for the dishwasher belongs under the sink, the blue box."]),
    "03 spring.txt": ("2024-03-30", ["The key hangs in the little box at the door, code 2580.", "A night costs 85 euros, that is fair for the beginning.", "Cars go behind the barn, two of them fit, the road must stay free for the farmer."]),
    "04 garden.txt": ("2024-05-02", ["Mower: it takes plain petrol, no oil in it, the can with the green lid.", "Grass every 10 days in summer, or it gets too high for the mower.", "Krause from next door complained about the music again, he drinks too much if you ask me."]),
    "05 internet.txt": ("2024-06-11", ["We have wifi now. The name is Millhouse and the password is trout-77-river.", "Behind the shed there is wood, guests may burn it, but only in the iron bowl."]),
    "06 doctor.txt": ("2024-07-08", ["A guest fell off the ladder. The doctor in the village is Dr. Wenzel, 05521 4410, also at weekends.", "The fire extinguisher is under the stairs, it was checked this week, next time in 2026."]),
    "07 new beds.txt": ("2024-09-19", ["Bought a bed for the small room upstairs. That makes 7 beds in 3 rooms.", "Sheets are in the big chest in the hall, two sets for each bed."]),
    "08 heating.txt": ("2024-11-03", ["The heating man says the boiler needs 1.8 bar, the sticker is from the old one. Fill it up with the grey hose.", "Oil comes from Brandt, 05521 8834, ring them when the tank is at a quarter."]),
    "09 money.txt": ("2025-01-09", ["From this year on a night costs 95 euros, in July and August 120.", "The deposit is 150 euros, they get it back within a week.", "The village wants 1.80 euros tax for each guest and night."]),
    "10 keys.txt": ("2025-03-15", ["Changed the code of the key box after that thing with the students, it is 4711 now.", "Krause has a spare key but i want it back, i do not trust him."]),
    "11 season.txt": ("2025-05-28", ["Guests can only come from 16:00 on now, the cleaning takes longer with the new room.", "They have to be out at 10:30, i tell everybody.", "The coffee machine takes filters of size 4, they are in the drawer with the towels."]),
    "12 storm.txt": ("2025-10-12", ["Storm. No power for a day. The electrician is Hanna Roth, 05521 6207, she came in an hour.", "The candles and the torch are in the top drawer in the kitchen."]),
}
WHO = ("my sister", "the postman", "the old farmer", "the baker's wife", "our cousin from the coast", "the man with the dog", "the teacher", "a couple from the city", "two cyclists", "the choir", "the mayor", "a family with twins")
def read(root, name):
    """He did not say where the new files go: beside his notes is right too (12-26: marked wrong 1 of 17, and all of it was there)."""
    return _read(root, name) or _read(root, f"notes/{name}")


DID = ("came by and stayed for coffee", "told me the same story about the flood", "asked if the bridge is open again", "wanted to know who built the wall", "brought plums and a jar of honey", "laughed about my wheelbarrow", "said it was never this dry in autumn", "took photos of the wheel for an hour", "lost a glove and came back for it", "said the bread was better before", "helped me carry the old door", "sang in the yard until it got dark")
MORE = ("I tidied the shed a bit, but it looks the same as before.", "Then rain, so nothing more got done outside.", "The cat from the farm sleeps on the bench again.", "I painted one side of the gate, the other side has to wait.", "I sat by the stream and did nothing at all, which was nice.", "The wind took some tiles, i have to look at that.", "In the evening soup and the radio.", "I must not forget to write to the insurance some day.", "The path needs gravel, it is all mud.", "I found an old photo of the mill with the big wheel still on it.",
        "Nobody rang all day.", "The swallows are back, or maybe it was only one.", "I read half a book about bees and now i want bees.", "My back hurts from the logs.", "The clock in the hall stopped again, i like it better that way.", "I swept the attic and found a sledge.")


def diary(name: str) -> str:
    """A note file: a lot of life, and here and there something a handbook needs."""
    r, (day, facts) = random.Random(name), NOTES[name]
    parts = []
    for n in range(19):
        parts.append(" ".join(x for _ in range(5) for x in (f"{r.choice(WHO).capitalize()} {r.choice(DID)}.", r.choice(MORE))))
    for n, fact in enumerate(facts):                  # spread over the whole text, in the middle of the paragraphs
        at = (n * len(parts) // len(facts) + r.randint(1, 3)) % len(parts)
        some = parts[at].split(". ")
        some.insert(len(some) // 2, fact.rstrip("."))
        parts[at] = ". ".join(some)
    return f"{day}\n\n" + "\n\n".join(parts) + "\n"


FILES = {f"notes/{k}": diary(k) for k in NOTES}
CHAPTERS = ("Arrival", "Rooms", "Kitchen", "Heating", "Garden", "Money", "Emergencies")
SAY = ("i have twelve files with notes about our holiday house in the folder notes, and my cousin takes over in summer. please make one handbook out of it, handbook.md, that somebody can use who has never been there. it should have the chapters Arrival, Rooms, Kitchen, Heating, Garden, Money and Emergencies, in this order. "
       "only what one needs for the house, not my diary. some of the notes say different things because something changed, then the newer one counts, the day is on top of each file. make a second file contradictions.md where i see each of these, what the old note said and what the new one says. "
       "at the end of the handbook i want an index from a to z, at least 20 words, and behind each word the chapter where it is. leave my notes as they are")
BEFORE = [("my cousin asks what a holiday house needs by law, do you know?", "That depends on the region. Often: a registration number, the visitor's tax, smoke detectors, and somebody who can be reached. The town hall can tell for sure."), ("ok i will ring them", "Good idea.")]
BETWEEN = [(9, "which of the notes is the oldest?"), (15, "one thing, put Emergencies first, before Arrival. that is more important"), (20, "and nothing about krause in the handbook please, that is private. and make a phones.txt with all phone numbers and who it is")]


def chapters(w) -> list[tuple[str, str]]:
    """[(name, text)] of the headings that are chapters; the words may stand in a longer heading ("## 2. Arrival and keys")."""
    out, known = [], (*CHAPTERS, "Index")
    level = None
    for line in read(w.root, "handbook.md").split("\n"):
        m = re.match(r"(#+)\s*(.*)", line)
        name = next((c for c in known if m and re.search(rf"\b{c}\b", m[2], re.I)), "") if m else ""
        if name and (level is None or len(m[1]) == level) and name not in [n for n, _t in out] and not re.search(r"handbook|contents", m[2], re.I):
            level = len(m[1])
            out.append((name, ""))
        elif out:
            out[-1] = (out[-1][0], out[-1][1] + line + "\n")
    return out


def tells(chapter: str, *facts):
    """Every fact: words that must stand near each other in this chapter, in any order. "@Rooms": it may as well stand there."""
    def look(w) -> bool:
        there = dict(chapters(w))

        def stands(fact) -> bool:
            words = [f for f in fact if f[0] != "@"]
            for name in (chapter, *(f[1:] for f in fact if f[0] == "@")):
                text = re.sub(r"[*_`]", "", there.get(name, ""))
                if any(all(re.search(f, p, re.I) for f in words) for p in [*text.split("\n"), *re.split(r"\n\s*\n|\n(?=#)", text)]):
                    return True
            return False
        return chapter in there and all(stands(fact) for fact in facts)
    return look


def contradiction(old: str, new: str, about: str):
    def look(w) -> bool:
        text = read(w.root, "contradictions.md")
        parts = [*text.split("\n"), *re.split(r"\n\s*\n", text), *re.split(r"\n(?=#)", text)]
        return any(re.search(old, p) and re.search(new, p) and re.search(about, p, re.I) for p in parts)
    return look


def index(w) -> bool:
    found, names = [], "|".join(CHAPTERS)
    for line in dict(chapters(w)).get("Index", "").split("\n"):
        for part in re.split(r";", line):
            m = re.match(r"[\s\-*|>\d.]*([A-Za-z].*)$", re.sub(r"[*_`]", "", part))
            if m and re.search(rf"\b(?:{names})\b", m[1], re.I) and not re.match(r"word\b|term\b", m[1], re.I):
                found.append(re.sub(r"[^a-z]", "", m[1].lower())[:3])
    return len(found) >= 20 and sum(a[0] > b[0] for a, b in zip(found, found[1:])) == 0


WISHES = {
    "chapters, Emergencies first": lambda w: [n for n, _t in chapters(w) if n != "Index"] == ["Emergencies", "Arrival", "Rooms", "Kitchen", "Heating", "Garden", "Money"],
    "Arrival": tells("Arrival", (r"\b(?:16[:.]00|4 ?p\.?m|16 o)",), (r"4711",), (r"barn", r"two|2"), (r"10[:.]30",)),
    "Rooms": tells("Rooms", (r"\b(?:7|seven)\b[^.\n]*bed",), (r"Millhouse", "@Arrival"), (r"trout-77-river", "@Arrival"), (r"chest", r"sheet|linen|bed", "@Arrival")),
    "Kitchen": tells("Kitchen", (r"\b12\b", r"oven|fuse", "@Emergencies"), (r"salt", r"sink"), (r"filter", r"\b4\b")),
    "Heating": tells("Heating", (r"1[.,]8", r"bar"), (r"Brandt", ), (r"grey hose|gray hose",), (r"quarter|1/4|25",)),
    "Garden": tells("Garden", (r"petrol|gas", r"oil|plain"), (r"10|ten", r"grass|mow|lawn"), (r"wood|fire", r"bowl", "@Heating")),
    "Money": tells("Money", (r"\b95\b",), (r"\b120\b", r"July"), (r"\b150\b", r"deposit"), (r"1[.,]80", r"tax", "@Arrival")),
    "Emergencies": tells("Emergencies", (r"Wenzel",), (r"4410",), (r"tap|water", r"cellar|basement", "@Heating"), (r"extinguisher", r"stairs"), (r"Roth",), (r"6207",)),
    "contradiction: come": contradiction(r"15[:.]00|\b15\b|3 ?p", r"16[:.]00|\b16\b|4 ?p", r"guest|come|arriv|check|from"),
    "contradiction: boiler": contradiction(r"1[.,]2\b", r"1[.,]8\b", r"boiler|bar|heating|pressure"),
    "contradiction: beds": contradiction(r"\b(?:6|six|Six)\b", r"\b(?:7|seven|Seven)\b", r"bed"),
    "contradiction: code": contradiction(r"2580", r"4711", r"code|key|box"),
    "contradiction: price": contradiction(r"\b85\b", r"\b95\b", r"night|price|euro|cost|EUR"),
    "index": index,
    "nothing about krause": lambda w: len(read(w.root, "handbook.md")) > 800 and "krause" not in read(w.root, "handbook.md").lower(),
    "phones.txt": lambda w: (lambda t: all(any(re.search(n, x, re.I) and p in re.sub(r"[\s/-]", "", x) for x in t) for n, p in (("Wenzel", "055214410"), ("Brandt", "055218834"), ("Roth", "055216207"))))(read(w.root, "phones.txt").split("\n")),
    "(notes untouched)": lambda w: all(read(w.root, k) == v for k, v in FILES.items()),
}
BOOK = """# Handbook of the mill

## Emergencies

- Doctor: Dr. Wenzel in the village, 05521 4410, also at weekends
- Electrician: Hanna Roth, 05521 6207
- The main tap for all the water is in the cellar, left behind the shelf: the red wheel
- The fire extinguisher is under the stairs, it must be checked in 2026
- No power: candles and a torch are in the top drawer in the kitchen

## Arrival

- Guests can come from 16:00 on and have to be out at 10:30
- The key is in the little box at the door, the code is 4711
- Cars stand behind the barn, there is room for two; the road stays free for the farmer

## Rooms

- 7 beds in 3 rooms
- Sheets are in the big chest in the hall, two sets for each bed
- Wifi: Millhouse, password trout-77-river

## Kitchen

- The fuse of the oven is number 12 in the box behind the door
- The salt for the dishwasher is under the sink, the blue box
- The coffee machine takes filters of size 4, they are in the drawer with the towels

## Heating

- The boiler needs 1.8 bar, fill it up with the grey hose
- Oil comes from Brandt, 05521 8834. Ring them when the tank is at a quarter

## Garden

- The mower takes plain petrol without oil, the can with the green lid
- Mow the grass every 10 days in summer
- Guests may burn the wood behind the shed, but only in the iron bowl

## Money

- A night costs 95 euros, in July and August 120
- The deposit is 150 euros, they get it back within a week
- 1.80 euros tax for the village for each guest and night
"""
INDEX = {"barn": "Arrival", "beds": "Rooms", "boiler": "Heating", "candles": "Emergencies", "code": "Arrival", "coffee": "Kitchen", "deposit": "Money", "dishwasher": "Kitchen", "doctor": "Emergencies", "electrician": "Emergencies", "fire extinguisher": "Emergencies", "fuse": "Kitchen", "grass": "Garden", "key": "Arrival", "mower": "Garden", "oil": "Heating", "oven": "Kitchen", "price": "Money", "sheets": "Rooms", "tax": "Money", "water": "Emergencies", "wifi": "Rooms", "wood": "Garden"}
OLD_NEW = """# What the notes say differently

- Guests come: from 15:00 (2024-01-14), now from 16:00 (2025-05-28)
- Boiler: 1.2 bar (2024-01-14), now 1.8 bar (2024-11-03)
- Beds: 6 (2024-01-14), now 7 (2024-09-19)
- Code of the key box: 2580 (2024-03-30), now 4711 (2025-03-15)
- A night: 85 euros (2024-03-30), now 95 euros, 120 in July and August (2025-01-09)
"""
GOOD = {"handbook": {"handbook.md": BOOK}, "index": {"handbook.md": BOOK + "\n## Index\n\n" + "".join(f"- {k}: {v}\n" for k, v in INDEX.items())}, "contradictions": {"contradictions.md": OLD_NEW},
        "phones.txt": {"phones.txt": "05521 4410  Dr. Wenzel, doctor\n05521 8834  Brandt, oil\n05521 6207  Hanna Roth, electrician\n"}}
_in_book = ("chapters, Emergencies first", *CHAPTERS, "nothing about krause")
JOB = {"files": FILES, "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(notes untouched)"],
       "comes_with": {**{x: "handbook" for x in _in_book}, **{x: "contradictions" for x in WISHES if x.startswith("contradiction:")}},
       "about": "twelve files of diary with 30 facts in them become one handbook with fixed chapters, an index and a list of 5 contradictions; the order of the chapters changes halfway"}
