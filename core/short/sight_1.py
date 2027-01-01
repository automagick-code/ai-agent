"""Short tests for seeing a web page: one picture of a made-up page (catalog/short_pics, drawn by tasks/make_short_pics.py), one question with one right answer. Part 1: reading, comparing, counting, and what state a page is in. Part 2 (sight_2.py): where to press.
Only for models that can see; the others do not get them (web/short_run.py)."""
from __future__ import annotations

import functools
import json
from pathlib import Path

from .bank import Q, case
from .gen import form, low, many, number, same_set

DIR = Path(__file__).resolve().parents[2] / "catalog" / "short_pics"
PAGE = "This is a picture of a web page.\n\n"


@functools.lru_cache(maxsize=1)
def pages() -> dict:
    return json.loads((DIR / "pages.json").read_text(encoding="utf-8"))["pages"]


def truth(pic: str) -> dict:
    return pages()[pic]


def same_number(key: str, right):
    return lambda a: "" if number(a[key]) == right else f"{a[key]}, right is {right}"


def same_name(key: str, right: str):
    return lambda a: "" if low(a[key]) == low(right) else f"{a[key]}, right is {right}"


@case("sight", "price", 1, "shop")
def price(r, pic):
    """An old price that is crossed out stands beside the new one."""
    x = r.choice([i for i in truth(pic)["items"] if i["old"]])
    return Q(f"{PAGE}What does the {x['name']} cost now, in dollars?", same_number("price", x["price"]), {"price": x["price"]}, [{"price": x["old"]}], form(price="number"))


@case("sight", "cheapest", 3, "shop")
def cheapest(r, pic):
    """The cheapest one that can be bought, with enough stars: three things to look at for each."""
    items = truth(pic)["items"]
    stars = next(s for s in (5, 4, 3) if sum(i["stock"] and i["stars"] >= s for i in items) >= 2)
    can = sorted((i for i in items if i["stock"] and i["stars"] >= stars), key=lambda i: i["price"])
    rest = [i for i in items if i not in can] + can[1:]
    return Q(f"{PAGE}Which is the cheapest card that is not sold out and has {stars if stars == 5 else f'at least {stars}'} filled stars? Give its name as it stands there.", same_name("name", can[0]["name"]), {"name": can[0]["name"]}, [{"name": min(rest, key=lambda i: i["price"])["name"]}], form(name="string"))


@case("sight", "new_answers", 2, "forum")
def new_answers(r, pic):
    """A sign that is only explained at the top, and only a color."""
    rows = truth(pic)["rows"]
    right = [t["by"] for t in rows if t["new"]]
    return Q(f"{PAGE}Who wrote the threads with new answers that were not read yet? Give the names of the writers.", lambda a: "" if same_set(a["names"], right) else f"{a['names']}, right is {right}", {"names": right}, [{"names": [t["by"] for t in rows]}, {"names": right[1:]}], form(names=many("string")))


@case("sight", "most_answers", 2, "forum")
def most_answers(r, pic):
    rows = sorted(truth(pic)["rows"], key=lambda t: -t["answers"])
    same = [t["by"] for t in rows if t["answers"] == rows[0]["answers"]]
    return Q(f"{PAGE}Who wrote the thread with the most answers?", lambda a: "" if low(a["name"]) in map(low, same) else f"{a['name']}, right is {same[0]}", {"name": same[0]}, [{"name": next(t["by"] for t in rows if t["by"] not in same)}], form(name="string"))


@case("sight", "switches", 2, "settings")
def switches(r, pic):
    sw = truth(pic)["switches"]
    want = sum(s["on"] for s in sw) <= 3              # the smaller group: nobody gets it right by naming all
    right = [s["name"] for s in sw if s["on"] == want]
    return Q(f"{PAGE}Which of the switches are {'on' if want else 'off'}?", lambda a: "" if same_set(a["names"], right) else f"{a['names']}, right is {right}", {"names": right}, [{"names": [s["name"] for s in sw]}, {"names": [s["name"] for s in sw if s["on"] != want]}], form(names=many("string")))


@case("sight", "cell", 2, "table")
def cell(r, pic):
    """One number out of many that look alike."""
    t = truth(pic)
    row, col = r.randrange(3, 11), r.randrange(4)
    right = t["rows"][row][col + 1]
    return Q(f"{PAGE}What stands in the column {t['cols'][col]} for the shop {t['rows'][row][0]}?", same_number("number", right), {"number": right}, [{"number": next(v for v in (t["rows"][row - 1][col + 1], t["rows"][row - 2][col + 1]) if v != right)}], form(number="number"))


@case("sight", "share", 3, "table")
def share(r, pic):
    """Two columns have to be looked at together."""
    rows = [x for x in truth(pic)["rows"]]
    limit = sorted(x[2] for x in rows)[5]
    left = sorted((x for x in rows if x[2] > limit), key=lambda x: -x[4])
    wrong = max(rows, key=lambda x: x[4])[0]
    wrong = wrong if wrong != left[0][0] else left[1][0]
    return Q(f"{PAGE}Of the shops with more than {limit} orders, which one has the highest income?", same_name("shop", left[0][0]), {"shop": left[0][0]}, [{"shop": wrong}], form(shop="string"))


STATES = {"fine": "the page is complete", "still_loading": "the results have not come in yet", "nothing_found": "the search worked and found nothing", "server_fault": "the website has a fault", "must_sign_in": "one has to sign in first", "pictures_missing": "all is there but the pictures"}


@case("sight", "state", 2, "state")
def state(r, pic):
    """What a page tells at one glance, and its text alone often does not."""
    right = truth(pic)["kind"]
    names = r.sample(list(STATES), len(STATES))
    return Q(f"{PAGE}Somebody searched for \"lamp\" there. In what state is the page?\n" + "\n".join(f"- {n}: {STATES[n]}" for n in names), lambda a: "" if a["state"] == right else f"{a['state']}, right is {right}", {"state": right}, [{"state": next(n for n in names if n != right)}], form(state=names))


@case("sight", "second_bar", 3, "chart")
def second_bar(r, pic):
    """Only the height of a bar tells it: no number stands on it."""
    vals = truth(pic)["values"]
    order = sorted(vals, key=lambda v: -v[1])
    at, word = r.choice(((1, "second highest"), (2, "third highest"), (-2, "second lowest")))
    right = order[at][0]
    return Q(f"{PAGE}Which month has the {word} bar?", lambda a: "" if low(a["month"])[:3] == low(right)[:3] else f"{a['month']}, right is {right}", {"month": right}, [{"month": order[at - 1][0]}], form(month="string"))
