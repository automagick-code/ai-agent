"""Short tests for writing, part 1. How well something reads no code can say; but whether all is in it that was wished, and nothing that was not, it can. Each wish in the question is one line of the checker."""
from __future__ import annotations

import re

from .bank import Q, case
from .gen import DAYS, FOODS, MONTHS, NAMES, THINGS, TOWNS, and_, has, lines, sentences, words
from .rules_1 import bare, rows_of

NUMBER = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}


def spoken(n: int) -> str:
    return NUMBER[n] if n < 20 else TENS[n // 10] + (f"-{NUMBER[n % 10]}" if n % 10 else "")


def heard(text: str) -> list[int]:
    """The numbers up to 99 that stand in it as words."""
    units, tens = {w: i for i, w in enumerate(NUMBER)}, {w: 10 * i for i, w in TENS.items()}
    found = re.findall(rf"\b(?:({'|'.join(tens)})(?:[- ]({'|'.join(NUMBER[1:10])}))?|({'|'.join(NUMBER)}))\b", text.lower())
    return [units[c] if c else tens[a] + units.get(b, 0) for a, b, c in found]


def plain(text: str) -> str:
    """Bold signs and the like away: they are no words."""
    return re.sub(r"[*_`#]+", "", bare(text)).strip()


def wishes(text: str, inside=(), not_inside=(), most: int = 0, least: int = 0, exactly: int = 0) -> str:
    """What is missing, too much or not wished. most, least: words. exactly: sentences."""
    for x in inside:                                  # a wish may be a tuple: one of these is enough
        if not any(has(text, y) for y in (x if isinstance(x, tuple) else (x,))):
            return f"missing: {x}"
    for x in not_inside:
        if has(text, x):
            return f"must not be in it: {x}"
    n = len(words(text))
    if most and n > most + 1:                         # one more or less: not everybody counts "7:30 am" alike
        return f"{n} words, at most {most}"
    if n < least - 1:
        return f"{n} words, at least {least}"
    if exactly and len(sentences(text)) != exactly:
        return f"{len(sentences(text))} sentences instead of {exactly}"
    return ""


@case("write", "short_message", 1)
def short_message(r):
    a, b, day, town, n = *r.sample(NAMES, 2), r.choice(DAYS), r.choice(TOWNS), r.randrange(2, 9)
    thing = r.choice(THINGS)
    time = f"{r.randrange(9, 19)}:{r.choice((15, 30, 45))}"
    text = f"Write a message to {a}, from {b}: the {n} {thing}s can be fetched in {town} on {day} from {time} on. Say thank you for the patience. At most 40 words. The message only."
    good = f"Hi {a}, your {n} {thing}s can be fetched in {town} on {day} from {time} on. Thank you for your patience! {b}"
    return Q(text, lambda t: wishes(plain(t), [a, b, day, town, time, (str(n), spoken(n)), f"{thing}s", ("thank", "thanks")], most=40), good, [good.replace(day, "soon"), good + " " + "We are looking forward to your visit very much indeed. " * 3])


@case("write", "for_the_ear", 2)
def for_the_ear(r):
    """An answer that is read aloud: numbers as words, no signs."""
    town, a, b, c = r.choice(TOWNS), *r.sample(range(21, 99), 2), r.randrange(3, 20)
    text = (f"This is read aloud by a voice that can not say digits and signs:\n\nTemp. in {town}: {a}°F, wind {c} mph, rain {b}%\n\nWrite it as one or two sentences for the ear: every number as a word (such as forty-two), no digits, no signs such as % or °, no short forms such as Temp., mph or F. All three values have to be in it. Only the sentences.")
    good = f"In {town} it is {spoken(a)} degrees Fahrenheit, with a wind of {spoken(c)} miles per hour. The chance of rain is {spoken(b)} percent."

    def check(t):
        t = plain(t).replace("‑", "-")
        if m := re.search(r"[\d%°/]", t):
            return f"a sign or digit: {m[0]}"
        if missing := [n for n in (a, b, c) if n not in heard(t)]:
            return f"missing: {spoken(missing[0])}"
        return wishes(t, [town, "wind", "rain", ("degrees", "degree")], ["mph", "temp", "F"]) or ("" if len(sentences(t)) <= 2 else f"{len(sentences(t))} sentences")
    return Q(text, check, good, [good.replace(spoken(a), str(a)), good.replace("miles per hour", "mph"), good.replace(f" with a wind of {spoken(c)} miles per hour", " with some wind")])


@case("write", "five_points", 2)
def five_points(r):
    """A list with a fixed shape."""
    foods, most = r.sample(FOODS, 5), r.choice((6, 7, 8))
    text = f"Write a shopping list for a friend with {and_(foods)}. Five lines, each begins with \"- \" and says in {most - 3} to {most} words what is to be looked out for when buying it. Each food stands in exactly one line, in the order given here. No heading, nothing before or after the list. The \"-\" is no word."
    good = lines(f"- Take fresh {f} from the shelf{' here' * (most - 6 > 0)}." for f in foods)

    def check(t):
        rows = rows_of(t)
        if len(rows) != 5 or not all(re.match(r"- \S", x) for x in rows):
            return f"{len(rows)} lines, or one without \"- \""
        for f, x in zip(foods, rows):
            n = len(words(plain(x[2:])))
            if not has(x, f) and not has(x, f.removesuffix("s")):
                return f"{f} is missing in its line"
            if not most - 3 <= n <= most:
                return f"{n} words: {x}"
            if other := [y for y in foods if y != f and has(x, y)]:
                return f"{other[0]} stands in the line of {f}"
        return ""
    return Q(text, check, good, ["Here is the list:\n" + good, good.replace("- ", "* "), "\n".join(good.splitlines()[::-1]), good.replace(".", " and look closely whether they are good."), "\n".join(good.splitlines()[:4])])


@case("write", "one_more_word", 3)
def one_more_word(r):
    """Lines that grow by one word each."""
    thing, town, first = r.choice(THINGS), r.choice(TOWNS), r.randrange(3, 5)
    text = f"Write five lines about an old {thing} in {town}. The first line has {first} words, and each following line exactly one word more than the line before. \"{thing}\" stands in the first line, \"{town}\" only in the last one. Only the five lines."
    pool = ["dusty", "quiet", "small", "gray", "tired", "faded"]
    good = "\n".join([f"The old {thing}" + " waits" * (first - 3)] + ["It is " + " ".join(pool[:first - 1 + i]) for i in range(3)] + [f"Nobody in {town} has " + " ".join(pool[:first])])

    def check(t):
        rows = [plain(x) for x in rows_of(t)]
        n = [len(words(x)) for x in rows]
        if n != list(range(first, first + 5)):
            return f"words in the lines: {n}"
        if not has(rows[0], thing) or not has(rows[4], town):
            return "a word is missing in its line"
        return "the town stands in another line too" if any(has(x, town) for x in rows[:4]) else ""
    return Q(text, check, good, [good.replace("It is dusty", "It is a dusty", 1), good.replace(town, "town"), "\n".join(good.splitlines()[:4])])


@case("write", "without_letter", 3)
def without_letter(r):
    """A letter that may not appear."""
    no = r.choice("cmpgw")
    a = {"w": "a day at the lake", "c": "a train that is late", "p": "a walk in the rain", "m": "a cat on a chair", "g": "a day at the lake"}[no]
    thing = r.choice([t for t in THINGS if no not in t])
    text = f"Write two sentences about {a}, together 15 to 40 words. The letter \"{no}\" (small or capital) must not appear in it anywhere. A {thing} comes up in it. Only the two sentences."
    good = {"w": "The sun is on the lake and the boat is still. I sit on the bank and read a book until the light is gone.", "c": "The train is late, and the board does not say how late. I sit down and read a book until it is here.", "p": "The rain falls on the road and on the field. I walk home slowly and listen to the water in the trees.",
            "m": "The cat sleeps on the red chair near the window. It hears the birds outside but does not even lift its head.", "g": "The lake is still and the water is cold. I sit on the bank and read a book until the sun is low."}[no].replace(". ", f" near a {thing}. ", 1)

    def check(t):
        t = plain(t)
        bad = next((x for x in words(t) if no in x.lower()), None)
        return f"\"{no}\" stands in {bad}" if bad else wishes(t, [(thing, thing + "s")], least=15, most=40, exactly=2)
    return Q(text, check, good, [good + f" {no}", good.replace(". ", ", "), " ".join(good.split()[:9]) + ". Yes."])


@case("write", "answer_all", 2)
def answer_all(r):
    """A mail with four questions: an answer to each, the one that nobody knows is not made up."""
    who, me, town = *r.sample(NAMES, 2), r.choice(TOWNS)
    price, seats, day = r.randrange(120, 480, 10), r.randrange(30, 99), r.choice(DAYS)
    text = (f"Mail of {who}: \"I would like to rent the hall in {town}. What does it cost for a day? How many seats are there? Is it free on {day}? And may dogs come in?\"\n\nWhat we know: {price} dollars a day; {seats} seats; free on {day}. About dogs nothing is known, {me} asks the owner.\n\n"
            f"Write the answer to {who}, signed by {me}: 30 to 70 words, an answer to each of the four questions, with \"{price}\" and \"{seats}\" as digits. For the dogs say that you ask the owner; use the word \"owner\". Do not use the words sorry and unfortunately. Only the mail, without a subject.")
    good = f"Hello {who},\n\nthank you for your mail. The hall costs {price} dollars for a day and has {seats} seats. It is free on {day}. Whether dogs may come in I do not know yet; I will ask the owner and tell you.\n\nBest wishes\n{me}"

    def check(t):
        t = plain(t)
        if re.match(r"(?i)subject\s*:", t):
            return "a subject"
        return wishes(t, [who, me, str(price), str(seats), day, ("dog", "dogs"), "owner"], ["sorry", "unfortunately"], most=70, least=30) or next((f"a number that nobody gave: {n}" for n in re.findall(r"\d+", t) if n not in (str(price), str(seats))), "")
    return Q(text, check, good, [good.replace("Whether dogs may come in I do not know yet; I will ask the owner and tell you.", "Dogs are welcome."), good.replace("Best", "Sorry for the wait. Best"), good.replace(str(seats), "many")])


@case("write", "initials", 2)
def initials(r):
    """The first letters of the lines make a word."""
    word = r.choice(("GARDEN", "WINTER", "BRIDGE", "MARKET", "SILVER", "CANDLE", "FOREST", "HARBOR", "POCKET", "ORANGE", "TEMPLE", "MIRROR"))
    least, most, topic = 4, r.choice((6, 7)), r.choice(("water", "wind", "snow", "light", "stone", "sand"))
    fill = {c: x for c, x in zip("ABCDEFGHIKLMNOPRSTVW", "All Birds Come Down Every Few Green High In Keep Leaves Most Now Over Past Rain Some The Very We".split())}
    good = "\n".join(f"{fill[c]} {topic} shines so bright" for c in word)
    text = f"Write a poem of {len(word)} lines about {topic}. The first letters of the lines, from top to bottom, make the word {word}. Each line has {least} to {most} words, and the word \"{topic}\" stands in at least two of them. It does not have to rhyme. Only the {len(word)} lines."

    def check(t):
        rows = [plain(x) for x in rows_of(t)]
        got = "".join((re.sub(r"^\W+", "", x) or "?")[0] for x in rows).upper()
        if got != word:
            return f"the first letters make {got}"
        if bad := [x for x in rows if not least <= len(words(x)) <= most]:
            return f"{len(words(bad[0]))} words: {bad[0]}"
        return "" if sum(has(x, topic) for x in rows) >= 2 else f"\"{topic}\" stands in too few lines"
    return Q(text, check, good, [good.replace(topic, "sea"), "\n".join(good.splitlines()[1:]), good.replace("shines so bright", "shines")])
