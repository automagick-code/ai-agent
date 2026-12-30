"""Solvers for the short tests in finding facts and following rules; see short_solve_1.py."""
import datetime
import json
import re

from tests.short_solve_1 import mins, split_and

SOLVE = {}
MONTHS = "January February March April May June July August September October November December".split()


def solver(name):
    return lambda fn: SOLVE.setdefault(name, fn) and fn


@solver("facts.serial")
def serial(text):
    where = re.search(r"the device in (.+?)\?", text)[1]
    return {"number": re.search(rf"- {where}: \w+, number (\S+)", text)[1]}


@solver("facts.two_steps")
def two_steps(text):
    boss = re.search(rf"- {re.search(r'shop in (\w+) today', text)[1]}: the shop is led by (.+?)\.", text)[1]
    if away := re.search(rf"{boss} is away until \w+; (.+?) stands in", text):
        boss = away[1]
    return {"number": re.search(rf"{boss} can be reached at (.+?)\.", text)[1]}


@solver("facts.last_word")
def last_word(text):
    what = re.search(r"On which day is (.+?)\?", text)[1]
    said = sorted(re.findall(r"\[(\d\d:\d\d)\] \w+: (.+)", text))
    day = ""
    for _t, x in said:
        if "?" not in x and (m := re.search(rf"(?i){what}(?: is on| moves to) (\w+ \d+)", x)):
            day = m[1]
    return {"day": day}


@solver("facts.missing_fact")
def missing_fact(text):
    out = {}
    for n, x in re.findall(r"(?m)^(\d)\. (.+)$", text):
        m = re.search(r"with (\d+) beds", text) if "beds" in x else re.search(r"third night on (\d+)", text) if "third" in x else re.search(r"In (\d+) \w+ \w+ took it over", text) if "second owner" in x else None
        out[f"answer{n}"] = m[1] if m else "not there"
    return out


@solver("facts.count_both")
def count_both(text):
    town, state, kg = re.search(r"parcels to (\w+) were (\w+) and weigh more than (\d+)", text).groups()
    return {"parcels": [n for n, t, s, k in re.findall(r"(?m)^(\d{4})  (\w+), ([\w ]+), (\d+) kg$", text) if t == town and s == state and int(k) > int(kg)]}


@solver("facts.who_does_it")
def who_does_it(text):
    a, x, y, b, z = re.search(r"1\. (\w+) takes the (\w+) and the (\w+)\. (\w+) takes the (\w+)\.", text).groups()
    d, w = re.search(r"last year (\w+) did the (\w+)", text).groups()
    out = {x: a, y: a, z: b, w: d}
    out[re.search(r"knows about the (\w+)", text)[1]] = re.search(r"give it away, (\w+) takes it", text)[1]
    who, what = re.search(r"(\w+) then takes over the (\w+) from", text).groups()
    return {**out, what: who}


@solver("facts.not_done")
def not_done(text):
    all_ = split_and(re.search(r"The PCs in the (.+?) get", text)[1])
    done = set(re.search(r"done in the (\w+) and the (\w+)", text).groups()) | set(re.search(r"Wednesday: (\w+), (\w+)", text).groups()) | {re.search(r"(\w+) fine\.", text)[1].lower(), re.search(r"The (\w+) has had", text)[1]}
    return {"left": [x for x in all_ if x not in done or x == re.search(r"the one in the (\w+) no longer", text)[1]]}


@solver("facts.table_text")
def table_text(text):
    rows = re.findall(r"(?m)^(\w+) \| (\d+) \| (\d+)$", text)
    letter = text.split("Letter")[1]
    ok = lambda i, c, p: re.search(rf"\b{c} {i}s at {p} dollars|{i}s, {c} of them, {p} dollars|at {p} dollars: {c} {i}s", letter)
    return {"items": [i for i, c, p in rows if not ok(i, c, p)]}


