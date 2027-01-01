"""Solvers for the short tests by sight. They read the question and what stands on the picture (pages.json), and reckon in another way than the case does."""
import re

from core.short.sight_1 import truth

SOLVE = {}


def solver(name):
    def keep(fn):
        SOLVE[name] = fn
        return fn
    return keep


def spot(t, key):
    x, y, w, h = t["at"][key]
    return {"x": round((x + w * .4) / 1.28), "y": round((y + h * .6) / .8)}


@solver("sight.price")
def price(q):
    name = re.search(r"does the (.+?) cost", q.text)[1]
    return {"price": [i["price"] for i in truth(q.picture)["items"] if i["name"] == name][0]}


@solver("sight.cheapest")
def cheapest(q):
    least, best = int(re.search(r"(\d) filled", q.text)[1]), None
    for i in truth(q.picture)["items"]:
        if i["stock"] and i["stars"] >= least and (best is None or i["price"] < best["price"]):
            best = i
    return {"name": best["name"].lower()}


@solver("sight.new_answers")
def new_answers(q):
    return {"names": sorted(t["by"] for t in truth(q.picture)["rows"] if t["new"])}


@solver("sight.most_answers")
def most_answers(q):
    return {"name": max(truth(q.picture)["rows"], key=lambda t: t["answers"])["by"]}


@solver("sight.switches")
def switches(q):
    want = "switches are on?" in q.text
    return {"names": sorted(s["name"] for s in truth(q.picture)["switches"] if s["on"] is want)}


@solver("sight.cell")
def cell(q):
    col, shop = re.search(r"column (\w+) for the shop (\w+)", q.text).groups()
    t = truth(q.picture)
    return {"number": {r[0]: dict(zip(t["cols"], r[1:])) for r in t["rows"]}[shop][col]}


@solver("sight.share")
def share(q):
    limit, best = int(re.search(r"more than (\d+)", q.text)[1]), ("", 0)
    for name, _v, orders, _r, income in truth(q.picture)["rows"]:
        if orders > limit and income > best[1]:
            best = (name, income)
    return {"shop": best[0]}


@solver("sight.state")
def state(q):
    return {"state": truth(q.picture)["kind"]}


@solver("sight.second_bar")
def second_bar(q):
    vals, word = {v: m for m, v in truth(q.picture)["values"]}, re.search(r"the (\w+ \w+) bar", q.text)[1]
    order = sorted(vals)
    return {"month": vals[order[{"second highest": -2, "third highest": -3, "second lowest": 1}[word]]][:3]}


@solver("sight.press_box")
def press_box(q):
    return spot(truth(q.picture), "box " + re.search(r"into the box (\w+)", q.text)[1])


@solver("sight.press_reply")
def press_reply(q):
    return spot(truth(q.picture), "reply " + re.search(r"thread by (\w+)", q.text)[1])


@solver("sight.press_away")
def press_away(q):
    return spot(truth(q.picture), "close")


@solver("sight.press_pin")
def press_pin(q):
    return spot(truth(q.picture), "pin " + re.search(r"pin of (\w+)", q.text)[1])


@solver("sight.numbers")
def numbers(q):
    return {"number": truth(q.picture)["numbers"]["buy " + re.search(r"puts the (.+?) into", q.text)[1]]}
