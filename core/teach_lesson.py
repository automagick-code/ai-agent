"""One lesson while it runs (core/teach.py): clicks, letters, keys and new windows come in, steps go out. Everything about Windows is asked through `eyes` (core/teach_eyes.py, or a stand-in in the tests)."""
from __future__ import annotations

import queue
import threading
import time

from . import teach_words as words

LATE, MOST = .4, 400                                  # seconds after which a key is too old to know its text box / steps of a lesson
_one = threading.RLock()                              # who changes the lesson: its thread, or a remark of his


class Lesson:
    def __init__(self, name: str, eyes_) -> None:
        self.name, self.eyes, self.steps, self.paused, self.wrong, self.over = name, eyes_, [], False, "", False
        self.todo: queue.Queue = queue.Queue()
        self.typing: dict | None = None               # the text box he writes in right now
        self.rest: dict | None = None                 # what stood under the mouse while it lay still: a window can be gone after the click
        self.press: dict | None = None
        self.last, self.known, self.front = time.monotonic(), {"ids": set(), "programs": set()}, 0

    # ---------- what he does ----------
    def own(self, where: dict) -> bool:
        from .hands import OWN
        return bool(OWN.match(where.get("title") or ""))

    def add(self, kind: str, text: str, where: dict | None = None, **more) -> dict:
        step = {"kind": kind, "text": text, "place": words.place(where) if where else "", "window": (where or {}).get("id"), **more}
        if len(self.steps) < MOST:
            self.steps.append(step)
        return step

    def know(self, where: dict) -> None:
        self.known["ids"].add(where["id"])
        self.known["programs"].add(where["program"])

    def window(self, where: dict) -> None:
        """A window that was not there before comes to the front."""
        if where["id"] == self.front or not where["id"] or not where["title"] or self.own(where) or where["kind"] in (*words.BARS, "Progman", "WorkerW"):
            return
        self.front = where["id"]
        if where["id"] in self.known["ids"]:
            return
        fresh = where["program"] and where["program"] not in self.known["programs"]
        self.know(where)
        self.flush()
        self.add("window", f"The program {words.program(where)} starts, its window is \"{where['title'][:100]}\"." if fresh else f"The window \"{where['title'][:100]}\" opens.")

    def take(self, e: dict) -> None:
        if e["do"] != "up" and self.own(e["where"]):
            self.flush()
            self.press = None
            return
        getattr(self, "_" + e["do"])(e)

    def _down(self, e: dict) -> None:
        self.flush()
        rest, xy = self.rest, (e["x"], e["y"])
        near = rest and max(abs(rest["xy"][0] - xy[0]), abs(rest["xy"][1] - xy[1])) <= 3 and rest["at"] > e["at"] - 1.5
        control = rest["control"] if near and rest["control"] and rest["where"]["id"] == e["where"]["id"] else self.eyes.at(*xy)
        last = self.steps[-1] if self.steps else {}
        twice = last.get("kind") == "click" and last["button"] == e["button"] == "left" and e["at"] - last["at"] <= getattr(self.eyes, "double", .5) and max(abs(last["xy"][0] - xy[0]), abs(last["xy"][1] - xy[1])) <= 5
        self.rest = None
        if twice:
            last.update(text=words.click(last["control"], "left", True, last["spot"]), at=0)
            self.press = None
            return
        if last.get("kind") == "scroll" and last["window"] == e["where"]["id"] and control and control["name"]:
            last["text"] = last["text"].rstrip(".") + f" until \"{control['name']}\" can be seen."
        spot = self.eyes.place(e["where"], *xy) if not control or not (control["name"] or control["near"]) else ""
        self.press = self.add("click", words.click(control, e["button"], False, spot), e["where"], button=e["button"], at=e["at"], xy=xy, control=control, spot=spot)

    def _up(self, e: dict) -> None:
        begun, self.press = self.press, None
        if not begun or begun["button"] != e["button"] or max(abs(begun["xy"][0] - e["x"]), abs(begun["xy"][1] - e["y"])) < 15:
            return
        to, first = self.eyes.at(e["x"], e["y"]), words.called(begun["control"], begun["spot"])
        there = words.called(to, self.eyes.place(e["where"], e["x"], e["y"]))
        begun["text"] = f"Select text with the mouse in {first}." if there == first and (to or {}).get("type") in ("Edit", "Document", "Text") else f"Drag {first} to {there}." if there != first else f"Drag with the mouse in {first}."
        begun["at"] = 0

    def _wheel(self, e: dict) -> None:
        self.flush()
        text, last = f"Scroll {'down' if e['down'] else 'up'}.", self.steps[-1] if self.steps else {}
        if last.get("kind") == "scroll" and last["window"] == e["where"]["id"]:
            last["text"] = text
        else:
            self.add("scroll", text, e["where"])

    def _key(self, e: dict) -> None:
        t = self.typing
        plain = not (e["ctrl"] or e["alt"] or e["win"])
        if plain and (e["char"] or e["vk"] == 231 or e["vk"] == 8 and t or e["vk"] == 13 and t and t["hidden"] is False and t["control"]["type"] == "Document"):
            return self.letter(e)
        name = words.keys(e)
        if t and plain and e["vk"] in (35, 36, 37, 38, 39, 40, 46):      # he moves about in the text: the box itself tells how it ends
            t["moved"] = True
            return
        if t and name == "Ctrl+V" and t["hidden"] is False:
            t["moved"] = True
            return
        self.flush()
        if not name or e["again"] and not plain:
            return
        last = self.steps[-1] if self.steps else {}
        if last.get("kind") == "key" and last["name"] == name and last["window"] == e["where"]["id"]:
            last["times"] += 1
            last["text"] = words.pressed(name, last["times"])
        else:
            self.add("key", words.pressed(name), e["where"], name=name, times=1)

    def letter(self, e: dict) -> None:
        """The letters of one text box are one step. Which box it is, is asked at each letter: a page can jump to the password by itself."""
        t, late = self.typing, time.monotonic() - e["at"] > LATE
        if t and t["hidden"] is True:                 # once a password, all is one until he leaves it
            return
        control = self.eyes.focused()
        hidden = words.secret(control, e["where"])
        if late and hidden is False and not (t and t["hidden"] is False and same(t["control"], control)):
            hidden = None                             # the box may be another one by now
        if t and (hidden is not t["hidden"] or not same(t["control"], control)):
            self.flush()
            t = None
        if not t:
            t = self.typing = {"control": control, "hidden": hidden, "keys": "", "before": None, "now": None, "moved": False, "where": e["where"], "read": 0.0}
            if hidden is False:
                now = control["value"]                # the first letter may stand there already
                t["before"] = now[:-1] if e["char"] and now.endswith(e["char"]) else now
        t["at"] = e["at"]
        if hidden is not False:
            return
        t["keys"] = t["keys"][:-1] if e["vk"] == 8 else t["keys"] + ("\n" if e["vk"] == 13 else e["char"])
        t["moved"] = t["moved"] or e["vk"] == 231     # letters another program typed for him (dictation): only the box knows them

    def look(self) -> None:
        """He stopped for a moment: how does the text box look now?"""
        t = self.typing
        if not t or t["hidden"] is not False or t["read"] > t["at"]:
            return
        control = self.eyes.focused()
        if same(control, t["control"]) and control["value"].strip() and words.secret(control, t["where"]) is False:
            t.update(now=control["value"], read=time.monotonic())

    def flush(self) -> None:
        """He leaves the text box: one sentence."""
        t = self.typing
        if not t:
            return
        self.look()
        self.typing, text = None, t["keys"]
        if t["hidden"] is False:
            if t["now"] and (t["moved"] or t["read"] > t["at"]):      # else the last letters came after the last look: then the keys count
                text = words.new_part(t["before"] or "", t["now"], t["keys"]) or text
            elif t["moved"]:
                text = ""
            if not text.strip() and not t["moved"]:
                return
        last = self.steps[-1] if self.steps else {}
        if last.get("kind") == "click" and same(last.get("control"), t["control"]) and (last["control"] or {}).get("type") in words.FIELDS and last["button"] == "left":
            self.steps.pop()                          # "click into it" is part of typing into it
        hidden = t["hidden"] if t["hidden"] is not False or text.strip() else None
        self.add("type", words.typed(t["control"], text, hidden), t["where"], ask=hidden is None, field=words.field(t["control"]))


def same(a: dict | None, b: dict | None) -> bool:
    return bool(a and b) and all(a.get(k) == b.get(k) for k in ("type", "name", "near")) or a is b is None