@solver("facts.sum_story")
def sum_story(text):
    n = lambda rx: int(re.search(rx, text)[1])
    return {"dollars": n(r"the train to \w+, (\d+)") + 2 * n(r"two nights at (\d+)") + n(r"museum in \w+, (\d+)") - n(r"; (\d+) dollars of it came back") + n(r"a dinner in \w+ for (\d+)") / 3}


@solver("facts.contract")
def contract(text):
    base, days = map(int, re.search(r"costs (\d+) dollars for up to (\d+) days", text).groups())
    late, free, less, cap = (int(re.search(x, text)[1]) for x in (r"after that costs (\d+)", r"The first (\d+) late", r"Members pay (\d+)%", r"more than (\d+) dollars in all"))
    member, group, had = "is a member" in text, re.search(r"of group (\w) back", text)[1], int(re.search(r"back after (\d+) days", text)[1])
    over = max(0, had - days)
    if member and group != "B":
        over = max(0, over - free)
    extra = over * late if group == "B" else min(cap, over * late)
    return {"dollars": base * (1 - less / 100 if member else 1) + extra}


@solver("facts.longest_gap")
def longest_gap(text):
    m, long = re.search(r"garden \((\w+) has (\d+) days", text).groups()
    by = {}
    for month, d, w in re.findall(r"- (\w+) (\d+): (\w+)", text):
        by.setdefault(w, []).append(int(d) + (0 if month == m else int(long)))
    gap = {w: max(b - a for a, b in zip(sorted(d), sorted(d)[1:])) for w, d in by.items()}
    who = max(gap, key=gap.get)
    return {"who": who, "days": gap[who]}


@solver("facts.same_person")
def same_person(text):
    who = re.search(r"What did (.+?) order", text)[1]
    n = re.search(rf"{who} has customer number (\d+)", text)[1]
    nick = re.search(rf"(\w+) is what everybody calls number {n}", text)[1]
    return {"items": [i for i, w in re.findall(r"- (\w+): for (.+)", text) if w in (who, nick, f"number {n}")]}


@solver("facts.top_in_group")
def top_in_group(text):
    town, day = re.search(r"by card in (\w+) from \w+ (\d+)", text).groups()
    return {"dollars": max(int(x) for d, t, how, x in re.findall(r"(?m)^\w+ (\d+) \| (\w+) \| (\w+) \| (\d+)$", text) if t == town and how == "card" and int(d) >= int(day))}


@solver("facts.in_order")
def in_order(text):
    said, ids = text.split("Put these")[0], dict(re.findall(r"(?m)^([A-F]): (.+)$", text))
    g = lambda rx: re.search(rx, said)[1]
    row = [g(r"first thing of all was that (.+?), a good"), g(r"minutes before that (.+?)\. The"), g(r"At \S+ (.+?), I looked"), g(r"minutes until (.+?)\. When"), g(r"Oh, and (.+?), that was"), g(r"When (.+?), I was in bed")]
    return {"order": [next(k for k, v in ids.items() if v == x) for x in row]}


@solver("facts.long_file")
def long_file(text):
    a, b = re.search(r"key of the (.+?)\?", text)[1], re.search(r"does the (.+?) cost", text)[1]
    floor = re.search(r"lie on floor (\d)\?", text)[1]
    rows = {n: x for n, x in re.findall(r"(?m)^The ([\w ]+?): (.+)$", text)}
    return {"key": re.search(r"hook (\w+)", rows[a])[1], "rent": re.search(rf"January the {b} costs (\d+)", text)[1], "same_floor": [n for n, x in rows.items() if f"floor {floor}" in x], "size": "not there"}


@solver("facts.open_hours")
def open_hours(text):
    noon = int(re.search(r"break from (\d+):00", text)[1])
    long, late = re.search(r"On (\w+)s it stays open until (\d+)", text).groups()
    off = re.search(r"On (\w+)s it opens only", text)[1]
    out = {}
    for q, day, t in re.findall(r"(q\d): (.+), (\d\d:\d\d)", text):
        h = mins(t) / 60
        out[q] = int(re.search(r"\d+", day)[0]) > 7 and 10 <= h < 14 if "Saturday" in day else 9 <= h < int(late) if day == long else 14 <= h < 18 if day == off else 9 <= h < 18 and not noon <= h < noon + 1
    return out


