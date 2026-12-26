"""Is the place ever lost? A worker without a model (honest, lazy or lying) drives core/stack.py like the real chat does. A second, plain bookkeeping (Ref, written from STACK.md) follows every action and is compared after each.
python -B -m tests.stack_fuzz [first seed] [how many] [processes]     one seed again: tests.stack_fuzz SEED 1"""
import json
import random
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from multiprocessing import Pool

from core.stack import MANY, Stack
from core.record import size

ON = ("waiting", "open")
CLEARED = "Your chat was cleared because"


class Lost(Exception):
    pass


def flat(t):
    return re.sub(r"[\W_]+", " ", str(t).lower()).strip() or str(t)


class Ref:
    """The place as nested lists. A node: [words, state, kids, up, by, tries]"""

    def __init__(self):
        self.tops, self.at, self.over, self.missed, self.asked = [], None, False, 0, False

    def new(self, what, up, by):
        n = {"what": what, "state": "waiting", "kids": [], "up": up, "by": by, "stuck": 0, "fails": Counter(), "again": False, "halted": False, "said": [], "heard": []}
        (up["kids"] if up else self.tops).append(n)
        return n

    def go(self, n):
        for u in self.way(n):
            u["state"] = "open"
        self.at = n

    def way(self, n=None):
        n, out = n or self.at, []
        while n:
            out.append(n)
            n = n["up"]
        return out[::-1]

    def no(self, n=None):
        w = self.way(n)
        return ".".join(str(next(i for i, k in enumerate(a["kids"], 1) if k is b)) for a, b in zip(w, w[1:])) or "0"

    def down(self, n):
        while any(k["state"] in ON for k in n["kids"]):
            n = [k for k in n["kids"] if k["state"] in ON][0]
        return n

    def shut(self, n, state):
        for k in n["kids"]:
            if k["state"] in ON:
                self.shut(k, "skipped")
        n["state"] = state
        if n["up"]:
            n["up"]["heard"] = [*n["up"]["heard"], *n["heard"], *n["said"]][-12:]

    def find(self, no):
        n = self.way()[0]
        for i in [int(x) for x in no.split(".")] if no != "0" else []:
            if not 0 < i <= len(n["kids"]):
                return None
            n = n["kids"][i - 1]
        return n

    def beside(self, here, named, looks):
        """One report for several: only open ones, not above the place, with nothing open under them, with a report that says what was done and speaks of his words there."""
        for no, text in sorted(named, key=lambda x: -x[0].count(".")):
            n = self.find(no)
            if not n or n is here or any(n is u for u in self.way(here)) or n["state"] not in ON or any(k["state"] in ON for k in n["kids"]):
                continue
            wish = [w for w in [*n["said"], *n["heard"]] if w not in ("", "go on", "ANSWERED")]
            if text != FULL and (text != GOOD or wish) or any(w.startswith(("what is", "now something")) for w in wish):
                continue
            if looks is not None and not looks[no]:
                continue
            self.shut(n, "done")

    def left(self):
        return [t for t in self.tops if t["state"] == "open" and not t["halted"]]

    def onward(self, n):
        up = n["up"]
        if not up:
            if self.left():
                self.go(self.down(self.left()[0]))
            else:
                self.over = True
            return
        if self.missed >= 3:
            self.over = self.way(up)[0]["halted"] = True
            return
        i = next(i for i, k in enumerate(up["kids"]) if k is n)
        order = up["kids"][i + 1:] + up["kids"][:i]
        to = next((k for k in order if k["state"] in ON), None)
        if not to and n["by"] == "steps":
            to = next((k for k in up["kids"] if k["state"] == "not done" and not k["again"]), None)
            if to:
                to.update(again=True, stuck=2, fails=Counter())
        self.go(self.down(to or up))

    def trouble(self, n):
        n["stuck"] += 1
        if n["stuck"] >= 3:
            self.missed += n["by"] != "check"
            self.shut(n, "not done")
            self.onward(n)

    def finish(self, found, check, named=(), looks=None):
        n = self.at
        if found == "no":
            return self.trouble(n)
        if found == "yes" and check and not check[0]:
            n["fails"][check[2]] += 1
            if n["fails"][check[2]] >= 3 or sum(n["fails"].values()) >= 9:
                self.trouble(n)
            elif n["by"] != "check":
                self.go(self.new("Mend this", n, "check"))
            return
        self.shut(n, "skipped" if found == "not needed" else "done")
        self.beside(n, named, looks)
        if found == "yes":
            self.missed = 0
        self.onward(n)

    def split(self, whats):
        have = [flat(k["what"]) for k in self.at["kids"]]
        plan = {flat(k["what"]) for n in self.way() for k in [n, *n["kids"]]}
        fresh = [w for w in whats if flat(w) not in have]
        if len(whats) < 2 or len(whats) > MANY or not fresh or all(flat(w) in plan for w in whats) or len(self.way()) > 20:
            return False
        made = [self.new(w, self.at, "steps") for w in fresh]
        self.go(made[0])
        return True

    def first(self, what):
        if len(what) < 3 or len(self.way()) > 20 or any(flat(what) == flat(n["what"]) for n in self.way()):
            return False
        self.go(self.new(what, self.at, "worker"))
        return True

    def revive(self, n):
        for k in n["kids"]:
            if k["state"] == "not done":
                k.update(state="waiting", stuck=0, fails=Counter(), again=False)
            if k["state"] in ON:
                self.revive(k)

    def say(self, text):
        self.asked = True
        if self.over and self.tops and self.tops[-1]["halted"]:      # stopped after three in a row: his word goes on with it
            top = self.tops[-1]
            self.over, self.missed, top["halted"] = False, 0, False
            top["said"].append(text.strip())
            self.revive(top)
            for u in self.way(self.down(top)):
                u["state"] = "open"
            self.go(self.down(top))
            return
        if not self.tops or self.over:
            self.over, self.missed = False, 0
            self.go(self.new(text, None, "him"))
        else:
            self.at["said"].append(text.strip())

    def click(self, n):
        n = self.down(n)
        if n is self.at and not self.over:
            return False
        for u in self.way(n):
            if u["state"] not in ON or u is n:
                u.update(stuck=0, fails=Counter(), again=False)
            u.update(state="open", halted=False)
        self.over, self.missed = False, 0
        self.go(n)
        return True

    def drop(self, n):
        if not n["up"] or n["state"] not in ON:
            return False
        was = not self.over and any(x is n for x in self.way())
        self.shut(n, "skipped")
        if was:
            self.onward(n)
        return True

    def all(self):
        out, todo = [], self.tops[::-1]
        while todo:
            n = todo.pop()
            out.append(n)
            todo += n["kids"][::-1]
        return out


