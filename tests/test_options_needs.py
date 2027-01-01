"""Settings that count only with another one (core/options_needs.py): every name and every answer in the list exists, and the delete tool works in a chat without a log."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import options, options_needs, permissions, plan_parts, runner, undo


class Needs(unittest.TestCase):
    def test_every_name_and_answer_is_there(self):
        all_ = {s["id"]: s for _g, _t, items in options.GROUPS for s in items}
        for id_, on in options_needs.NEEDS.items():
            self.assertIn(id_, all_)
            for up, answers in on:
                known = [c[0] for c in all_[up]["choices"]] if all_[up]["type"] == "choice" else [True, False]
                self.assertTrue(set(answers) <= set(known), (id_, up))
                self.assertLess(len(answers), len(known), (id_, up))

    def test_no_ring(self):
        for id_ in options_needs.NEEDS:
            seen = [id_]
            while seen[-1] in options_needs.NEEDS:
                seen.append(options_needs.NEEDS[seen[-1]][0][0])
                self.assertEqual(len(seen), len(set(seen)))

    def test_the_page_gets_them(self):
        items = {s["id"]: s for g in options.page({})["groups"] for s in g["items"]}
        self.assertEqual(items["idle.from"]["needs"], [["idle.when", ["night"]]])
        self.assertNotIn("needs", items["idle.when"])


class WithoutALog(unittest.TestCase):
    def test_delete_works(self):
        for chat, set_ in (("try1", {}), ("5", {"activity.on": False}), ("5", {})):
            with tempfile.TemporaryDirectory() as d:
                base = Path(d)
                (base / "work").mkdir()
                (base / "work" / "a.txt").write_text("x")
                app = SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda set_=set_: {"agent": {**set_, "file.outside.delete": "yes"}}))
                access = permissions.Access(app, chat)
                access.writable = lambda p: Path(p)
                run = runner.Runner(base, access, undo.Changes(base, chat), said=lambda: [])
                said = run.execute("delete", {"path": str(base / "work" / "a.txt"), "why": "done"})
                self.assertIn("Deleted", said, (chat, set_))
                self.assertFalse((base / "work" / "a.txt").exists())


class WholeStep(unittest.TestCase):
    def test_the_step_is_not_cut_in_the_middle(self):
        words = "Write a script called organize_photos.py that copies (never moves) each image into photos/<year>/, or photos/<year>/summer/ when the month is 6, 7 or 8, and photos/no_date/ when the day is not known"
        parts = plan_parts.parts("coding", words)
        self.assertIn("photos/no_date/", str(parts))