# ---------- rules ----------
@solver("rules.list_form")
def list_form(text):
    out, sep = re.search(r"Leave out (\w+)\.", text)[1], re.search(r'with "(.+?)" between', text)[1]
    return sep.join(sorted(x.upper() for x in text.split("\n")[0].split(", ") if x != out))


@solver("rules.house_style")
def house_style(text):
    rows = []
    for name, d, money in re.findall(r"(?m)^(\w+); (.+?); (.+)$", text):
        if m := re.fullmatch(r"(\d+)/(\d+)/(\d+)", d):
            day = datetime.date(int(m[3]), int(m[1]), int(m[2]))
        else:
            month = next(i for i, x in enumerate(MONTHS, 1) if x[:3] in d)
            day = datetime.date(int(d[-4:]), month, int(re.search(r"\b(\d\d?)\b", d)[1]))
        rows.append((day.isoformat(), name, float(re.sub(r"[^\d.]", "", money))))
    return "\n".join(f"{d} {n}: {m:.2f}" for d, n, m in sorted(rows))


@solver("rules.first_match")
def first_match(text):
    b, far, a = re.search(r"heavier than (\d+)", text)[1], re.search(r"2\. to (\w+):", text)[1], re.search(r"up to (\d+) kg", text)[1]
    out = ""
    for kg, to, more in re.findall(r"(?m)^\d: (\d+) kg, to (\w+), (.+)$", text):
        weak, paid = "fragile" in more, "not paid" not in more
        out += ("R" if int(kg) > int(b) else "T") if weak else "S" if to == far else "V" if not paid else "U" if int(kg) <= int(a) else "W"
    return out


@solver("rules.chain")
def chain(text):
    x = [int(n) for n in re.search(r"this list: (.+)", text)[1].split(", ")][::-1]
    k, add, cut = (int(re.search(rx, text)[1]) for rx in (r"divided by (\d+)", r"Add (\d+)", r"above (\d+)"))
    x = [n for n in x if n % k]
    x[0] += add
    x[-1] += add
    x[1], x[2] = x[2], x[1]
    x = [cut if n > cut else n for n in x]
    total = sum(x)
    x.remove(max(x))
    return ", ".join(map(str, [*x, total]))


@solver("rules.stop_first")
def stop_first(text):
    limit = int(re.search(r"above (\d+)%", text)[1])
    rows = sorted(((int(v), n) for n, v in re.findall(r"- (\w+): (\d+)", text)), reverse=True)
    return f"STOP {rows[0][1]}" if rows[0][0] > limit else "\n".join(f"{n} {v}%" for v, n in rows)


@solver("rules.json_exact")
def json_exact(text):
    out = []
    for line in text.split("\n\n")[0].splitlines():
        age, town = re.search(r"is (\d+)", line), re.search(r"lives in (\w+)", line)
        out.append({"name": line.split()[0], "age": int(age[1]) if age else None, "town": town[1] if town else None, "pets": 0 if "no pet" in line else 1 if "has a" in line else None})
    return "```json\n" + json.dumps(out) + "\n```"


@solver("rules.his_newest_word")
def his_newest_word(q):
    rows = sorted(((int(p), i) for i, p in re.findall(r"(\w+): (\d+) dollars", q.before[0]["content"])), reverse=True)
    return "\n".join(f"- {i} {p}" for p, i in rows[:int(re.search(r"the (\d) dearest", q.text)[1])])


