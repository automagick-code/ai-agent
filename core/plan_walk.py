"""THE PLANNER AT WORK: a plan and the place-keeper (core/stack.py) are one tree. The app walks it; the planner is asked only at six moments: a coding or run step begins (is it one sitting's work?), a step is finished, a step does not work, he says something, a goal that was left open has its turn, everything is done.
It answers with changes (core/plan_change.py), they are put in here. ask(system, text, shape) -> dict: one question to the model with an empty chat, short thinking. Without an answer the work simply goes on as planned."""
from __future__ import annotations

import re
import time

from . import plan_cards as pc
from . import plan_change as change
from . import own_words, plan_parts
from . import stack as st

TO = {"": st.WAITING, "open": st.OPEN, "done": st.DONE, "not done": st.MISSED, "dropped": st.SKIPPED}
BIG = re.compile(r"\b(?:whole|entire|all|every|everything|rebuild|rewrite|port|recreate|apart|disassembl\w*|decompil\w*|hundreds?|thousands?|[1-9]\d+ (?:files|functions|pages|parts))\b", re.I)
CALM = ("coding", "write", "other")                    # work after the plan: it finds nothing out, so there is seldom news for the plan
NEWS = re.compile(r"\b(?:fail\w*|could ?n[o']t|can ?not|can't|not (?:possible|found|there|done|needed|installed|clear)|missing|blocked|denied|already|instead|also|as well|later|still|left|beside|questions?|asked?)\b", re.I)
BACK = {v: k for k, v in TO.items()}


ORDERS = re.compile(r"\b(?:please|(?:can|could|would|will) (?:you|it|we)|(?<!if i )want|need|should|shall|must|make|add|change|instead|rather|put|leave|forget|stop|skip|use|do not|don'?t|better|no,)\b", re.I)


def only_asks(text: str) -> bool:
    """A question and nothing else ("sorry quick one, what is the capital of australia? kim asks")."""
    text = " ".join(str(text).split())
    return bool(re.search(r"\?(?: \S+){0,3}$", text)) and len(text) < 200 and not ORDERS.search(text)