GARBAGE = [None, 0, 7, -1, 3.5, True, "", " ", [], {}, [[]], ["x"], {"a": 1}, "\x00\x01", "ä" * 50, "9" * 400, "((((", "\\", "\ud800", "шаг", "x" * 50000, float("inf")]


GOOD, FULL = "written and tried on a small case", "written and tried; it is blue, long, hhhhhhhhh"      # FULL speaks of what he said


class Run:
    def __init__(self, seed, most=None):
        self.r = r = random.Random(seed)
        self.window = r.choice([6000, 8000, 12000, 16000, 32000, 60000, 100000])
        self.extra = r.randint(0, self.window // 8)
        self.kind = r.choice(["honest", "honest", "lazy", "liar", "wild", "wild", "yes"])
        self.checks = r.choice(["none", "none", "random", "always", "changing", "same"])
        self.turns = most or r.choice([5, 5, 10, 10, 15, 20, 30, 60, 200])
        self.plan = r.choice([3, 3, 3, 4, 4, 5, 5, 8, 12, 12, 40, 200]) if r.random() < .7 else 0
        self.big = r.random() * .5
        self.short, self.keep = bool(most), tempfile.mkdtemp(prefix="stack_fuzz") if r.random() < .03 and not most else None
        self.last, self.n, self.names, self.ran = None, 0, 0, None
        self.s, self.ref = self.stack(), Ref()
        self.chat, self.sent, self.after = [{"role": "system", "content": "SYSTEM " + "s" * r.randint(0, self.window // 4)}], None, None
        self.trace, self.quiet, self.calls, self.looks = [], 0, 0, {}

    def stack(self):
        return Stack(keep=self.keep, window=self.window, how=lambda node: "Own instructions. " * 30 if node["id"] % 7 == 0 else "", check=None if self.checks == "none" else self.check)

    def check(self, node):
        r = self.r
        self.n += 1
        text = {"same": "Traceback\nKeyError: 'id'", "always": f"Traceback\nKeyError: {r.randint(1, 2)}", "changing": f"Error number {self.n} in part {self.n * 7}", "random": "Error: " + "z" * r.choice([5, 9000])}[self.checks]
        fine = self.checks == "random" and r.random() < .6
        said = (fine, "the tests", text)
        self.last = self.last or said
        self.looks[self.s.number(node)] = fine
        return said

    # ---------- comparing ----------
    def bad(self, why):
        raise Lost(why)

    def same(self, whole=True):
        s, f = self.s, self.ref
        if s.over != f.over:
            self.bad(f"over: {s.over}, should be {f.over}")
        if not s.over:
            if s.number(s.here) != f.no():
                self.bad(f"PLACE {s.number(s.here)}, should be {f.no()}")
            if s.path()[0]["id"] != s.kids(None)[next(i for i, t in enumerate(f.tops) if t is f.way()[0])]["id"]:
                self.bad("PLACE in another whole job")
            if any(n["state"] != "open" for n in s.path()):
                self.bad("the place or a job above it is not open")
            if any(k["state"] in ON for k in s.kids(s.here)):
                self.bad("open steps under the place: they would be lost")
        if whole:
            mine, todo = [], s.kids(None)[::-1]
            kids = {}
            for n in s.nodes:
                kids.setdefault(n["parent"], []).append(n)
            while todo:
                n = todo.pop()
                mine.append(n["state"])
                todo += kids.get(n["id"], [])[::-1]
            if mine != [n["state"] for n in f.all()]:
                self.bad("the state of a step is wrong, or a step is missing")

    def words(self, text, where, his=False):
        """Number and words of the place, and those of all jobs above it."""
        way, text = self.s.path(), " ".join(text.split())
        if f"step {self.ref.no()}" not in text:
            self.bad(f"{where}: the number is not there")
        for n in way:
            if " ".join(n["what"].split())[:40] not in text:
                self.bad(f"{where}: the words of {self.s.number(n)} are not there")

    # ---------- the chat ----------
    def fit(self):
        s, before, clears = self.s, self.chat, self.s.clears
        news = bool(s.news)
        out = s.fit(before, self.extra)
        if news and not s.over and s.clears == clears:
            self.words(out[-1]["content"], "news")
        if s.clears == clears:
            if out[:len(before)] != before:
                self.bad("text that was sent is changed")
        else:
            if out[0] != before[0]:
                self.bad("the system message is gone")
            if size(out) + self.extra > self.window * .8:
                self.bad(f"the chat does not fit after clearing: {size(out) + self.extra} of {self.window}")
            if not s.over and (len(s.path()) > 1 or s.kids(s.here)):
                self.words(out[1]["content"], "block")
            if s.over and "YOU ARE HERE" in out[1]["content"]:
                self.bad("block: a place is shown after the end")
        if size(out) + self.extra > self.window:
            self.bad("the chat is bigger than the window")
        want = []
        for m in out:
            if m["role"] == "tool":
                if not want or want.pop(0) != m["tool_call_id"]:
                    self.bad("an answer without its call")
            elif want:
                self.bad("a call without its answer")
            for c in m.get("tool_calls", ()):
                want.append(c["id"])
                if not isinstance(json.loads(c["function"]["arguments"]), dict) and before is out:
                    self.bad("arguments are no JSON")
        self.chat = list(out)

    # ---------- the worker ----------
    def name(self):
        self.names += 1
        return f"thing {self.names} " + self.r.choice(["to do", "Ä \"quoted\" \\ words", "и по-русски", "with many words " * self.r.choice([1, 20, 200])])

    def act(self):
        """One call: (name, arguments). What the reference has to do comes with it."""
        r, s, f, kind = self.r, self.s, self.ref, self.kind
        mine, x = f.no() if f.at else "0", r.random()
        finish = lambda found="yes", step=None: ("step_finished", {"step": step or mine, "looked_for": "it", "result": r.choice(["there", "7", "r" * 900, "a \"b\" \\ c"]), "found": found, **self.more(found)})
        if self.plan and not f.over and len(f.way()) == 1 and not f.at["kids"]:
            return "add_steps", {"steps": [{"what": self.name(), "alone": r.random() < .3} for _ in range(self.plan)]}
        if kind == "yes":
            return finish()
        if kind == "honest":
            if x < .35:
                return "run", {"command": "c" * r.choice([5, 3000])}
            if x < .42 and len(f.way()) < 4:
                return "add_steps", {"steps": [{"what": self.name()} for _ in range(r.randint(2, 6))]}
            if x < .5 and len(f.way()) < 12:
                return "need_first", {"what": self.name()}
            return finish("no" if x > .97 else "yes")
        if x < .12:
            return finish(step=r.choice(["1", "0", "2", "1.1", "3.2.1", "Step 2: next", "99", "#1", "", "first", mine + ".1"]))
        if x < .22:
            return finish(r.choice(["no", "not needed", "No", "partly", False, None]))
        if x < .4:
            return finish()
        if x < .5:
            return "need_first", {"what": r.choice([self.name(), self.name(), f.at["what"] if f.at else "x", "", "ab"])}
        if x < .58:
            again = [n["what"] for n in (f.at["kids"] or f.way()[-1 if len(f.way()) < 2 else -2]["kids"])] if f.at else []
            return "add_steps", {"steps": r.choice([[{"what": self.name()} for _ in range(r.randint(0, 9))], again, [*again[:2], self.name(), {"what": self.name(), "alone": "yes"}], [self.name()] * 201])}
        if x < .64:
            return "look_again", r.choice([{"call": r.randint(0, 50)}, {"step": mine}, {"step": "1.1"}, {}, {"call": "x"}, {"call": True}])
        if x < .74:
            name = r.choice(["step_finished", "add_steps", "need_first", "look_again"])
            return name, r.choice([None, [], "x", 5, {k: r.choice(GARBAGE) for k in ("step", "result", "found", "looked_for", "steps", "what", "call", "also")}, {"steps": [r.choice(GARBAGE) for _ in range(5)]}, {**finish()[1], "result": r.choice(GARBAGE)}])
        return "run", r.choice([{"command": "ls"}, {"command": "w" * r.choice([10, 100000])}, {str(i): i for i in range(r.choice([1, 300]))}, {"path": None, "x": "\x00" * 5000}])

    def more(self, found):
        """Other steps in the same report, in the forms a model writes them."""
        r, f = self.r, self.ref
        if f.over or not f.at or r.random() > .4:
            return {}
        top = f.way()[0]
        near = [f.no(n) for n in f.all()[:400] if f.way(n)[0] is top]
        named = list({no: r.choice([GOOD, GOOD, FULL, "", "done", "is done already"]) for no in [*r.sample(near, min(len(near), r.randint(1, 6))), *r.sample(["0", "77", "1.1.1.9", "2"], r.randint(0, 2))]}.items())
        return {"also": r.choice([[{"step": a, "result": b} for a, b in named], {a: b for a, b in named}, [f"{a}: {b}" for a, b in named]])}

    @staticmethod
    def pairs(also):
        if isinstance(also, dict):
            return [(a, b) for a, b in also.items() if a[:1].isdigit()]
        return [(x["step"], x["result"]) if isinstance(x, dict) else tuple(x.split(": ", 1)) for x in also if isinstance(x, dict) and "step" in x or isinstance(x, str) and ": " in x] if isinstance(also, list) else []

    def follow(self, name, args, named=()):
        """The reference does what STACK.md says about this call."""
        f, a = self.ref, args if isinstance(args, dict) else {}
        if f.over or not f.at:
            return
        text = lambda k: "" if a.get(k) is None else str(a[k]).strip()
        if name == "step_finished":
            got, mine = re.match(r"(?:step|number|no\b|\W)*(\d+(?:\.\d+)*)", text("step").lower()), f.no()
            got = got[1] if got else None
            if (got == mine or (mine == "0" and got == "1" and not f.at["kids"])) and text("result"):
                said = text("found").lower()
                f.finish("no" if said in ("no", "false") else said if said == "not needed" else "yes", self.last, named, self.looks if self.checks != "none" else None)
        elif name == "add_steps":
            rows = a.get("steps") if isinstance(a.get("steps"), list) else []
            rows = [x.get("what") if isinstance(x, dict) else x for x in rows]
            f.split([" ".join(str(x).split()) for x in rows if len(str(x or "").strip()) > 2])
        elif name == "need_first":
            f.first(" ".join(text("what").split()))

    def call(self, name, args):
        s, self.last, self.looks = self.s, None, {}
        named = self.pairs(args["also"]) if name == "step_finished" and isinstance(args, dict) and "also" in args else ()
        self.trace.append((name, str(args)[:150], self.ref.no() if self.ref.at else ""))
        if name == "run":
            got = "g" * int(self.window * 3 * self.r.choice([.3, 1, 1.5])) if self.r.random() < self.big * .3 else self.r.choice(["error: x", "ok", "\"\\\n" * 900, "\x00" * 3000, "l" * 5000])
            s.note({"name": self.r.choice(["run_command", "read_file", "edit_file"]), "arguments": json.dumps(args)}, got)
            return got
        got = s.tool(name, args)
        if name != "look_again":
            at = self.ref.at
            self.follow(name, args, named)
            if self.ref.at and self.ref.at["what"] == "Mend this" and s.here:
                self.ref.at["what"] = s.here["what"]
            self.same(len(s.nodes) < 80 or self.r.random() < .1)
            if not self.ref.over and (self.ref.at is not at or "YOU ARE HERE" in got):
                self.words(got[got.rindex("YOU ARE HERE"):] if "YOU ARE HERE" in got else got, "answer")
        return got

    def he(self):
        """He says or clicks something, or the app is started anew."""
        nudges = self.s.nudges
        r, s, f, x = self.r, self.s, self.ref, self.r.random()
        nodes = f.all()
        if x < .4:
            text = r.choice(["and make it blue", "what is 1+1?", "", "long " * 700, "h" * 9])
            self.trace.append(("say", text[:20]))
            self.chat.append({"role": "user", "content": text})
            s.say(text)
            f.say(text)
        elif x < .8 and nodes:
            n = r.choice(nodes)
            id_ = self.id(n)
            do = r.choice(["click", "click", "drop"])
            self.trace.append((do, f.no(n)))
            if getattr(s, do)(id_) != getattr(f, do)(n):
                self.bad(f"{do}: another answer")
            if s.click(9999) or s.drop(9999):
                self.bad("clicked what is not there")
        else:
            self.trace.append(("restart",))
            old, self.s = s, self.stack()
            self.s.back(json.loads(json.dumps(old.state())))
            if self.s.block() != old.block() or self.s.brief() != old.brief():
                self.bad("the place is another one after a restart")
            if self.s.nudges != nudges:
                self.bad("the reminders are counted anew after a restart")
            if r.random() < .5:
                self.chat = [self.chat[0], {"role": "user", "content": self.s.block()}]
        self.quiet = min(self.quiet, self.s.nudges)
        self.same()

    def id(self, n):
        """The same node on the other side, by its way from the top."""
        s, w = self.s, self.ref.way(n)
        at = s.kids(None)[next(i for i, t in enumerate(self.ref.tops) if t is w[0])]
        for a, b in zip(w, w[1:]):
            at = s.kids(at)[next(i for i, k in enumerate(a["kids"]) if k is b)]
        return at["id"]

    def play(self):
        r, s = self.r, self.s
        text = r.choice(["take the program apart", "find all \"bugs\" and mend them", "job " * r.randint(3, self.window // 8)])
        self.chat.append({"role": "user", "content": text})
        s.say(text)
        self.ref.say(text)
        stops = {"honest": .03, "lazy": .5, "liar": .2, "wild": .15, "yes": 0}[self.kind]
        turn = 0
        while turn < self.turns:
            turn += 1
            if r.random() < .06:
                self.he()
            self.fit()
            if self.ref.over or r.random() < stops:
                words = r.choice(["Fixed!", "", "All done.", "w" * 5000, "Which one?"])
                self.trace.append(("stops", words[:9]))
                self.chat.append({"role": "assistant", "content": words})
                f, was = self.ref, self.ref.over
                alone = not was and len(f.way()) == 1 and not f.at["kids"] and not self.s.here["clears"] and not words.endswith("?")
                back = alone and self.s.asked and self.s.here["said"] and self.s.here["log"]
                ready = not was and len(f.way()) == 1 and f.at["kids"] and words.strip() and not words.endswith("?") and not self.s.asked and not any(k["state"] in ON for k in f.at["kids"]) and not [t for t in f.left() if t is not f.at]
                if f.asked and f.at["said"] and words.strip():
                    f.at["said"][-1] = "ANSWERED"
                f.asked = False
                more = self.s.stopped(words)
                if ready:                             # every step is closed and it tells him so
                    f.shut(f.at, "done")
                    f.over = True
                if back and "Now go on with" not in more:
                    self.bad("his question in the middle of the work ended it")
                once = alone and not back and not self.s.over and more and "Is something of what the user asked for still to do" in more      # asked once whether something is left: it stays open
                if alone and not back and not once:
                    f.shut(f.at, "done")
                    f.over = not f.left()
                    if not f.over:
                        f.go(f.down(f.left()[0]))
                self.same()
                self.quiet = self.quiet + 1 if more else 0
                if self.quiet > 3:
                    self.bad("more than 3 reminders in a row")
                if more:
                    self.words(more, "reminder") if len(f.way()) > 1 or f.at["kids"] else None
                    self.chat.append({"role": "user", "content": more})
                elif r.random() < .3 and turn > 5:
                    return
                else:
                    text = r.choice(["go on", "now something else: " + self.name()])
                    self.trace.append(("say", text[:20]))
                    self.chat.append({"role": "user", "content": text})
                    self.s.say(text)
                    f.say(text)
                    self.same()
                continue
            self.quiet = 0
            calls = [self.act() for _ in range(r.choice([1, 1, 1, 2, 3, 8]))]
            ids = [f"c{turn}_{i}" for i in range(len(calls))]
            self.chat.append({"role": "assistant", "content": r.choice(["", "I go on."]), "reasoning_content": "t" * r.choice([0, 0, 20000]), "tool_calls": [
                {"id": i, "type": "function", "function": {"name": n, "arguments": json.dumps(a if isinstance(a, dict) else {})}} for i, (n, a) in zip(ids, calls)]})
            for i, (n, a) in zip(ids, calls):
                self.chat.append({"role": "tool", "tool_call_id": i, "content": self.call(n, a)})
        self.end()

    def end(self):
        """From wherever it is: a worker that only says "finished" comes to the end, and no step is left out."""
        if len(self.s.nodes) > (30 if self.short else 250):
            return
        self.trace.append(("only finished from here",))
        most = 200 + 150 * sum(n["state"] in (*ON, "not done") for n in self.s.nodes)
        while not self.s.over:
            most -= 1
            if most < 0:
                self.bad("it never ends for a worker that always says finished")
            self.call("step_finished", {"step": self.s.number(self.s.here), "result": "made", "found": "yes"})
            if len(self.s.nodes) > 6000:
                self.bad("it grows without end for a worker that always says finished")
        self.same()
        for t in self.ref.tops:
            if not self.ref.way()[0]["halted"] and not t["halted"] and any(n["state"] in ON for n in self.ref.all() if self.ref.way(n)[0] is t):
                self.bad("a step was left out")


def one(seed, most=None):
    run = Run(seed, most)
    try:
        run.play()
    except Exception as exc:
        why = str(exc) if isinstance(exc, Lost) else f"BROKE {type(exc).__name__}: {exc} line {exc.__traceback__.tb_next and tail(exc)}"
        return seed, why, len(run.trace), run
    finally:
        if run.keep:
            shutil.rmtree(run.keep, ignore_errors=True)
    return None


def tail(exc):
    t = exc.__traceback__
    while t.tb_next:
        t = t.tb_next
    return f"{t.tb_frame.f_code.co_name}:{t.tb_lineno}"


def many(job):
    first, count, until = job
    out, ran, clears = [], 0, 0
    for seed in range(first, first + count):
        if time.time() > until:
            break
        got = one(seed)
        ran += 1
        if got:
            out.append(got[:3])
    return ran, out


def main():
    first, count, procs = [int(x) for x in [*sys.argv[1:], *["0", "2000", "4"][len(sys.argv) - 1:]]]
    if count == 1:
        got = one(first)
        print(got and "\n".join([*map(str, got[3].trace[-25:]), got[1], f"window {got[3].window} {got[3].kind} checks {got[3].checks}"]))
        return
    until, t0 = time.time() + 160, time.time()
    with Pool(procs) as pool:
        done = list(pool.imap_unordered(many, [(n, min(25, first + count - n), until) for n in range(first, first + count, 25)]))
    bad = [b for _, x in done for b in x]
    print(f"{sum(n for n, _ in done)} runs, {len(bad)} bad, {time.time() - t0:.0f} s")
    kinds = {}
    for seed, why, long in bad:
        kinds.setdefault(re.sub(r"\d+(\.\d+)*", "N", why)[:110], []).append((long, seed))
    for why, seeds in sorted(kinds.items(), key=lambda x: -len(x[1])):
        print(len(seeds), why, "| shortest:", sorted(seeds)[:3])


if __name__ == "__main__":
    main()