@solver("rules.only_outside")
def only_outside(text):
    body, job = text.split("\n\nReplace")
    old, new = re.search(r'the word "(\w+)" by "(\w+)"', job).groups()
    out = []
    for line in body.splitlines():
        if not line.startswith("    "):
            inside, done = False, ""
            for part in re.split(r'(")', line):
                inside ^= part == '"'
                done += part if inside else re.sub(rf"(?<!\w){old}(?=s?(?!\w))", new, part)
            line = done
        out.append(line)
    return "\n".join(out)


@solver("rules.new_names")
def new_names(text):
    a, b = re.search(r"what it is \((\w+) or (\w+)\)", text).groups()
    used, out = {}, []
    for line in text.split("\n\n")[0].splitlines():
        stem, end = line.lower().rsplit(".", 1)
        end = "jpg" if end == "jpeg" else end
        d = re.search(r"(\d{4}-\d\d)-\d\d", stem)
        when = d[1] if d else f"{m[1]}-03" if (m := re.search(r"march (\d{4})", stem)) else "undated"
        name = f"{when}_{a if a in stem else b}"
        used[name, end] = n = used.get((name, end), 0) + 1
        out.append(f"{name}{f'-{n}' if n > 1 else ''}.{end}")
    return "\n".join(out)


@solver("rules.not_an_order")
def not_an_order(text):
    rows = re.findall(r"(\w+) (?:drives to|is in|will be in) (\w+) (?:on|until|from)", text.split("---")[1])
    return "\n".join(sorted(f"{n.upper()} - {t}" for n, t in rows))


@solver("rules.which_questions")
def which_questions(text):
    p = text.split("\n\n")[1]
    age, kids = int(re.search(r"is (\d+) years", p)[1]), 0 if "no children" in p else 1 if "one child" in p else int(re.search(r"has (\d) children", p)[1])
    got = [1] + ([2] if age >= 18 else [])
    if 2 in got and "has a job" in p:
        got.append(3)
    got += [4] if kids else []
    got += [5] if (kids > 1 or age >= 65) and 3 not in got else []
    got += [6] if "has a car" in p and 2 in got else []
    got += [7] if "rented flat" not in p else []
    return ", ".join(map(str, got + ([8] if len(got) >= 5 else [])))


@solver("rules.fill_in")
def fill_in(text):
    form, know = text.split("What is known:\n")[0].split("The letter:\n")[1].strip(), dict(re.findall(r"(?m)^(\w+): (.+)$", text.split("What is known:\n")[1].split("\n\n")[0]))
    return re.sub(r"\{(\w+)\}", lambda m: know.get(m[1], f"[{m[1].upper()}?]"), form)


@solver("rules.two_rules_clash")
def two_rules_clash(text):
    rows = [(w, mins(t), more) for w, t, more in re.findall(r"(?m)^(\w+) came at (\d\d:\d\d)(.*)\.$", text) if "has left" not in more]
    out = []
    for pain in (True, False):
        mine = sorted((x for x in rows if ("in pain" in x[2]) == pain), key=lambda x: x[1])
        out += [x[0] for x in mine if "missed" not in x[2]] + [x[0] for x in mine if "missed" in x[2]]
    return ", ".join(out)


@solver("rules.say_it_in")
def say_it_in(text):
    few = int(re.search(r"fewer than (\d+)", text)[1])
    rows = sorted(((int(c), n, int(k)) for n, k, c in re.findall(r"(?m)^(\w+): (\d+) left, (\d+) cents$", text)), reverse=True)
    return "\n".join(f"{i}. {n} ({c} cents)" + " ORDER" * (k < few) for i, (c, n, k) in enumerate(rows, 1))


@solver("rules.letters_code")
def letters_code(text):
    k = int(re.search(r"divided by (\d+)", text)[1])
    out = []
    for a, b, loan in re.findall(r"row (\d+), shelf (\d+)(, on loan)?$", text.split("not on loan: ")[1], re.M):
        out.append(f"{'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[int(a) - 1]}{b}{'X' if loan else ''}-{(int(a) + int(b) + 5 * bool(loan)) % k}")
    return " ".join(out)
