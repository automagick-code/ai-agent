"""What is known about one project stands with it and goes with it (core/know.py, page Jobs, Projects)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import know, lessons, note_list, notes


class Know(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "deals").mkdir()
        (self.base / "deals" / "prices.csv").write_text("x")
        self.projects = [{"id": 4, "name": "Hardware Deal Tracker", "root_path": str(self.base / "deals")}, {"id": 5, "name": "Garden", "root_path": str(self.base)}]

    def test_old_notes_go_to_their_project_once(self):
        a = notes.add(self.base, "The hardware deal tracker looks at eBay too.")[0]["id"]
        b = notes.add(self.base, "prices.csv has a column named usd.", None)[0]["id"]
        c = notes.add(self.base, "He likes short answers about hardware.")[0]["id"]
        self.assertEqual(know.adopt(self.base, self.projects[:1]), 2)
        where = {n["id"]: n["project"] for n in notes.listing(self.base)}
        self.assertEqual(where, {a: 4, b: 4, c: None})
        notes.change(self.base, a, project=None)               # his word counts: it does not go back
        self.assertEqual(know.adopt(self.base, self.projects[:1]), 0)
        self.assertEqual(notes.block(self.base, 9).count("\n- "), 2)

    def test_all_of_it_goes_with_the_project(self):
        notes.add(self.base, "one", 4)
        notes.add(self.base, "two")
        row = lessons.put(self.base, "The price file", "prices, csv", "It is a csv file, no database.", "you", project=4)
        other = lessons.put(self.base, "Another thing", "other", "Something else that stays.", "you")
        self.assertEqual(len(note_list.view(self.base, 4)), 2)
        self.assertEqual(know.drop(self.base, 4), 2)
        self.assertEqual(([n["text"] for n in notes.listing(self.base)], [r["id"] for r in lessons.rows(self.base)]), (["two"], [other["id"]]))
        self.assertNotEqual(row["id"], other["id"])

    def test_its_job_flows_stand_in_it_alone(self):
        """His word 01-02 00:33: what belongs to a project stands only there, when nothing else uses it."""
        from core import flows, planner, timers
        from core.store import JsonStore
        root = self.base / "deals"
        (root / "workflows").mkdir()
        for name in ("scan shops", "weekly list", "by timer"):
            (root / "workflows" / f"{name}.md").write_text(f"{name}\n\n1. Do it.")
        with mock.patch.object(planner.projects, "listing", lambda: self.projects[:1]), mock.patch.object(planner, "shared", lambda base, trial: self.base / "flows"):
            flows.save(self.base, "for all", "1. Do it.")
            names = lambda rows: sorted(f["name"] for f in rows)      # noqa: E731
            self.assertEqual(names(flows.general(self.base)), ["for all"])
            self.assertEqual(names(flows.of_project(self.base, str(root))), ["by timer", "scan shops", "weekly list"])
            JsonStore(self.base / "config" / "flow_use.json").save({"tool:web_search": "weekly list"})
            timers.add(self.base, {"what": "x", "every": "days", "time": "08:00", "workflow": str(root / "workflows" / "scan shops.md")}, folder=str(root))      # its own job is no use elsewhere
            timers.add(self.base, {"what": "x", "every": "days", "time": "08:00", "workflow": str(root / "workflows" / "by timer.md")}, folder=str(self.base / "garden"))
            self.assertEqual(names(flows.general(self.base)), ["by timer", "for all", "weekly list"])
            path = next(f["path"] for f in flows.listing(self.base) if f["name"] == "scan shops")
            flows.write(self.base, path, "1. Do it better.")
            self.assertIn("better", Path(path).read_text())
            self.assertRaises(ValueError, flows.write, self.base, str(self.base / "deals" / "prices.csv"), "x")
            flows.away(self.base, path)
            self.assertFalse(Path(path).exists())

    def test_a_lesson_he_frees_stays_free(self):
        row = lessons.put(self.base, "The price file", "prices, csv", "prices.csv is a csv file.", "you", project=4)
        lessons.change(self.base, row["id"], project=None)
        rows = [{"id": 4, "folder": str(self.base / "deals")}]
        self.assertEqual((lessons.adopt(self.base, rows), lessons.rows(self.base)[0]["project"]), (0, None))


if __name__ == "__main__":
    unittest.main()
