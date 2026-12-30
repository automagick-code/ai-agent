"""The box beside the chat stays short, however much was done (core/activity_short.py)."""
import unittest

from core import activity_short


def row(id_, tool, what="", subject="", ok=True, level=0, seen=0, why=(), **files):
    return {"id": id_, "tool": tool, "what": what, "subject": subject, "ok": ok, "tags": [], "files": files, "level": level, "seen": seen, "why": [{"code": c} for c in why]}


class Short(unittest.TestCase):
    def test_it_never_gets_long(self):
        rows = [r for n in range(300) for r in (row(n, "browser", "pressed", f"www.shop{n % 9}.com"), row(n, "run_command", "dir", ok=n % 2 == 0), row(n, "write_file", made=[f"C:\\p\\f{n}.txt"]))]
        got = activity_short.of(rows)
        self.assertEqual([x["name"] for x in got["lines"]], ["Files", "Websites", "Commands"])
        self.assertEqual(got["lines"][0]["says"], "300 new")
        self.assertEqual(got["lines"][1]["says"], "9")
        self.assertEqual(got["failed"], 150)

    def test_helpers_it_took_away_are_left_out(self):
        got = activity_short.of([row(2, "delete", gone=["C:\\p\\x.py", "C:\\p\\old.doc"]), row(1, "write_file", made=["C:\\p\\x.py"])])
        self.assertEqual(got["lines"][0]["says"], "1 deleted: old.doc")

    def test_red_goes_together_and_seen_is_gone(self):
        got = activity_short.of([row(3, "delete", level=2, why=["gone_other"]), row(2, "delete", level=2, why=["gone_other"]), row(1, "delete", level=2, seen=1, why=["send"])])
        self.assertEqual([(x["n"], x["ids"]) for x in got["look"]], [(2, [3, 2])])


if __name__ == "__main__":
    unittest.main()