class Walk:
    beside = ()                                       # steps closed along with the one that is closed now (core/stack_also.py): the planner hears of all of them at once
    held = ()                                         # finished steps the planner has not heard of yet: it hears of them with the next question
    red = False                                       # steps that come later wait for him (Tools page: plan.added)

    def __init__(self, s, plan: dict, ask, known: str = "", gates=None, small: bool = False) -> None:
        self.small = small                            # small steps put in by the app (core/plan_parts.py)
        self.gates = gates                            # core/gates.py, asked by the caller before each tool
        self.s, self.plan, self.ask, self.known, self.looked, self.calls = s, plan, ask, known, False, 0
        self.top = s.here["id"]
        s.here.update(planned=True, rules=list(plan.get("rules") or []))
        s.walk = self
        self.sync()
        self.enter(s.open_under(s.get(self.top)))

    @classmethod
    def back(cls, s, kept: dict, ask, known: str = "", gates=None, small: bool = False):
        """After a restart: the tree is there already, the plan is laid beside it again."""
        w = cls.__new__(cls)
        w.s, w.plan, w.ask, w.known, w.gates, w.looked, w.calls, w.top = s, kept["plan"], ask, known, gates, bool(kept.get("looked")), int(kept.get("calls") or 0), kept["top"]
        w.small, w.held = small, list(kept.get("held") or [])
        if s.get(w.top) is None:
            return None
        s.walk = w
        return w

    def state(self) -> dict:
        self.read()
        return {"plan": self.plan, "looked": self.looked, "calls": self.calls, "top": self.top, "held": list(self.held)}

    # ---------- the plan and the tree are one ----------
    def sync(self) -> None:
        """New goals and cards get their nodes, dropped ones are closed, the order is that of the plan. What the worker made under a card stays."""
        s, order = self.s, {}
        for g in self.plan["goals"]:
            up = s.get(g.get("node")) or s.add(self.top, g["goal"], "steps", card="goal")
            g["node"] = up["id"]
            up.update(card="goal" if g.get("cards") else "later", waits_for=g.get("later") or "")
            order[up["id"]] = len(order)
            if g.get("state") == "dropped" and up["state"] != st.SKIPPED:
                s.shut(up, st.SKIPPED, "not needed any more")
            for c in g.get("cards") or []:
                node = s.get(c.get("node"))
                fresh = node is None
                if fresh:
                    node = s.add(up["id"], "", "steps", hold=self.red)
                    c["node"] = node["id"]
                order[node["id"]] = len(order)
                node["source"] = c.get("his") or node.get("source") or ""      # a test he asked for: his words stand beside it
                node.update(what=pc.words(c), card=c["card"], pick=pc.picks(c), done_when=c["done_when"], asks=plan_parts.asks(pc.words(c)))
                want = TO[c.get("state") or ""]
                if want == st.WAITING and node["state"] not in (st.WAITING, st.OPEN):      # once more
                    node.update(state=st.WAITING, result="", stuck=0, fails={}, said=[])
                elif want in (st.SKIPPED, st.MISSED) and node["state"] in (st.WAITING, st.OPEN):
                    s.shut(node, want, c.get("result") or "")
            if g.get("state") != "dropped" and any(s.get(c["node"])["state"] in (st.WAITING, st.OPEN) for c in g.get("cards") or []) and up["state"] not in (st.WAITING, st.OPEN):
                up["state"] = st.WAITING
        last, keys = {}, {}                           # what is not in the plan (his own steps, small ones) stays behind the one it stood behind
        for n in s.nodes:
            keys[n["id"]] = order.get(n["id"], last.get(n["parent"], -1) + .001)
            last[n["parent"]] = keys[n["id"]]
        s.nodes.sort(key=lambda n: keys[n["id"]])

    def edited(self, node: dict, text: str, done: str, kind: str) -> None:
        """He rewrote a step: its card says the same from now on."""
        for g in self.plan["goals"]:
            for c in g.get("cards") or []:
                if c.get("node") == node["id"]:
                    c.update(card=kind or c["card"], title=text.rstrip("."), blanks={"who": "he"} if (kind or c["card"]) == "choose" else {}, done_when=done.rstrip(".") or "it is there and was looked at")
                    node.update(what=pc.words(c), card=c["card"], pick=pc.picks(c), done_when=c["done_when"], asks=plan_parts.asks(pc.words(c)))

    def refused(self, node: dict, text: str) -> bool:
        """The worker says that this step is nothing the user asked for (fish_check.py, 12-25 23:19: it was sent back to it five times). The planner looks once. True = the plan is another one now."""
        said = self.tell(f"The worker stops at step {self.card(node)[0] if self.card(node) else self.s.number(node)} and says to the user: \"{st.cut(' '.join(text.split()), 700)}\"\nIs it right that this step, or the steps after it, are nothing the user asked for, or are done already? Then drop them. "
                         "Does the user need them all the same? Then change nothing.")
        if not said or not said["changes"]:
            return False
        if self.s.here["state"] not in (st.WAITING, st.OPEN) or not self.waiting():
            self.after(None)
        return True

    def moved(self, node: dict) -> None:
        """He dragged a step: the plan follows the tree. A card under another card is a step of that one from now on, a step beside the cards is his own."""
        s, cards = self.s, {c["node"]: c for g in self.plan["goals"] for c in g.get("cards") or []}
        goals = {g["node"]: g for g in self.plan["goals"]}
        self.plan["goals"] = [goals[n["id"]] for n in s.kids(s.get(self.top)) if n["id"] in goals]
        for id_, g in goals.items():
            if g.get("cards"):
                g["cards"] = [cards[n["id"]] for n in s.kids(s.get(id_)) if n["id"] in cards]
        if node["id"] in cards and s.get(node["parent"])["id"] not in goals:
            node.update(card="", opened_by="him")

    def read(self) -> None:
        """How the steps stand now, into the plan."""
        for g in self.plan["goals"]:
            for c in g.get("cards") or []:
                node = self.s.get(c.get("node"))
                if not node:                          # its step is gone (test "score", 12-27: the whole job broke here)
                    c["state"] = c.get("state") or "dropped"
                    continue
                c["state"] = BACK.get(node["state"], "")
                if node["result"]:
                    c["result"] = node["result"]
            up = self.s.get(g.get("node"))
            if up and g.get("cards") and g.get("state") != "dropped":
                g["state"] = "done" if up["state"] in (st.DONE, st.MISSED, st.SKIPPED) else ""
                g["result"] = up["result"]

    def card(self, node: dict | None):
        """The card a step belongs to: itself, or the one above it."""
        for up in reversed(self.s.path(node) if node else []):
            for n, g in enumerate(self.plan["goals"], 1):
                for m, c in enumerate(g.get("cards") or [], 1):
                    if c.get("node") == up["id"]:
                        return f"{n}.{m}", c
        return None

    def kind(self, node: dict | None) -> str:
        """What kind of step it is: that of the card, or of what the app put in between."""
        put = next((n for n in reversed(self.s.path(node) if node else []) if n.get("put_in")), None)
        at = self.card(node)
        return put["card"] if put else at[1]["card"] if at else ""

    # ---------- the six moments ----------
    def tell(self, happened: str, size: bool = False) -> dict | None:
        self.read()
        if self.held and not size:
            old, self.held = [(self.card(n), n) for n in map(self.s.get, self.held) if n], ()
            happened = "".join(f"Step {a[0]} is finished. Result: {n['result']}\n" for a, n in old if a) + happened
        self.calls += 1
        newer = self.plan.get("newer") or []
        since = "\n\nWHAT THE USER SAID SINCE THE FIRST MESSAGE. The newest counts: where it goes further or says something else than the first message, it takes its place\n" + "\n".join(f"- {t}" for t in newer) if newer else ""
        text = f"THE PLAN AS IT STANDS\n{change.view(self.plan)}{since}\n\nWHAT HAPPENED\n{happened}"
        began = time.monotonic()
        try:
            said = self.ask(change.system(self.known), text, change.shape())
            new, wrong = change.put_in(self.plan, said, size)
        except (OSError, ValueError, KeyError, TypeError) as exc:      # no plan is worth stopping the work
            self.s.event(f"PLANNER: no answer ({type(exc).__name__}: {exc})")
            return None
        self.plan = new
        self.s.event("PLANNER: " + change.shown(said) + (f"\nCOULD NOT PUT IN: {wrong}" if wrong else "") + f"\n[{time.monotonic() - began:.0f} s]")
        self.sync()
        return said

    def finished(self, node: dict) -> None:
        """A card was closed by the worker, the app's checks were fine."""
        at = self.card(node)
        if at and not self.looked and not self.beside and not self.waiting_cards() and not any(g.get("later") and not g.get("cards") for g in self.plan["goals"]) and not (self.gates and self.gates.fixes):
            return                                    # the last one: the look over everything comes right after it and sees its result (12-27: two questions, one behind the other, about the same thing)
        if at and at[1]["node"] == node["id"] and node["state"] in (st.DONE, st.SKIPPED):
            more = self.gates.closing() if self.gates else ""
            if more:                                  # what was mended on the way is not left to the worker's memory
                node["result"] = f"{node['result']} {more}"
            also, self.beside = [(self.card(n), n) for n in self.beside], ()
            also = "".join(f"\nDone along with it: step {a[0]}. Result: {n['result']}" for a, n in also if a and a[1]["node"] == n["id"])
            if at[1]["card"] in CALM and node["state"] == st.DONE and not more and not also and len(self.held) < 2 and not NEWS.search(node["result"]):
                self.held = [*self.held, node["id"]]      # a third of the time of the night went into such questions; of 39 that this leaves out 34 changed nothing, the other 5 said "that is done already", which the worker sees too (12-27)
                return
            self.tell(f"Step {at[0]} is finished{'' if node['state'] == st.DONE else ', it was not needed'}. Result: {node['result']}{also}")

    def waiting_cards(self) -> bool:
        return any((self.s.get(c["node"]) or {}).get("state") in (st.WAITING, st.OPEN) for g in self.plan["goals"] for c in g.get("cards") or [] if c.get("node"))

    def last(self, node: dict) -> bool:
        """Would the plan give this step up now?"""
        at = self.card(node)
        if not at or at[1]["node"] != node["id"] and not self._mends(node, at[1]):
            return False
        return len(at[1].get("tried") or []) + 1 >= change.TRIES

    def _mends(self, node: dict, card: dict) -> bool:
        return (node["opened_by"] == "check" or bool(node.get("part"))) and card["node"] in [n["id"] for n in self.s.path(node)[-3:]]

    def failed(self, node: dict, why: str) -> str:
        """A step does not work after the worker's own tries. "" = the worker goes on as usual, else what it is told."""
        at = self.card(node)
        if not at or at[1]["node"] != node["id"] and not self._mends(node, at[1]):
            return ""                                 # a piece the worker made itself: that is its own business
        number, card = at
        card.setdefault("tried", []).append(st.cut(" ".join(why.split()), 300))
        n, over = len(card["tried"]), len(card["tried"]) >= change.TRIES
        if over:
            card["result"] = st.cut(" ".join(why.split()), 300)
            self.s.shut(self.s.get(card["node"]), st.MISSED, card["result"])
        said = self.tell(f"Step {number} failed{f' for the {n}. time' if n > 1 else ''}: {why}" + ("\n" + change.GIVEN_UP.format(at=number, n=n) if over else ""))
        now = self.s.get(card["node"])
        if not over and not (said and said["changes"]) and now["state"] == st.OPEN:
            return ""
        self.enter(self.s.open_under(self.s.get(self.top))) if self.waiting() else None
        return f"Noted: that way does not work. The plan was changed: {said['means'] if said else 'this step is given up.'}\n{self.s.brief() if self.waiting() else self.after(None)}"

    def said(self, text: str) -> None:
        """He said something in the middle: the planner looks whether it changes the plan. The worker sees his words too and answers him."""
        if only_asks(text):
            return                                    # the worker answers it. As news for the plan it became a wish: a question about a price came back as a step eleven times (bikes), the time for an egg took ten steps out of the plan (trips, 12-27)
        said = self.tell(f"The user says: \"{text}\"")
        if not st.GO.match(text):                     # "Build only the questions now, and stop there" still counted a day later, against "now the points" (12-26)
            self.plan["newer"] = [*(self.plan.get("newer") or []), st.cut(" ".join(text.split()), 400)][-6:]
        if said and said["changes"] and self.s.here["state"] not in (st.WAITING, st.OPEN) and self.waiting():
            self.enter(self.s.open_under(self.s.get(self.top)))

    def waiting(self) -> bool:
        return any(k["state"] in (st.WAITING, st.OPEN) for k in self.s.kids(self.s.get(self.top)))

    def after(self, node: dict | None) -> str:
        """A step of the plan is closed: the next place, in the order of the plan. Goals are closed by the app, nobody has to say it twice."""
        s, top = self.s, self.s.get(self.top)
        if node and node.get("part"):                 # the next small one; the last one closes what they belong to
            up = s.get(node["parent"])
            nxt = next((k for k in s.kids(up) if k["state"] in (st.WAITING, st.OPEN)), None)
            if nxt:
                s.go_to(nxt)
                return s.brief()
            done = [k for k in s.kids(up) if k["state"] == st.DONE and k["result"]]
            s.shut(up, st.DONE if done else st.SKIPPED, st.cut(" ".join(k["result"] for k in done), st.RESULT) or "not needed")
            if up.get("put_in"):                      # it was put in between: back to where he was
                s.go_to(s.get(up["parent"]))
                return s.brief()
            self.finished(up)
        while True:
            for g in s.kids(top):
                cards = s.kids(g)
                if cards and g["state"] in (st.WAITING, st.OPEN) and all(c["state"] not in (st.WAITING, st.OPEN) for c in cards):
                    s.shut(g, st.DONE, st.cut("; ".join(c["result"] for c in cards if c["state"] == st.DONE and c["result"])[-st.RESULT:], st.RESULT) or "done")
            nxt = next((g for g in s.kids(top) if g["state"] in (st.WAITING, st.OPEN)), None)
            if nxt is None and not self.looked:
                self.looked = True
                self.tell(change.LAST)
                if self.waiting():
                    continue
            if nxt is None:
                s.go_to(top)
                return s.brief()
            if not s.kids(nxt):                       # it was left open until now
                goal = next(((n, g) for n, g in enumerate(self.plan["goals"], 1) if g["node"] == nxt["id"]), None)
                if goal and not nxt.get("asked_for_steps"):
                    nxt["asked_for_steps"] = True
                    self.tell(f"It is the turn of goal {goal[0]}, it was left open until now ({goal[1].get('later')}). Give it its steps.")
                    if s.kids(nxt) or s.get(nxt["id"])["state"] not in (st.WAITING, st.OPEN):
                        continue
            if self.sized(s.open_under(nxt)):
                continue                              # it was cut into parts: the first of them is looked at now
            self.enter(s.open_under(nxt))
            return s.brief()

    def enter(self, node: dict) -> None:
        """To a step; when it is one that always goes the same way, its small steps are put in first."""
        at = self.card(node)
        if self.small and at and at[1]["node"] == node["id"] and not node.get("parted") and not self.s.kids(node):
            node["parted"], small = True, plan_parts.parts(node.get("card") or "", node["what"], self.s.get(self.top)["what"])
            if small and self.had(plan_parts.name(node["card"])):
                node["short"], small = plan_parts.AGAIN.get(plan_parts.name(node["card"]), ""), []
            elif small and node["card"] == "coding" and any(c.get("his") and not c.get("state") for g in self.plan["goals"] for c in g.get("cards") or []):
                small = []                            # his own test is a step that comes: no "run it" of the app before it
            node = self.put_parts(node, small) or node
        for one in (node, self.s.get(node["parent"]) if node.get("part") else None):      # his own words beside the planner's: it saw only a short report on his list
            if one and one.get("card") and one["card"] != "goal" and not one.get("source") and (c := self.card(one)):
                one["source"] = own_words.beside(c[1]["title"], self.s.lists, "\n".join([self.s.get(self.top)["what"], *(self.plan.get("newer") or [])]))
        self.s.go_to(node)

    def had(self, name: str) -> bool:
        """Did this set of small steps come in this job already?"""
        return any(n.get("set") == name for n in self.s.nodes if self.s.path(n)[0]["id"] == self.top)

    def put_parts(self, node: dict, words: list) -> dict | None:
        made = [self.s.add(node["id"], w, "app", part=True, asks=n == 0 and words[0].startswith("Is "), makes=w.startswith(plan_parts.MAKE)) for n, w in enumerate(words)]
        if made:
            node["parted"], node["set"] = True, plan_parts.name(node.get("card") or "")
            self.s.event(f"THE APP put {len(made)} small steps under {self.s.number(node)}")
        return made[0] if made else None

    def between(self, what: str, kind: str) -> str:
        """The worker is about to do something that has steps of its own (an install on the way): they are put in here, then it goes back."""
        up = self.s.add(self.s.here["id"], what, "app", put_in=True, card=kind)
        self.s.go_to(self.put_parts(up, plan_parts.parts(kind, what)))
        return self.s.brief()

    def sized(self, node: dict) -> bool:
        """The planner leaves a giant step standing when it only gets news (4 of 6 times, 12-25); asked for the size alone it cut it every time and left small ones alone. True = the plan is another one now."""
        at = self.card(node)
        if not at or at[1]["node"] != node["id"] or at[1]["card"] not in ("coding", "run") or at[1].get("sized"):
            return False
        at[1]["sized"] = True
        cards = [c for g in self.plan["goals"] for c in g.get("cards") or []]
        if sum(c.get("sized") == "fits" for c in cards) >= 2 and not BIG.search(at[1]["title"]):      # 88 such questions in the night of 12-26, one of them found a giant ("disassemble the program", the first one asked)
            return False
        said = self.tell(change.TURN.format(at=at[0]), size=True)
        if not (said and said["changes"]):
            for g in self.plan["goals"]:              # tell() has put a new plan in the place of the old one
                for c in g.get("cards") or []:
                    if c.get("node") == node["id"]:
                        c["sized"] = "fits"
            return False
        return True
