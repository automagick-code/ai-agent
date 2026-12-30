"""The files of the extension's worker share one space for names: the same const or let in two of them, and none of it starts (12-29: `line`)."""
import re
import unittest
from collections import Counter
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "extension"


class Worker(unittest.TestCase):
    def test_no_name_stands_twice(self):
        main = (DIR / "worker.js").read_text(encoding="utf-8")
        files = ["worker.js", *re.findall(r'^importScripts\("([^"]+)"\)', main, re.M)]
        self.assertGreater(len(files), 2)
        names = []
        for f in files:
            for line in (DIR / f).read_text(encoding="utf-8").splitlines():
                if m := re.match(r"(?:const|let|class) (.+)", line):
                    names += re.findall(r"(?:^|, )([\w$]+) ?=", re.sub(r"[({\[].*", "", m[1])) or re.findall(r"^[\w$]+", m[1])
                elif m := re.match(r"(?:async )?function\*? ([\w$]+)", line):
                    names.append(m[1])
        self.assertIn("ours", names)
        self.assertEqual([n for n, c in Counter(names).items() if c > 1], [])


if __name__ == "__main__":
    unittest.main()
