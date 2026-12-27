"""A folder copied into itself, and a command that deletes thousands of files (12-26 21:24: both in one test, the app was busy with its own list for more than ten minutes)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import kinds, trash


class Big(unittest.TestCase):
    def test_a_copy_into_itself(self):
        here = Path(os.path.abspath("/w/p"))
        for bad in (f"Copy-Item -Recurse {here} {here / '.bak'} -Force", "Copy-Item . .\\bak -Recurse", "Copy-Item * bak -Recurse", f'Copy-Item -Path "{here}" -Destination "{here / "b"}" -Recurse', "xcopy . bak /E /I", "mkdir bak; robocopy . bak /E"):
            self.assertIsNotNone(kinds.into_itself(bad, here), bad)
        for good in ("robocopy . bak /E /XD bak", "Copy-Item src bak -Recurse", f"Copy-Item {here} {here}_backup -Recurse", "cp -r . ../x", "Copy-Item a.txt b.txt", "git status"):
            self.assertIsNone(kinds.into_itself(good, here), good)

    def test_the_list_is_written_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, saved, real = Path(tmp) / "base", [], trash._save
            with mock.patch.object(trash, "_save", lambda b, rows: (saved.append(len(rows)), real(b, rows))):
                with trash.many(base):
                    for n in range(50):
                        (file := Path(tmp) / f"{n}.txt").write_text("x")
                        trash.put(base, file)
                self.assertEqual(saved, [50])
                (file := Path(tmp) / "one.txt").write_text("x")
                trash.put(base, file)
            self.assertEqual(len(trash.listing(base)), 51)
            trash.back(base, trash.listing(base)[0]["at"])
            self.assertTrue((Path(tmp) / "0.txt").exists())


if __name__ == "__main__":
    unittest.main()
