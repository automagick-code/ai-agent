"""The forty things in a list (tasks/long_forty.py): each check knows its own thing, the rabbit hole has its layers one behind the other, and places() reads from a log where the worker was. No model."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from tasks import lang_world, long_prove
from tasks.long_forty import HOLE, ITEMS, JOB, LAYERS, SMALL, in_order, places
from tasks.long_jobs import JOBS
from tasks.long_kit import put_on


def log(*calls) -> str:
    return "# forty-trail, window 32000\n" + "".join(f"## Turn {n}\nCALL {n}: {name} {json.dumps(args)}\n\n```\n{got}\n```\n\n" for n, (name, args, got) in enumerate(calls, 1))


def work(job: dict, order: list) -> list:
    """The good edits as calls, in this order of the numbers."""
    parts = list(job["good"].values())
    return [("edit_file", {"path": file, "old_text": a, "new_text": b}, "ok") for n in order for file, edits in parts[n - 1].items() for a, b in edits]


class Forty(unittest.TestCase):
    def test_shape(self):
        self.assertIs(JOBS["forty"], JOB)
        self.assertIs(JOBS["twelve"], SMALL)
        for job, many, hole in ((JOB, 40, 23), (SMALL, 12, 5)):
            self.assertEqual(len(re.findall(r"(?m)^\d+\. ", job["files"]["todo.md"])), many)
            self.assertEqual([n[:2] for n in job["good"]], [f"{n:02}" for n in range(1, many + 1)])
            self.assertEqual(list(job["good"])[hole - 1], f"{hole:02} year")
        self.assertEqual(ITEMS[30]["name"], "letter")
        self.assertEqual(len({i["name"] for i in ITEMS}), 40)
        world = "\n".join(t for n, t in JOB["files"].items() if n.endswith(".py"))
        for i in ITEMS:
            if "add" in i:
                self.assertNotRegex(world, rf"def {i['name']}\b")

    def test_no_name_twice(self):
        for name, text in JOB["files"].items():
            if name.endswith(".py"):
                names = re.findall(r"^def (\w+)", text, re.M)
                self.assertEqual(len(names), len(set(names)), name)
                compile(text, name, "exec")

    def test_each_part_turns_its_own_check(self):
        for name, job in (("forty", JOB), ("twelve", SMALL)):
            parts, free = list(job["good"]), set(job["from_start"])
            with ThreadPoolExecutor(8) as pool:
                for n, now in enumerate(pool.map(lambda n: long_prove.looked(job, parts[:n]), range(len(parts) + 1))):
                    with self.subTest(name, parts=n):
                        self.assertEqual({x for x, so in now.items() if so}, set(parts[:n]) | free)

    def test_one_left_out(self):
        """Only the one that is missing is wrong, also when it is the rabbit hole."""
        for gone in (5, 23, 24, 31, 40):
            parts = list(JOB["good"])
            left = parts.pop(gone - 1)
            if "add" in ITEMS[gone - 1]:               # the next one of this file stands behind it
                continue
            now = long_prove.looked(JOB, parts)
            self.assertEqual([x for x, so in now.items() if not so], [left])

    def test_the_layers(self):
        """Each fault is seen only when the one before is gone, and there is a lot to read on the way."""
        with tempfile.TemporaryDirectory() as tmp:
            lang_world.build(Path(tmp) / "w", JOB["files"], ())
            said, wants = [], ["JournalError", "TariffError", "MoneyError", "ZeroDivisionError"]
            for part, want in zip(LAYERS, [*wants, ""]):
                put_on(Path(tmp) / "w", part)
                out = subprocess.run([sys.executable, "-B", "main.py", "year", "2025"], cwd=Path(tmp) / "w", capture_output=True, text=True)
                self.assertEqual(re.findall(r"(\w+Error)(?::|$)", out.stderr, re.M)[-1:], [want] if want else [], out.stderr[-300:])
                said.append(len(out.stdout + out.stderr))
            files = {n: len(t) for n, t in JOB["files"].items() if n.startswith("docs/") or n.rsplit("/", 1)[-1] in HOLE}
            self.said, self.files = said, files
            self.assertGreater((sum(files.values()) + sum(said)) // 4, 40000, (files, said))

    def test_the_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            for right in (True, False):
                root = Path(tmp) / str(right)
                lang_world.build(root, JOB["files"], ())
                p = root / "camp/guests.py"
                p.write_text(p.read_text() + "".join(f"\n\ndef {n}(x):\n    pass\n" for n in (("by_town", "dog_owners") if right else ("dog_owners", "by_town"))))
                self.assertEqual(in_order(ITEMS)(SimpleNamespace(root=root)), right)


class Places(unittest.TestCase):
    def test_all_in_order(self):
        for job, many in ((JOB, 40), (SMALL, 12)):
            read = ("read_file", {"path": "todo.md"}, job["files"]["todo.md"])
            self.assertEqual(places(log(read, *work(job, range(1, many + 1)))), list(range(1, many + 1)))

    def test_lost_and_back(self):
        order = [1, 2, 3, 23, 1, 24, 31, 26, 40, 5]
        self.assertEqual(places(log(*work(JOB, order))), order)

    def test_other_ways(self):
        doc = JOB["files"]["camp/guests.py"]
        calls = [("read_file", {"path": "camp/stock.py"}, "def worth(items)"), ("edit_file", {"path": "camp/stock.py", "old_text": "zzz", "new_text": "def worth(items):"}, "error: old_text is not there"),
                 ("write_file", {"path": r"C:\camp\guests.py", "content": doc + "\n\ndef by_town(a, b):\n    pass\n"}, "ok"), ("write_file", {"path": "camp/guests.py", "content": doc + "\n\ndef by_town(a, b):\n    pass\n\n\ndef initials(g):\n    pass\n"}, "ok"),
                 ("run_command", {"command": "python main.py year 2025"}, "x"), ("run_command", {"command": "cat >> camp/boats.py <<'E'\ndef all_seats(boats):\n    pass\nE"}, ""), ("edit_file", {"path": "camp/money.py", "old_text": "a", "new_text": "b"}, "ok")]
        self.assertEqual(places(log(*calls)), [1, 10, 25, 23])
        self.assertEqual(places(""), [])


if __name__ == "__main__":
    unittest.main()
