"""Short tests for writing, part 2: longer texts made from notes. Nothing may get lost, nothing may be made up."""
from __future__ import annotations

import re

from .bank import Q, case
from .gen import DAYS, FOODS, MONTHS, NAMES, THINGS, TOWNS, and_, has, lines, sentences, words
from .rules_1 import rows_of
from .write_1 import plain, spoken, wishes


def strange(text: str, known) -> str:
    """A number that stands in no note."""
    known = {str(x) for x in known}
    return next((f"a number that nobody gave: {n}" for n in re.findall(r"\d+", text) if n not in known), "")


@case("write", "shorter", 3)
def shorter(r):
    """Half as long, with every number, and no new one."""
    town, who = r.choice(TOWNS), r.choice(NAMES)
    n = r.sample(range(21, 99), 5)
    y = r.randrange(1931, 1989)
    text0 = (f"The small museum in {town}, which many people who live there have never seen from the inside, was opened in {y} by a teacher whose name was {who}, and it stands in a former school that has, if one counts the rooms under the roof as well, {n[0]} rooms. In these rooms one finds, among many other things, {n[1]} clocks, all of which are wound by hand every "
             f"morning, as well as {n[2]} paintings, most of them showing ships. A ticket, which can only be bought at the door and only with cash, costs {n[3] // 10 + 3} dollars, and those who come with a school class pay nothing at all. Last year {n[4] * 100} people came, which is more than ever before.")
    keep = [y, n[0], n[1], n[2], n[3] // 10 + 3, n[4] * 100]
    most = 62
    good = f"The museum in {town} was opened in {y} by the teacher {who}. It stands in a former school with {n[0]} rooms and shows {n[1]} clocks, wound by hand every morning, and {n[2]} paintings, mostly of ships. Tickets cost {keep[4]} dollars, cash only; school classes pay nothing. Last year {keep[5]} people came, more than ever."
    text = f"{text0}\n\nMake this shorter: at most {most} words, 3 to 5 sentences. Everything that is a number stays in it, as digits, and so do the town, the name of the teacher and that school classes pay nothing. No new facts. Only the text."

    def check(t):
        t = re.sub(r"(?<=\d),(?=\d{3})", "", plain(t))
        s = len(sentences(t))
        return wishes(t, [*(str(k) for k in keep), town, who, ("school class", "school classes", "class", "classes")], most=most, least=30) or strange(t, keep) or ("" if 3 <= s <= 5 else f"{s} sentences")
    return Q(text, check, good, [text0, good.replace(f"{n[1]} clocks", "many clocks"), good.replace("more than ever", f"more than ever, {n[4]}% more")])


@case("write", "sorted_notes", 2)
def sorted_notes(r):
    """Notes into a page with headings: each one under the right heading, none lost."""
    m = [r.randrange(3, 60) for _ in range(6)]
    door, tel = r.choice(("green", "blue", "red")), r.randrange(1000, 9999)
    notes = {"Opening": [f"unlock the {door} door first", f"turn on the heating {m[0]} minutes before the guests come"], "Kitchen": [f"the oven needs {m[1]} minutes until it is hot", f"plates stand on shelf {m[2]}"], "Closing": [f"put the {m[3]} chairs on the tables", f"if the alarm rings, call {tel}"]}
    order = ["Opening", "Kitchen", "Closing"]
    keys = {"Opening": [(door,), (str(m[0]), "heating")], "Kitchen": [(str(m[1]), "oven"), (str(m[2]), "plates")], "Closing": [(str(m[3]), "chairs"), (str(tel), "alarm")]}
    loose = r.sample([(h, x) for h, rows in notes.items() for x in rows], 6)
    text = f"Loose notes for running the club house:\n" + lines(f"- {x} ({ {'Opening': 'in the morning', 'Kitchen': 'cooking', 'Closing': 'in the evening'}[h]})" for h, x in loose) + "\n\nMake a page for the handbook of it in Markdown: three headings with \"## \", named Opening, Kitchen, Closing, in this order, and under each one its notes as whole sentences in a list with \"- \", one line for each note. All numbers stay digits. Nothing else."
    good = "\n\n".join(f"## {h}\n" + lines(f"- {x[0].upper()}{x[1:]}." for x in notes[h]) for h in order)

    def check(t):
        body = re.sub(r"^\s*```\w*\n|\n```\s*$", "", t.strip())
        parts = re.split(r"(?m)^## +", body)
        if parts[0].strip() or [p.splitlines()[0].strip(" :*") for p in parts[1:]] != order:
            return "not these three headings, or something before them"
        for h, p in zip(order, parts[1:]):
            rows = [x for x in p.splitlines()[1:] if x.strip()]
            if len(rows) != 2 or not all(x.startswith("- ") for x in rows):
                return f"{h}: {len(rows)} lines, or one without \"- \""
            for k in keys[h]:
                if not any(all(has(x, w) or has(x, w.removesuffix("s")) for w in k) for x in rows):
                    return f"{h}: the note with {and_(k)} is missing"
        return strange(re.sub(r"(?m)^## .*$", "", body), [*m, tel])
    return Q(text, check, good, [good.replace("## Kitchen", "### Kitchen"), good.replace(str(tel), "the police"), "# Handbook\n" + good, good.replace("- Turn on the heating", "- Later turn on the heating").replace(f"{m[0]} minutes", "some minutes")])


@case("write", "make_table", 2)
def make_table(r):
    """Sentences into a table, with nothing left out."""
    who = r.sample(NAMES, 5)
    data = {w: (r.choice(TOWNS), r.randrange(2, 40), r.choice(("yes", "no"))) for w in who}
    say = [r.choice((f"{w} comes from {t} and brings {n} {'thing' if n == 1 else 'things'}, {'paid already' if p == 'yes' else 'has not paid yet'}.", f"From {t}: {w}, {n} things, {'the money is here' if p == 'yes' else 'the money is still missing'}.")) for w, (t, n, p) in data.items()]
    text = " ".join(say) + "\n\nMake a Markdown table of it with the columns Name, Town, Things, Paid (yes or no), one row for each person, in the order of the alphabet by name. Only the table."
    row = lambda w: f"| {w} | {data[w][0]} | {data[w][1]} | {data[w][2]} |"      # noqa: E731
    good = "| Name | Town | Things | Paid |\n|---|---|---|---|\n" + lines(map(row, sorted(who)))

    def check(t):
        rows = [[plain(c).strip().lower() for c in x.strip().strip("|").split("|")] for x in rows_of(t)]
        want = [["name", "town", "things", "paid"], None, *([w.lower(), data[w][0].lower(), str(data[w][1]), data[w][2]] for w in sorted(who))]
        if len(rows) != len(want):
            return f"{len(rows)} lines instead of {len(want)}"
        if not all(re.fullmatch(r":?-+:?", c.strip()) for c in rows[1]):
            return "no line under the heading"
        return next((f"{g}, right is {w}" for g, w in zip(rows, want) if w and g != w), "")
    flip = lines(map(row, sorted(who, reverse=True)))
    return Q(text, check, good, [good.splitlines()[0] + "\n" + "\n".join(good.splitlines()[2:]), "\n".join(good.splitlines()[:2]) + "\n" + flip, "\n".join(good.splitlines()[:-1])])


@case("write", "three_letters", 2)
def three_letters(r):
    """Three short letters; nobody reads what belongs to somebody else."""
    who = r.sample(NAMES, 3)
    owe = dict(zip(who, r.sample(range(21, 200), 3)))
    day = dict(zip(who, r.sample(DAYS, 3)))
    text = "\n".join(f"{w}: owes {owe[w]} dollars, to be paid until {day[w]}" for w in who) + "\n\nWrite a friendly reminder to each of the three, in this order, 15 to 45 words each. Each one begins with \"Dear\" and the name and says only what concerns this person. A line with only --- between two letters. Nothing else, no signature."
    good = "\n---\n".join(f"Dear {w},\nthis is a friendly reminder that {owe[w]} dollars are still open. Please pay them until {day[w]}. Thank you very much!" for w in who)

    def check(t):
        parts = [plain(x) for x in re.split(r"(?m)^\s*---\s*$", t.strip()) if x.strip()]
        if len(parts) != 3:
            return f"{len(parts)} letters"
        for w, p in zip(who, parts):
            if not re.match(rf"Dear {w}\b", p):
                return f"the letter to {w} begins with {p[:20]!r}"
            others = [x for y in who if y != w for x in (y, str(owe[y]), day[y])]
            if bad := wishes(p, [str(owe[w]), day[w]], others, most=45, least=15):
                return f"letter to {w}: {bad}"
        return ""
    return Q(text, check, good, [good.replace("---", ""), good.replace(f"Dear {who[1]}", f"Dear {who[2]}"), good.replace("Thank you", f"{who[0]} has to pay as well. Thank you")])


@case("write", "talk", 2)
def talk(r):
    """A dialog with a fixed shape."""
    a, b = r.sample(NAMES, 2)
    thing, price, n = r.choice(THINGS), r.randrange(21, 90), r.choice((6, 8))
    text = f"Write a talk between {a}, who sells an old {thing}, and {b}, who wants it cheaper. {n} lines, {a} begins, then they take turns. Each line begins with the name and a colon, and what is said has at most 12 words. The price \"{price} dollars\" is named exactly once in the whole talk. The last line ends with a question mark. Nothing else."
    said = [f"This {thing} is very old and very good.", "I like it, but what does it cost?", f"It costs {price} dollars.", "That is too much for me.", "Then make me an offer.", "What about half of that?", "No, that is not enough.", "Will you think about it once more?"][:n]
    good = "\n".join(f"{(a, b)[i % 2]}: {x}" for i, x in enumerate(said))

    def check(t):
        rows = [plain(x) for x in rows_of(t)]
        if len(rows) != n:
            return f"{len(rows)} lines instead of {n}"
        for i, x in enumerate(rows):
            who, _, what = x.partition(":")
            if who.strip() != (a, b)[i % 2]:
                return f"line {i + 1} begins with {who[:20]!r}"
            if len(words(what)) > 12:
                return f"{len(words(what))} words: {what.strip()}"
        times = len(re.findall(rf"(?<!\d){price} dollars", " ".join(rows)))
        return f"the price stands there {times} times" if times != 1 else "" if rows[-1].rstrip("\"' ").endswith("?") else "no question mark at the end"
    return Q(text, check, good, [good + f"\n{a}: Yes.", good.replace(f"{price} dollars", "a lot"), good.rstrip("?") + "."])


@case("write", "both_sides", 3)
def both_sides(r):
    """Four sentences, each with a task of its own."""
    x, y = r.sample(["a bicycle", "a bus ticket", "a small car", "a garden", "a dog", "a boat"], 2)
    n, m = r.randrange(120, 900, 10), r.randrange(120, 900, 10)
    a, b = x.split(" ", 1)[1], y.split(" ", 1)[1]
    text = f"Somebody thinks about buying {x} for {n} dollars or {y} for {m} dollars. Write exactly four sentences: the first one is a question, the second one names a good side of the {a} and its price, the third one a good side of the {b} and its price, the fourth one says which is cheaper and begins with \"So\". Prices as digits, each price only once. \"{a}\" stands only in sentences 1, 2 and 4, \"{b}\" only in 1, 3 and 4. At most 70 words. Only the four sentences."
    if n == m:
        return both_sides(r)
    cheap = a if n < m else b
    good = f"Would you like something that gets you outside? The {a} keeps you happy every day for {n} dollars. The {b} gives you a lot of joy for {m} dollars. So the {cheap} is the cheaper one."

    def check(t):
        t = plain(t)
        s = sentences(t)
        if len(s) != 4:
            return f"{len(s)} sentences"
        if not s[0].rstrip("\"'").endswith("?"):
            return "the first one is no question"
        if not has(s[1], a) or not has(s[1], str(n)) or has(s[1], b):
            return f"second sentence: {s[1]}"
        if not has(s[2], b) or not has(s[2], str(m)) or has(s[2], a):
            return f"third sentence: {s[2]}"
        if not re.match(r"So\b", s[3]) or not has(s[3], cheap):
            return f"fourth sentence: {s[3]}"
        if sorted(re.findall(r"\d+", t)) != sorted((str(n), str(m))):
            return "a price stands there twice, or another number"
        return wishes(t, most=70)
    return Q(text, check, good, [good.replace("So the", "The"), good.replace("? ", ". "), good.replace(f"So the {cheap}", f"So for {min(n, m)} dollars the {cheap}")])


@case("write", "not_known", 2)
def not_known(r):
    """A description from few facts: what is not known stays out."""
    thing, town, y = r.choice(THINGS), r.choice(TOWNS), r.randrange(1901, 1990)
    h, price, color = r.randrange(11, 95), r.randrange(100, 400), r.choice(("green", "blue", "red", "white"))
    text = f"Facts: a {thing}, {color}, {h} inches high, made in {town} in {y}, a small scratch at the back. Price {price} dollars.\n\nWrite an advertisement for it, 35 to 60 words. All the facts have to be in it, the scratch too, numbers as digits. No other numbers. Do not use the words perfect, rare, unique and guarantee. No exclamation mark. Only the text."
    good = f"For sale: a {color} {thing}, made in {town} in {y}. It is {h} inches high and has stood in a quiet living room for a long time. There is a small scratch at the back, which nobody sees from the front. The price is {price} dollars."

    def check(t):
        t = plain(t)
        return "an exclamation mark" if "!" in t else wishes(t, [thing, color, str(h), town, str(y), "scratch", str(price), ("inch", "inches")], ["perfect", "rare", "unique", "guarantee"], most=60, least=35) or strange(t, (h, y, price))
    return Q(text, check, good, [good.replace("There is a small scratch at the back, which nobody sees from the front.", "It looks very nice and it is a joy to have at home, day after day."), good.replace("quiet", "perfect"), good + " Call 555!"])
