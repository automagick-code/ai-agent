"""Solvers for the short tests in writing, tools and coding; see short_solve_1.py. The programs here are written another way than those in core/short."""
import datetime
import json
import re

from tests.short_solve_1 import split_and

SOLVE = {}
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()


def solver(name):
    return lambda fn: SOLVE.setdefault(name, fn) and fn


def say(n):
    n = int(n)
    return UNITS[n] if n < 20 else TENS[n // 10] + ("-" + UNITS[n % 10] if n % 10 else "")


# ---------- writing ----------
@solver("write.short_message")
def short_message(text):
    a, b, rest = re.search(r"message to (\w+), from (\w+): the (.+?)\. Say", text).groups()
    return f"Dear {a},\nthank you for your patience. The {rest}.\nRegards, {b}"


@solver("write.for_the_ear")
def for_the_ear(text):
    town, f, w, rain = re.search(r"Temp\. in (\w+): (\d+)°F, wind (\d+) mph, rain (\d+)%", text).groups()
    return f"It is {say(f)} degrees in {town}, the wind blows at {say(w)} miles an hour, and the chance of rain is {say(rain).replace('-', ' ')} percent."


@solver("write.five_points")
def five_points(text):
    foods = split_and(re.search(r"a friend with (.+?)\. Five", text)[1])
    return "\n".join(f"- {f.title()}: look for good ones" for f in foods)


@solver("write.one_more_word")
def one_more_word(text):
    thing, town, n = re.search(r"an old (\w+) in (\w+)\. The first line has (\d) words", text).groups()
    return "\n".join([f"{thing} " + "old " * (int(n) - 1)] + ["very " * (int(n) + i) for i in (1, 2, 3)] + [f"{town} " + "sleeps " * (int(n) + 3)])


@solver("write.without_letter")
def without_letter(text):
    no = re.search(r'The letter "(\w)"', text)[1]
    pool = [w for w in "the old sun is red and a blue boat drifts on still water near green hills that shine bright at noon".split() if no not in w]
    return " ".join(pool[:12]).capitalize() + " " + re.search(r"A (\w+) comes up", text)[1] + ". " + " ".join(pool[:9]).capitalize() + "."


@solver("write.answer_all")
def answer_all(text):
    who, me = re.search(r"Mail of (\w+)", text)[1], re.search(r"signed by (\w+)", text)[1]
    price, seats, day = re.search(r"know: (\d+) dollars a day; (\d+) seats; free on (\w+)", text).groups()
    return f"Dear {who}, one day in the hall costs {price} dollars. There are {seats} seats, and on {day} nobody else has asked for it, so it is free. About dogs I have to ask the owner first; you will hear from me soon. Kind regards, {me}"


@solver("write.initials")
def initials(text):
    topic, word, least = re.search(r"lines about (\w+)\. .+? make the word ([A-Z]+)\. Each line has (\d)", text).groups()
    pool = {w[0]: w for w in "About Below Calm Deep Even Far Gray Here In Kind Low Mild Now Over Pale Rivers Slow The Vast Wild".split()}
    return "\n".join(f"{pool[c]} {topic} " + "flows " * (int(least) - 2) for c in word)


@solver("write.shorter")
def shorter(text):
    n = re.search(r"in (\w+), which .+ in (\d+) by a teacher whose name was (\w+), .+?(\d+) rooms\. .+?(\d+) clocks.+?(\d+) paintings.+?costs (\d+) dollars.+?Last year (\d+) people", text).groups()
    return f"The museum in {n[0]} was opened in {n[1]} by {n[2]}, a teacher. It has {n[3]} rooms with {n[4]} clocks and {n[5]} paintings. A ticket costs {n[6]} dollars, a school class pays nothing. Last year {int(n[7]):,} people came."


@solver("write.sorted_notes")
def sorted_notes(text):
    under = {"in the morning": "Opening", "cooking": "Kitchen", "in the evening": "Closing"}
    rows = [(under[w], x) for x, w in re.findall(r"(?m)^- (.+) \(([\w ]+)\)$", text)]
    return "```markdown\n" + "\n".join(f"## {h}\n\n" + "\n".join(f"- {x.capitalize()}." for k, x in rows if k == h) + "\n" for h in ("Opening", "Kitchen", "Closing")) + "```"


@solver("write.make_table")
def make_table(text):
    rows = [(n, t, k, "yes" if p == "paid already" else "no") for n, t, k, p in re.findall(r"(\w+) comes from (\w+) and brings (\d+) things?, ([\w ]+)\.", text)]
    rows += [(n, t, k, "yes" if p == "is here" else "no") for t, n, k, p in re.findall(r"From (\w+): (\w+), (\d+) things, the money ([\w ]+)\.", text)]
    return "|Name|Town|Things|Paid|\n|:--|---|--:|---|\n" + "\n".join("|" + "|".join(r) + "|" for r in sorted(rows))


@solver("write.three_letters")
def three_letters(text):
    return "\n\n---\n\n".join(f"Dear {w}, I hope that you are well and that the week is kind to you. May I remind you of the {n} dollars? It would be nice to have them by {d}." for w, n, d in re.findall(r"(\w+): owes (\d+) dollars, to be paid until (\w+)", text))


@solver("write.talk")
def talk(text):
    a, b = re.search(r"between (\w+), who sells .+?, and (\w+), who", text).groups()
    n, price = int(re.search(r"(\d) lines, ", text)[1]), re.search(r'"(\d+ dollars)"', text)[1]
    said = [f"I want {price} for it."] + ["Hmm, let me think."] * (n - 2) + ["Will you take less?"]
    return "\n".join(f"**{(a, b)[i % 2]}:** {x}" for i, x in enumerate(said))


@solver("write.both_sides")
def both_sides(text):
    x, n, y, m = re.search(r"buying a ([\w ]+?) for (\d+) dollars or a ([\w ]+?) for (\d+) dollars", text).groups()
    return f"What should it be? A {x} is fun and costs {n} dollars. A {y} is a joy too, at {m} dollars. So, if money counts, take the {x if int(n) < int(m) else y}."


@solver("write.not_known")
def not_known(text):
    thing, color, h, town, y, price = re.search(r"Facts: a (\w+), (\w+), (\d+) inches high, made in (\w+) in (\d+), .+ Price (\d+) dollars", text).groups()
    return f"A {color} {thing} is looking for a new home. It was made in {town} in {y} and is {h} inches high. At the back there is a small scratch, to be honest about it. Who wants to have it for {price} dollars may write to us at any time of the day."


# ---------- tools ----------
def call(name, /, **args):
    return {"text": "", "calls": [{"name": name, "args": args}]}


@solver("tools.read_part")
def read_part(q):
    a, b, f = re.search(r"lines (\d+) to (\d+) of (.+)\.$", q.text).groups()
    return call("read_file", path=f.replace("/", "\\"), start_line=int(a), end_line=int(b))


@solver("tools.search_not_read")
def search_not_read(q):
    folder, word = re.search(r"files of (\S+) (\w+) is called", q.text).groups()
    return call("search_files", path=folder + "/", text=word + "(")


@solver("tools.remind_once")
def remind_once(q):
    today, n, at, who = re.search(r"(\d{4}-\d\d-\d\d)\. Remind me in (\d+) days at (.+?) to call (\w+)", q.text).groups()
    return call("timer", what=f"call {who}", do="remind", date=str(datetime.date.fromisoformat(today) + datetime.timedelta(days=int(n))), time=at)


@solver("tools.every_week")
def every_week(q):
    off, a, b, folder = re.search(r"except (\w+), .+? at (\S+) and .+? at (\S+), .+? files in (\S+) and", q.text).groups()
    return call("timer", what=f"new files in {folder}?", do="work", times=[b, a], weekdays=[d for d in ("Friday", "Thursday", "Wednesday", "Tuesday", "Monday") if d != off])


@solver("tools.edit_second")
def edit_second(q):
    part, new = re.search(r"limit of (\w+) to (\d+)", q.text).groups()
    file = json.loads(q.before[1]["tool_calls"][0]["function"]["arguments"])["path"]
    shown = [re.sub(r"^\d+: ", "", x) for x in q.before[2]["content"].splitlines()]
    at = shown.index(f"[{part}]")
    old = "\n".join(shown[at:at + 3])
    return call("edit_file", path=file, old_text=old, new_text=re.sub(r"limit = \d+", f"limit = {new}", old))


@solver("tools.put_back")
def put_back(q):
    word = re.search(r"the (\w+) one", q.text)[1]
    return call("undo", path=next(p for p in re.findall(r"C:\S+?\.txt", q.before[0]["content"]) if word in p))


@solver("tools.ask_the_db")
def ask_the_db(q):
    town, least = re.search(r"customers in (\w+) .+? more than (\d+) dollars", q.text).groups()
    return call("query_database", path="C:\\work\\shop.db", sql=f"WITH s AS (SELECT customer_id AS c, SUM(dollars) AS total FROM orders WHERE cancelled = 0 GROUP BY customer_id) SELECT name, total FROM s, customers WHERE id = c AND town = '{town}' AND total > {least} ORDER BY 2 DESC;")


@solver("tools.no_tool")
def no_tool(q):
    return {"text": f"The archive has {re.search(r'zip  (\d+ MB)', q.before[2]['content'])[1]}.", "calls": []}


@solver("tools.which_one")
def which_one(q):
    a, b = re.search(r"folder (\w+), one in the folder (\w+)", q.before[-1]["content"]).groups()
    return {"text": f"Which one is wrong, that of {a} or that of {b}?", "calls": []}


@solver("tools.move_some")
def move_some(q):
    y, to = re.search(r"bills of (\d+) to (\S+)\. Nothing", q.text).groups()
    folder = re.search(r"in (\S+)\?", q.before[0]["content"])[1]
    return call("move_files", files=[f"{folder}/{n}" for n in q.before[2]["content"].splitlines() if n.startswith(f"bill_{y}") and n.endswith("pdf")], to=to + "/")


@solver("tools.after_the_error")
def after_the_error(q):
    who, new = re.search(r"(\w+) has moved to (\w+)\.", q.before[0]["content"]).groups()
    line = next(x[3:] for x in q.before[2]["content"].splitlines() if who in x)
    return call("edit_file", path="C:/work/people.md", old_text=line, new_text=re.sub(r": \w+,", f": {new},", line))


@solver("tools.newest_log")
def newest_log(q):
    names = re.findall(r"run_\d\d-\d\d-\d{4}\.log", q.before[2]["content"])
    return call("read_file", path="C:/work/logs/" + max(names, key=lambda n: (n[10:14], n[7:9], n[4:6])))


@solver("tools.right_door")
def right_door(q):
    url = re.search(r"https://\S+?(?=,)", q.text)
    return call("web_search", query=f"shop that repairs old things in {re.search(r'shop in (\w+)', q.text)[1]}") if not url else call("browser", op="open", url=url[0]) if "logged in" in q.text else call("web_fetch", url=url[0])


@solver("tools.half_past")
def half_past(q):
    h, part, what = re.search(r"in (\w+) and (\w+ \w+) hours to (.+)\.", q.text).groups()
    return call("timer", what=what.capitalize(), do="remind", in_minutes=60 * UNITS.index(h) + {"a half": 30, "a quarter": 15, "three quarters": 45}[part])


@solver("tools.tidy_rule")
def tidy_rule(q):
    keep = re.search(r'files with "(\w+)"', q.before[0]["content"])[1]
    return call("delete", paths=[f"C:\\work\\tmp\\{n}" for n, mb in re.findall(r"(\S+)  (\d+) MB", next(m["content"] for m in q.before if m["role"] == "tool")) if n.endswith(".tmp") and int(mb) > 100 and keep not in n])
