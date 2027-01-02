"""The tool "computer": the model works in any Windows program with mouse and keyboard. Windows itself stands in core/desktop.py.
Controls come first (Windows names them, each gets a number), a place on the screen second. A picture is looked at by one question beside the chat, so no picture ever fills the chat.
The user always wins: when he touches mouse or keyboard it waits until he has been quiet for a while and then goes on (his word, 12-25 16:20); when he holds Esc, everything stops. Password boxes, this app's own window and his own browser (his_browser.py) are never touched; only the tab of the job is, with the rules of his_hands.py."""
from __future__ import annotations

import base64
import json
import os
import random
import re
import time
import urllib.request

from . import asker, his_browser, his_hands, live, manner, pointer, program_rules, turns, typist
from .policy import Never, NotRun

OWN = re.compile(r"^(?:Symphony|Local Agent)\b")
DULL = {"Pane", "Group", "Custom", "Thumb", "Separator", "ScrollBar", "TitleBar", "Window", "Image"}
MOST, WAIT = 120, .35
_view: dict = {}                                      # chat -> {"id", "rect", "controls"}: what the numbers of the last look mean
WAYS = ("any", "hands", "natural")                      # Instant / Mouse and keyboard / Natural, as the settings call them
_way: dict = {}                                       # chat -> what he said there last
_NATURAL = re.compile(r"\bnatural[- ](?:mode|speed|typing|mouse|movements?|setting|way)\b|\b(?:use|in|on|to|with|it|this|that|mouse|keyboard),? natural(?=\s*(?:[.,;:!?]|$|and\b|in\b|on\b|with\b|for\b|please\b))"
                      r"|\b(?:typ(?:e|ing)|click(?:ing)?|mov(?:e|ing)|do|use|work)\b[^.!?\n]{0,60}\bnaturally\b", re.I)
_HANDS = re.compile(r"\b(?:with|using|use|through|via|by) (?:only |just )?(?:the |my |your )?(?:mouse|keyboard|m/kb|kb/m)\b|\bmouse (?:and|&|\+|/) ?(?:the )?keyboard\b", re.I)
_NOT = re.compile(r"\b(?:without|not|no|don'?t use|do not use|never use)\s+(?:\w+\s+){0,3}(?:mouse|keyboard|m/kb)\b|\b(?:not|no) (?:in |the |use )*natural[- ](?:mode|speed|typing|mouse|way)\b", re.I)
port_of = [None]                                      # the port of the loaded model, set by web/api_agent.py


def heard(chat: str, text: str) -> str:
    """His own words choose the way, for this chat until he says something else. The app reads them, the model is not asked."""
    text = str(text or "")
    way = "any" if _NOT.search(text) else "natural" if _NATURAL.search(text) and (_HANDS.search(text) or re.search(r"\b(?:computer|pc|screen|window|program|click|type|typing|mouse|keyboard|open|mode)\b", text, re.I)) else "hands" if _HANDS.search(text) else ""
    if way:
        _way[chat] = way
    return way


class Stopped(ValueError):
    pass


def look_at(png: bytes, question: str, kind: str = "png", what: str = "a picture of a window on a PC") -> dict:
    """One question about a picture, beside the chat. x and y in thousandths, so it does not matter how big the picture is."""
    port = port_of[0]
    if not port:
        raise ValueError("no model is loaded")
    text = (f"This is {what}.\n{question}\n\nanswer: in a few plain sentences, only what is to be seen. x, y: when the question is about one thing in the picture, its middle, "
            "x from 0 (left edge) to 1000 (right edge), y from 0 (top) to 1000 (bottom); else -1.")
    shape = {"type": "object", "properties": {"answer": {"type": "string"}, "x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["answer", "x", "y"]}
    body = {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": f"data:image/{kind};base64," + base64.b64encode(png).decode()}}, {"type": "text", "text": text}]}],
            "max_tokens": 1500, "temperature": 0, "stream": False, "chat_template_kwargs": {"enable_thinking": False}, "response_format": {"type": "json_schema", "json_schema": {"name": "seen", "schema": shape}}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers=asker.headers(), method="POST")
    with urllib.request.urlopen(request, timeout=180) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])


