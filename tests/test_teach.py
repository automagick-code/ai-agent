"""Teach a job (core/teach.py, his wish 12-27): what he does becomes sentences, a password never does, and the model makes a job flow of it. Windows is a stand-in."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import appdb, flows, said_orders, teach, teach_flow, teach_lesson, teach_words
from web import api_teach, api_voice


def control(type_, name="", **more):
    return {"type": type_, "name": name, "value": "", "secret": False, "near": "", "in": "", "opens": False, "rect": [], **more}


NOTE = {"id": 1, "title": "Untitled - Notepad", "program": r"C:\Windows\notepad.exe", "kind": "Notepad"}
SAVE = {"id": 2, "title": "Save As", "program": r"C:\Windows\notepad.exe", "kind": "#32770"}
WEB = {"id": 3, "title": "Sign in - Shop - Brave", "program": r"C:\x\brave.exe", "kind": "Chrome_WidgetWin_1"}
OWN = {"id": 9, "title": "Symphony", "program": r"C:\x\brave.exe", "kind": "Chrome_WidgetWin_1"}


class Eyes:
    double = .5

    def __init__(self):
        self.now, self.things, self.focus, self.begun, self.ended, self.put = NOTE, {}, None, 0, 0, None

    def open(self): pass
    def close(self): pass
    def stop(self): self.ended += 1
    def front(self): return self.now
    def windows(self): return [NOTE, OWN]
    def cursor(self): return (0, 0)
    def under(self, x, y): return self.now
    def at(self, x, y): return self.things.get((x, y))
    def focused(self): return dict(self.focus) if self.focus else None
    def place(self, where, x, y): return "at the top right"

    def start(self, put):
        self.begun, self.put = self.begun + 1, put


class Base(unittest.TestCase):
    def setUp(self):
        self.eyes = Eyes()
        self.lesson = teach_lesson.Lesson("x", self.eyes)
        self.lesson.know(NOTE)

    def click(self, xy, thing=None, button="left", at=None, up=None):
        if thing:
            self.eyes.things[xy] = thing
        at = at or time.monotonic()
        self.lesson.take({"do": "down", "at": at, "button": button, "x": xy[0], "y": xy[1], "where": self.eyes.now})
        x, y = up or xy
        self.lesson.take({"do": "up", "at": at, "button": button, "x": x, "y": y, "where": self.eyes.now})

    def key(self, vk, char="", late=0, **more):
        self.lesson.take({"do": "key", "at": time.monotonic() - late, "vk": vk, "char": char, "again": False, "ctrl": False, "alt": False, "shift": False, "win": False, **more, "where": self.eyes.now})

    def write(self, text, box):
        self.eyes.focus = box
        for c in text:
            if not box["secret"]:
                box["value"] += c
            self.key(ord(c.upper()), c)

    def lines(self):
        self.lesson.flush()
        return [teach_words.line(s) for s in self.lesson.steps]


class Seen(Base):
    def test_a_file_is_saved(self):
        self.click((10, 10), control("MenuItem", "File", opens=True))
        self.click((10, 50), control("MenuItem", "Save as"))
        self.eyes.now = SAVE
        self.lesson.window(SAVE)
        box = control("Edit", "File name")
        self.click((60, 60), box)
        self.write("Invoice May", box)
        self.key(13)
        self.assertEqual(self.lines(), ['In "Untitled - Notepad": open the menu "File".', 'In "Untitled - Notepad": choose "Save as" in the menu.', 'The window "Save As" opens.', 'In "Save As" (Notepad): type "Invoice May" into "File name".', 'In "Save As" (Notepad): press Enter.'])

    def test_two_clicks_a_drag_the_wheel_and_shortcuts(self):
        self.click((5, 5), control("ListItem", "sales.csv", **{"in": "Files"}), at=100)
        self.click((6, 5), control("ListItem", "sales.csv"), at=100.2)
        for _ in range(3):
            self.lesson.take({"do": "wheel", "at": 1, "down": True, "where": NOTE})
        self.click((9, 90), control("Button", "Send"), at=102)
        self.eyes.things[(200, 90)] = control("ListItem", "Done")
        self.click((9, 95), control("ListItem", "Task"), at=110, up=(200, 90))
        self.key(83, ctrl=True)
        self.key(40), self.key(40)
        self.assertEqual([x.split(": ", 1)[1] for x in self.lines()], ['double-click the entry "sales.csv" in "Files".', 'scroll down until "Send" can be seen.', 'click the button "Send".', 'drag the entry "Task" to the entry "Done".', "press Ctrl+S (save).", "press Down 2 times."])

    def test_no_name(self):
        self.click((1, 1), control("Image", near="Total"))
        self.click((80, 2), None)
        self.assertEqual([x.split(": ", 1)[1] for x in self.lines()], ['click the picture beside "Total".', "click the place at the top right (it has no name)."])

    def test_a_check_box_says_what_it_becomes(self):
        self.click((1, 1), control("CheckBox", "Wrap", value="off"))
        self.assertIn('switch on the check box "Wrap"', self.lines()[0])

    def test_a_program_starts_and_own_window_is_not_watched(self):
        self.lesson.window(WEB), self.lesson.window(NOTE), self.lesson.window(OWN)
        self.eyes.now = OWN
        self.click((1, 1), control("Button", "Done"))
        self.write("secret plan", control("Edit", "A remark"))
        self.assertEqual(self.lines(), ['The program Brave starts, its window is "Sign in - Shop - Brave".'])

    def test_the_box_tells_what_the_keys_can_not(self):
        box = control("Edit", "Note", value="Dear Ann, ")
        self.write("helo", box)
        box["value"] = "Dear Ann, hello"              # corrected by the program
        time.sleep(.01)
        self.assertEqual(self.lines()[0].split(": ", 1)[1], 'type "hello" into "Note".')


class Secret(Base):
    def test_a_password_is_never_kept(self):
        self.eyes.now = WEB
        user = control("Edit", "User name")
        self.write("ann", user)
        self.write("Hunter2x", control("Edit", "Password", secret=True))      # the page jumped there by itself
        self.key(9)
        self.write("4711", control("Edit", "Security code"))
        self.key(13)
        text = "\n".join(self.lines())
        for bad in ("Hunter2x", "unter", "4711"):
            self.assertNotIn(bad, repr(self.lesson.steps) + text)
        self.assertIn('type "ann" into "User name"', text)
        self.assertIn('fill the password or secret into "Password"', text)

    def test_not_sure_means_not_kept_and_asked(self):
        for box, where, late in ((control("Edit", "Box", secret=None), NOTE, 0), (control("Pane"), NOTE, 0), (None, NOTE, 0), (control("Document", "x"), {**NOTE, "program": "cmd.exe"}, 0), (control("Edit", "Box"), NOTE, 2)):
            self.eyes.now, self.eyes.focus, self.lesson.steps, self.lesson.typing = where, box, [], None
            for c in "abcq":
                self.key(ord(c.upper()), c, late)
            self.lines()
            self.assertTrue(self.lesson.steps[0]["ask"], box)
            self.assertNotIn("abcq", repr(self.lesson.steps))

    def test_the_focus_moves_on_while_he_types_the_password(self):
        self.eyes.now = WEB
        self.write("Hunt", control("Edit", "Password", secret=True))
        self.eyes.focus = control("Edit", "Search")
        for c in "er2x":
            self.key(ord(c.upper()), c)
        self.assertNotIn("er2x", "".join(self.lines()))


class Whole(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base, self.eyes = Path(tmp.name), Eyes()
        appdb.open_db(self.base)
        self.app = SimpleNamespace(base=self.base, server=SimpleNamespace(status=lambda: {"state": "off"}))
        p = mock.patch.object(teach, "eyes", lambda: self.eyes)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: teach.stop(self.base, False))

    def post(self, **body):
        out = api_teach.post(self.app, {"body": body})
        if teach_flow._busy[0]:
            teach_flow._busy[0].join(5)
            out = api_teach.view(self.app, {})
        return out

    def lesson(self):
        self.post(start="weekly report")
        self.eyes.things[(5, 5)] = control("Button", "New")
        self.eyes.put({"do": "down", "at": time.monotonic(), "button": "left", "x": 5, "y": 5, "where": NOTE})
        self.wait(lambda: teach.last()["count"] == 1)

    def wait(self, what):
        end = time.monotonic() + 5
        while not what():
            self.assertLess(time.monotonic(), end)
            time.sleep(.01)

    def test_nothing_is_watched_without_a_lesson(self):
        self.assertFalse(api_teach.view(self.app, {})["running"])
        self.assertFalse(teach.say("hello"))
        self.assertEqual(self.eyes.begun, 0)

    def test_pause_lets_go_of_the_mouse(self):
        self.lesson()
        self.post(pause=True)
        self.wait(lambda: self.eyes.ended == 1)
        self.post(pause=False)
        self.wait(lambda: self.eyes.begun == 2)

    def test_from_the_lesson_to_the_flow_without_a_model(self):
        self.lesson()
        got = api_voice.lesson({"text": "I always take the newest", "do": "", "box": "I always take the newest"}, "")
        self.assertEqual((got["text"], got["box"]), ("", ""))
        draft = self.post(stop=True)["draft"]
        self.assertEqual([x["said"] for x in draft["lines"]], [False, True])
        with self.assertRaisesRegex(ValueError, "not finished"):
            self.post(start="other")
        draft = self.post(name="weekly report", lines=draft["lines"])["draft"]
        self.assertEqual(draft["state"], "text")
        self.assertIn('click the button "New"', draft["text"])
        self.assertIn("I always take the newest", draft["text"])
        self.post(name="weekly report", keep=draft["text"])
        self.assertIsNone(teach.get(self.base))
        self.assertIn("How it works in programs", flows.listing(self.base)[0]["text"])

    def test_the_model_asks_and_writes(self):
        self.lesson()
        draft = self.post(stop=True)["draft"]
        seen = []

        def ask(question, shape, system=""):
            seen.append(question)
            if shape is teach_flow.QUESTIONS:
                return {"goal": "Makes the report.", "questions": ["Which file?"]}
            return {"steps": [{"n": 1, "do": "Click \"New\" to begin a report.", "worked": "an empty page shows", "different": "look in the menu File"}, {"n": 2, "do": "made up", "worked": "", "different": ""}]}
        with mock.patch.object(api_teach, "_ask", lambda app: ask):
            draft = self.post(name="weekly report", lines=draft["lines"])["draft"]
            self.assertEqual((draft["state"], draft["questions"][0]["q"]), ("questions", "Which file?"))
            draft = self.post(answers=["the newest"])["draft"]
        for part in ("Makes the report.", '1. In "Untitled', "It worked when: an empty page shows", "Which file? the newest"):
            self.assertIn(part, draft["text"])
        self.assertNotIn("made up", draft["text"])
        self.assertIn("the newest", seen[-1])

    def test_a_model_that_fails_leaves_the_plain_steps(self):
        lines = teach_flow.clean([{"text": "Click \"New\"."}, {"text": "Type", "ask": True, "field": ' into "Box"'}])
        draft = {"name": "x", "lines": lines}
        with mock.patch.object(teach_flow, "PIECE", 1):
            teach_flow.ask_first(self.base, draft, mock.Mock(side_effect=OSError))
            self.assertIn('into "Box"', draft["questions"][0]["q"])
            teach_flow.write(self.base, draft, mock.Mock(side_effect=OSError))
        self.assertIn("1. Click \"New\".", draft["text"])


class Voice(unittest.TestCase):
    def test_orders(self):
        for said, do, name in (("Watch me.", "teach", ""), ("I'll teach you something", "teach", ""), ("Watch me do the weekly report.", "teach", "the weekly report"), ("Done teaching", "taught", None)):
            got = said_orders.order(said)
            self.assertEqual((got["do"], got.get("name")), (do, name), said)
        for said in ("I will show you the numbers later", "watch me and learn from that"):
            self.assertIsNone(said_orders.order(said), said)
        self.assertIsNone(said_orders.order("Watch me", cursor=True))