class Paused(Exception):
    """He used his PC in the middle of an action."""


QUIET, LONGEST = 15, 1800                             # seconds without his input before it goes on; so long it waits for that at most
TOUCH = {"focus", "look", "see", "click", "double", "right", "drag", "scroll", "type", "key", "password"}      # these bring a window to the front or use mouse and keyboard


class Hands:
    def __init__(self, desk, chat: str = "", sleep=time.sleep, eyes=look_at, way: str = "hands", quiet: float = QUIET, access=None) -> None:
        self.asks = False
        self.access, self.guard = access, None        # guard: when it works in the tab of the job in his browser
        self.quiet, self.sent = quiet, 0              # sent: clicks and keys of this action that are out already
        self.d, self.chat, self.sleep, self.eyes, self.at = desk, chat, sleep, eyes, None
        self.usual = way if way in WAYS else "any"
        self.how = manner.Manner({}, getattr(access, "opt", None), _way.get(chat, ""), self.usual)      # how it moves and types; anew for each window
        self.way = self.how.way

    # ---------- the user wins ----------
    def free(self) -> None:
        if self.d.escape():
            raise Stopped("STOPPED: the user holds Esc. Do nothing more on the screen; ask him how to go on.")
        if self.at and self.d.cursor() != self.at or self.idle() < self.quiet:
            raise Paused()

    def idle(self) -> float:
        asked = getattr(self.d, "idle", None)
        return asked() if asked else 1e9

    def wait(self) -> float:
        """Until he has not touched mouse and keyboard for a while."""
        waited, place = 0.0, self.d.cursor()
        still = self.quiet if self.at and place != self.at else 0.0      # he moved the mouse: from now on
        self.at = None
        while (left := max(still, self.quiet - self.idle())) > 0:
            if waited >= LONGEST:
                raise Stopped("STOPPED: the user has been working at his PC for half an hour. Do nothing more on the screen; tell him how far it is.")
            live.say(f"{turns.PC}. It goes on {self.quiet:.0f} seconds after your last input")
            self.sleep(min(left, 1))
            waited, still = waited + min(left, 1), max(0.0, still - 1)
            if live.stopped() or self.d.escape():
                raise Stopped("STOPPED: the user stopped it. Do nothing more on the screen; ask him how to go on.")
            if (now := self.d.cursor()) != place:
                place, still = now, self.quiet
        return waited

    def go(self, x: int, y: int) -> None:
        """There in small steps: some programs miss a pointer that jumps, and he can follow it (core/pointer.py)."""
        for a, b, rest in pointer.path(self.d.cursor(), (x, y), self.how("path"), self.how("pace")):
            self.d.move(a, b)
            self.at = self.d.cursor()
            self.sleep(rest)
            self.free()

    def direct(self, w: dict, c: dict, text: str | None = None) -> bool:
        """Pressed or filled in through Windows itself, without mouse and keyboard, also in a window that lies behind. False = this control can not do that: then the mouse."""
        act = getattr(self.d, "act", None)
        if self.way != "any" or not act or self.guard or c.get("secret") or not c.get("on", True):
            return False
        self.at = None
        self.free()
        return act(w["id"], c, text)

    # ---------- which window, which control ----------
    def window(self, wish: str = "") -> dict:
        rows, wish = self.d.windows(), str(wish or "").strip().lower()
        if not wish:
            known = _view.get(self.chat, {}).get("id")
            found = next((w for w in rows if w["id"] == known), None)      # never just the one in front: that may be anything, also what he is writing in
            found = found or his_hands.window(self.access, self.d)
        else:
            found = next((w for w in rows if w["title"].lower() == wish), None) or next((w for w in rows if wish in w["title"].lower()), None)
        if not found:
            raise ValueError(f"There is no window {wish!r}. Open now: " + "; ".join(w["title"][:60] for w in rows[:20]) if wish else "Say which window (window: a part of its title). op windows lists them.")
        if OWN.match(found["title"]):
            raise ValueError("That is this app's own window. It is not touched.")
        self.guard = his_hands.of(self.access, self.d, found["id"])
        if self.access and not self.guard and not self.asks and program_rules.of(self.access.base, name := program_rules.name(self.program(found["id"]))) == "never" and name not in getattr(self.access, "asked_for", ()) and f"program.{name}" not in (getattr(self.access, "over", None) or {}):
            raise Never(f"{name} is switched off in the user's list of programs. Name that window in the call, then he is asked.", [f"program.{name}"], f"mouse and keyboard in {name}")
        if not self.guard and self.his(found["id"]):
            raise ValueError(his_browser.say(bool(self.access and self.access.opt("browser.on"))))
        if self.access:                               # what is set apart for this program or website
            self.how = manner.Manner(manner.of(self.access.base, self.program(found["id"]), str(getattr(self.guard, "host", "") or ""), bool(self.guard)), self.access.opt, _way.get(self.chat, ""), self.usual, manner.said_text(self.access))
            self.way = self.how.way
        return found

    def program(self, id_: int) -> str:
        return str(getattr(self.d, "program", lambda i: "")(id_) or "")

    def his(self, id_: int) -> bool:
        """The user's own browser, whatever its window is called. The agent's own one is not his."""
        program = getattr(self.d, "program", None)
        return bool(program and his_browser.is_browser(program(id_)))

    def front(self, w: dict) -> None:
        if self.d.active() != w["id"]:
            if not self.d.focus(w["id"]):
                self.sleep(.3)
                if self.d.active() != w["id"]:
                    raise ValueError(f"Windows did not bring {w['title'][:60]!r} to the front. The user can click on it once.")
            self.sleep(.15)

    def control(self, w: dict, on) -> dict:
        """on: a number of the last look, or the name of a control."""
        view, text = _view.get(self.chat) or {}, str(on).strip()
        if view.get("id") != w["id"]:
            view = self.see_controls(w)
        elif self.guard:                              # a page changes under the same window: the numbers of the last look must still mean the same
            old, view, n = view["controls"], self.see_controls(w), int(text) - 1 if text.isdigit() else -1
            if 0 <= n < len(old) and (n >= len(view["controls"]) or old[n]["name"] != view["controls"][n]["name"]):
                raise ValueError("The page changed since the last look. Use op look again.")
        rows = view["controls"]
        if text.isdigit() and 0 < int(text) <= len(rows):
            c = rows[int(text) - 1]
        else:
            same = [c for c in rows if c["name"].strip().lower() == text.lower()] or [c for c in rows if text and text.lower() in c["name"].lower()]
            if len(same) > 1:                         # a field and the words in front of it have the same name
                same = [c for c in same if c["type"] != "Text"] or same
            if len(same) != 1:
                raise ValueError(f"{'Nothing' if not same else f'{len(same)} controls'} here {'is' if not same else 'are'} called {text!r}. Use op look and give the number.")
            c = same[0]
        now, was = self.d.rect(w["id"]), view["rect"]
        dx, dy = now[0] - was[0], now[1] - was[1]     # the window was moved since
        return {**c, "rect": [c["rect"][0] + dx, c["rect"][1] + dy, c["rect"][2] + dx, c["rect"][3] + dy]}

    def see_controls(self, w: dict) -> dict:
        rows = [c for c in (self.guard.controls() if self.guard else self.d.controls(w["id"])) if isinstance(c, dict) and c.get("rect")]
        rows = [{**c, "name": " ".join(str(c.get("name") or "").split()), "value": str(c.get("value") or "")} for c in rows]
        rows = [c for c in rows if c["type"] not in DULL and (c["name"] or c["value"] or c["type"] in ("Edit", "Document", "ComboBox", "CheckBox"))]
        out = []
        for c in rows:                                # a text that only repeats the button it stands on
            if not (c["type"] == "Text" and out and out[-1]["name"] == c["name"]):
                out.append(c)
        _view[self.chat] = {"id": w["id"], "title": w["title"], "rect": self.d.rect(w["id"]), "controls": out[:MOST]}
        return {**_view[self.chat], "all": len(out)}

    def spot(self, w: dict, args: dict, x: str = "x", y: str = "y", on: str = "on") -> tuple[int, int, str]:
        if args.get(on) not in (None, ""):
            c = self.control(w, args[on])
            if not c.get("on", True):
                raise ValueError(f"{c['type']} {c['name']!r} is grey: it can not be used now.")
            return *pointer.spot(c, self.how("spot")), f"{c['type']} {c['name'] or c['value']!r}"
        if args.get(x) is None or args.get(y) is None:
            raise ValueError("Where? Give on (a number of the last look, or a name), or x and y.")
        a, b = int(args[x]), int(args[y])
        left, top, right, bottom = self.d.rect(w["id"])
        if not (left <= a < right and top <= b < bottom):
            raise ValueError(f"{a},{b} is outside of the window ({left},{top} to {right},{bottom}).")
        return a, b, f"{a},{b}"

    def after(self, said: str) -> str:
        self.sleep(WAIT)
        now = self.d.title(self.d.active())
        return f"{said} In front now: {now[:100]!r}."

    # ---------- what it can do ----------
    def do(self, args: dict) -> str:
        op = str(args.get("op") or "").strip().lower()
        run = getattr(self, f"op_{op}", None)
        if not run:
            raise ValueError("op is one of: " + ", ".join(n[3:] for n in dir(self) if n.startswith("op_")))
        if op not in TOUCH:
            return run(args)
        if op in ("click", "type") and self.access:
            self.window(args.get("window"))           # its own way there
        waited, self.sent = self.wait() if self.way != "any" or op not in ("click", "type") else 0.0, 0
        for _ in range(20):
            try:
                said = run(args)
                return said + (f" (It waited {waited:.0f} seconds, the user was using his PC. Things may stand elsewhere now.)" if waited else "")
            except Paused:
                began = self.sent
                waited += self.wait()
                if began:                             # half of it is out: done once more it would be there twice
                    return (f"PAUSED in the middle: the user used his PC, it waited {waited:.0f} seconds. {began} clicks or keys of this action were out already. He is quiet now. "
                            "Look at the window first (op look), then do only what is still missing.")
        raise Stopped("STOPPED: the user used his PC again and again in between. Ask him how to go on.")

    def op_windows(self, args: dict) -> str:
        front = self.d.active()
        return "\n".join(f"- {w['title'][:110]}{' (in front)' if w['id'] == front else ' (minimized)' if w['small'] else ''}" for w in self.d.windows() if not OWN.match(w["title"]) and (not self.his(w["id"]) or his_hands.has_tab(self.access))) or "No window is open."

    def op_focus(self, args: dict) -> str:
        w = self.window(args.get("window"))
        self.front(w)
        _view[self.chat] = {"id": w["id"], "title": w["title"], "rect": self.d.rect(w["id"]), "controls": self.see_controls(w)["controls"]}
        return f"In front now: {w['title'][:100]!r}."

    def op_look(self, args: dict) -> str:
        w = self.window(args.get("window"))
        self.front(w)
        view = self.see_controls(w)
        r = view["rect"]
        lines = [f"{n} {c['type']} {c['name'][:80]!r}" + (f" = {c['value'][:120]!r}" if c["value"] and c["value"] != c["name"] else "") + ("" if c.get("on", True) else " (grey)")
                 + (" (password box: op password)" if c.get("secret") else "") + (" <- cursor" if c.get("focus") else "") for n, c in enumerate(view["controls"], 1)]
        more = view["all"] - len(lines)
        return (f"Window {w['title'][:100]!r}, from {r[0]},{r[1]} to {r[2]},{r[3]}\n" + ("\n".join(lines) if lines else "This program names no controls. Use op see with a question, it gives you places.")
                + (f"\n[{more} more left out]" if more > 0 else "") + ("\nWhat has no name (a picture, a coloured field) is not in this list: op see with a question finds it." if lines else ""))

    def op_see(self, args: dict) -> str:
        w = self.window(args.get("window"))
        if self.guard:
            self.guard.picture()
        self.front(w)
        r = self.d.rect(w["id"])
        whole = self.d.whole()
        r = (max(r[0], whole[0]), max(r[1], whole[1]), min(r[2], whole[2]), min(r[3], whole[3]))
        try:
            got = self.eyes(self.d.shot(r), str(args.get("question") or "What is to be seen in this window?")[:600])
        except (OSError, KeyError, ValueError) as exc:
            raise ValueError(f"The picture could not be looked at ({str(exc)[:120]}). Perhaps the loaded model can not see pictures. Use op look.") from None
        x, y = got.get("x", -1), got.get("y", -1)
        where = f" (at x {r[0] + (r[2] - r[0]) * x // 1000}, y {r[1] + (r[3] - r[1]) * y // 1000})" if 0 <= x <= 1000 and 0 <= y <= 1000 and (x or y) else ""
        return f"{got.get('answer')}{where}"

    def click(self, args: dict, button: str = "left", times: int = 1) -> str:
        w = self.window(args.get("window"))
        if button == "left" and times == 1 and args.get("on") not in (None, ""):
            c = self.control(w, args["on"])
            if self.direct(w, c):
                return self.after(f"Pressed {c['type']} {c['name'] or c['value']!r} in {w['title'][:60]!r} directly, without the mouse.")
        self.free()                                   # he may be working in another window while a button was tried without the mouse
        self.front(w)
        x, y, name = self.spot(w, args)
        self.go(x, y)
        if OWN.match(self.d.title(self.d.under(x, y))):
            raise ValueError("This app's own window lies over that place. Move one of the two first.")
        if self.his(self.d.under(x, y)) and not (self.guard and self.d.under(x, y) == w["id"]):
            raise ValueError("A browser window lies over that place. Move one of the two first.")
        if self.guard:
            self.guard.press(x, y) if button == "left" else self.guard.refuse("The right mouse button")
        for _ in range(times):
            self.sent += 1
            self.d.button(button, True)
            self.sleep(random.uniform(.05, .13) if self.how("path") == "natural" else .04)
            self.d.button(button, False)
            self.sleep(.06)
        return self.after(f"{'Double click' if times > 1 else 'Click' if button == 'left' else 'Right click'} on {name}.")

    def op_click(self, args: dict) -> str:
        return self.click(args)

    def op_double(self, args: dict) -> str:
        return self.click(args, times=2)

    def op_right(self, args: dict) -> str:
        return self.click(args, "right")

    def op_drag(self, args: dict) -> str:
        w = self.window(args.get("window"))
        self.front(w)
        x, y, name = self.spot(w, args)
        a, b, there = self.spot(w, args, "to_x", "to_y", "to")
        if self.guard:
            self.guard.press(x, y)
            self.guard.press(a, b)
        self.go(x, y)
        self.sent += 1
        self.d.button("left", True)
        try:
            self.sleep(.1)
            self.go(a, b)
            self.sleep(.1)
        finally:
            self.d.button("left", False)
        return self.after(f"Dragged {name} to {there}.")

    def op_scroll(self, args: dict) -> str:
        w = self.window(args.get("window"))
        self.front(w)
        if args.get("on") not in (None, "") or args.get("x") is not None:
            self.go(*self.spot(w, args)[:2])
        else:
            r = self.d.rect(w["id"])
            self.go((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        steps = max(-30, min(30, int(args.get("amount") or -3)))
        for _ in range(abs(steps)):
            self.sent += 1
            self.d.wheel(1 if steps > 0 else -1)
            self.sleep(.03)
            self.free()
        return self.after(f"Scrolled {'up' if steps > 0 else 'down'} {abs(steps)}.")

    def op_type(self, args: dict) -> str:
        text = str(args.get("text") or "")
        if args.get("clipboard") is True:
            from . import clipboard
            text = clipboard.paste()[:20_000]
        if not text:
            raise ValueError("The clipboard has no text." if args.get("clipboard") is True else "text is empty.")
        self.window(args.get("window"))               # how it types there
        slow = args.get("slow") is True
        how = self.how.typing(str(args.get("style") or ("natural" if slow else "")), args.get("speed") or (6 if slow else None), str(args.get("new_line") or ""), args.get("letters") is True)
        if args.get("on") not in (None, ""):
            c = self.control(self.window(args.get("window")), args["on"])
            if c.get("secret"):
                raise ValueError("That is a password box. You never type there: op password puts in the one the app keeps for this program; else the user types it.")
            box = self.window(args.get("window"))
            if how is None and not c.get("value") and c["type"] in ("Edit", "ComboBox", "Document") and self.direct(box, c, text):
                return self.after(f"Filled {len(text)} characters into {c['type']} {c['name']!r} directly, without the keyboard.")
            self.click(args)
            self.sent = 0                             # the click may be done once more, the letters not
        w = self.window(args.get("window"))
        self.free()
        self.front(w)
        if self.guard:
            self.guard.write(text)
        elif his_browser.address(text) and re.search(r"(?:explorer|searchhost|searchapp|startmenuexperiencehost)\.exe$", getattr(self.d, "program", lambda i: "")(w["id"]), re.I):
            raise ValueError("That would open it in the user's own browser. " + his_browser.say(bool(self.access and self.access.opt("browser.on"))))
        done = self.write(text, w["id"], how)
        return self.after(f"Typed {done} characters{', letter by letter' if how else ''}{' from the clipboard' if args.get('clipboard') is True else ''}.")

    def belongs(self, args: dict) -> tuple[dict, dict, dict]:
        """(window, password box, the kept login) for op password. The program decides, not what its window says."""
        from . import logins
        w = self.window(args.get("window"))
        if self.guard:
            raise ValueError("For a website: the tool browser, op password.")
        c = self.control(w, args.get("on") or "")
        if not c.get("secret"):
            raise ValueError("That is no password box. Say its number from the last look (it says: password).")
        program = program_rules.name(self.program(w["id"]))
        return w, c, logins.find(self.access.base, program or "?", str(args.get("text") or ""))

    def op_password(self, args: dict) -> str:
        from . import logins
        w, _c, row = self.belongs(args)
        self.click({"window": w["title"], "on": args.get("on")})
        self.sent = 0
        self.free()
        self.front(w)
        self.write(logins.text_of(row), w["id"], self.how.typing())
        logins.change(self.access.base, row["id"], used=time.time())
        return self.after(f"The kept password for {row['name']} is in the box. You do not see it.")

    def write(self, text: str, id_: int, how: tuple | None = None) -> int:
        """how: (seconds for a letter, what a new line is), core/typist.py; None: at once. Some programs drop letters that come at once."""
        self.at = self.d.cursor()
        for n, c in enumerate(text.replace("\r\n", "\n")):
            if n % 5 == 0:
                self.free()
                if self.d.active() != id_:
                    raise Stopped(f"STOPPED after {n} characters: another window came to the front ({self.d.title(self.d.active())[:80]!r}).")
            self.sent += 1
            if c == "\n" and how:
                typist.line(self.d, how[1])
            elif c in "\n\t":
                code = 13 if c == "\n" else 9
                self.d.key(code, True)
                self.d.key(code, False)
            else:
                self.d.char(c)
            self.sleep(typist.rest(c, how[0]) if how else .004)
        return len(text)

    def op_key(self, args: dict) -> str:
        from .desktop import KEYS
        w = self.window(args.get("window"))
        self.front(w)
        self.at = self.d.cursor()
        said = []
        for combo in re.split(r"[\s,]+(?=\S)", str(args.get("keys") or "").strip()):
            names = [k for k in re.split(r"\+(?=.)", combo.lower()) if k]
            codes = [KEYS.get(k) for k in names]
            if not codes or None in codes:
                raise ValueError(f"{combo!r} is no key I know. Like this: ctrl+s, enter, alt+f4, f5, down. Several after each other with blanks between.")
            if {91, 76} <= set(codes) or {17, 18, 46} <= set(codes):
                raise ValueError("That locks the PC; only the user does this.")
            self.free()
            if self.guard:
                self.guard.key(names)
            self.sent += 1
            for code in codes:
                self.d.key(code, True)
            for code in reversed(codes):
                self.d.key(code, False)
            said.append(combo)
            self.sleep(.05)
        return self.after(f"Pressed {' '.join(said)}.")

    def op_wait(self, args: dict) -> str:
        """Until a window with this title is there, or this text in the window it works in."""
        text, end = str(args.get("text") or "").strip().lower(), max(1, min(120, int(args.get("seconds") or 10)))
        if not text:
            self.sleep(end)
            return self.after(f"Waited {end} seconds.")
        t = 0.0
        while True:
            hit = next((w["title"] for w in self.d.windows() if text in w["title"].lower()), None)
            known = _view.get(self.chat, {}).get("id")
            if not hit and known in [w["id"] for w in self.d.windows()]:
                hit = next((c["name"] for c in self.d.controls(known) if text in f"{c.get('name')} {c.get('value')}".lower()), None)
            if hit:
                return f"It is there: {hit[:120]!r}."
            if t >= end:
                return f"After {end} seconds there is still nothing with {text!r}."
            self.free()
            self.sleep(1)
            t += 2                                    # looking takes about a second too


_desk = None


_spared: dict = {}                                    # timed job -> True: it was told once that it needs no mouse in the browser


def tool(args: dict, chat: str = "", way: str = "any", quiet: float = QUIET, access=None) -> str:
    h = Hands(_the_desk(), chat, way=way, quiet=quiet, access=access)
    if access and chat.startswith("timer-") and chat not in _spared and str(args.get("op") or "").strip().lower() in TOUCH and h.idle() < quiet and site(access, args):
        if len(_spared) > 200:                        # once for each job: does it need the mouse after all, it waits for it as before
            _spared.clear()
        _spared[chat] = True
        raise NotRun("The user is at his PC, so mouse and keyboard are his now, and this step would have to wait for them. In your browser tab you need neither: tool browser, op look, scroll, click and fill work there while he does something else.")
    return h.do(args)


def _the_desk():
    global _desk
    if _desk is None:
        from .desktop import Desktop
        _desk = Desktop()
    return _desk


def rule(access, args: dict) -> tuple[str, str]:
    """(allow, ask, never or "", the program) for the window a step is about."""
    if str(args.get("op") or "").strip().lower() in ("windows", ""):
        return "", ""
    try:
        h = Hands(_the_desk(), access.chat_id, access=access)
        h.asks = True                                 # he is asked because of it, so it is not refused here
        program = program_rules.name(h.program(h.window(args.get("window"))["id"]))
    except Never:
        raise
    except (ValueError, OSError):                     # no such window: the step itself says so
        return "", ""
    listed = program_rules.of(access.base, program)
    return "ask" if listed == "never" else listed, program      # off for this program: he is asked


def lost(access, args: dict) -> str:
    """Why this step has no window to work in, "" = it has one, or needs none. Then there is nothing to ask him: the model has to say which one."""
    if str(args.get("op") or "").strip().lower() not in TOUCH or os.name != "nt" and _desk is None:
        return ""
    try:
        Hands(_the_desk(), access.chat_id, access=access).window(args.get("window"))
    except (Never, NotRun):
        return ""                                     # said in its own place
    except (ValueError, OSError) as exc:
        return str(exc)
    return ""


def site(access, args: dict) -> str:
    """The website, when this step is in the tab of the job in his browser, else ""."""
    if str(args.get("op") or "").strip().lower() in ("windows", "") or not his_hands.has_tab(access):
        return ""
    h = Hands(_the_desk(), access.chat_id, access=access)
    try:
        h.window(args.get("window"))
    except NotRun:
        raise
    except (ValueError, OSError):                     # no such window: the step itself says so
        return ""
    return str(h.guard.host) if h.guard else ""


def password_card(access, args: dict) -> dict | None:
    """What he is asked before a kept password goes into a program; None = he said that this one needs no question (page Passwords)."""
    w, _c, row = Hands(_the_desk(), access.chat_id, access=access).belongs(args)
    return {"summary": f"Wants to type the password you keep for {row['name']}{' (' + row['user'] + ')' if row.get('user') else ''} into the window {w['title'][:80]!r}", "detail": "The model does not see it.", "wait": access.opt("answers.wait")} if row.get("ask", True) else None
