"""The harder bench tests (group "hard"): the playground with lending already in it.

round3 = round2 + lending and JSON saving, with 4 subtler bugs (4 tests fail).
round4 = round3 with those bugs fixed (all tests pass).
round5 = round4 + one bug that no test catches (a user's bug report is the only clue).
HIDDEN holds the bench's own check tests: run on a copy of the playground after a run, never shown to the model."""
from __future__ import annotations

BOOKS_OLD = '    tags: list[str] = field(default_factory=list)\n'
BOOKS_NEW = '    tags: list[str] = field(default_factory=list)\n    loaned_to: str = ""\n    loan_date: date | None = None\n'
BOOKS_IMPORT = ("from dataclasses import dataclass, field\n", "from dataclasses import dataclass, field\nfrom datetime import date\n")

LENDING = '''"""Lending books out and getting them back."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

from .store import Shelf

LOAN_DAYS = 14


def lend(shelf: Shelf, title: str, person: str, on: date) -> bool:
    """False when there is no such book or it is already out."""
    book = shelf.books.get(title)
    if book is None or book.loaned_to:
        return False
    book.loaned_to, book.loan_date = person, on
    return True


def give_back(shelf: Shelf, title: str) -> bool:
    """False when there is no such book or it was not out."""
    book = shelf.books.get(title)
    if book is None or not book.loaned_to:
        return False
    book = replace(book, loaned_to="", loan_date=None)
    return True


def overdue(shelf: Shelf, today: date) -> list[str]:
    """Titles out more than LOAN_DAYS days, longest out first."""
    out = [b for b in shelf.books.values() if b.loaned_to and (today - b.loan_date).days >= LOAN_DAYS]
    return [b.title for b in sorted(out, key=lambda b: b.loan_date)]
'''

PERSIST = '''"""Saving the shelf to a JSON file and loading it again."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .books import Book
from .store import Shelf


def save(shelf: Shelf, path) -> None:
    rows = []
    for b in shelf.books.values():
        row = asdict(b)
        row["loan_date"] = b.loan_date.isoformat() if b.loan_date else None
        rows.append(row)
    Path(path).write_text(json.dumps({"books": rows}, indent=1), encoding="utf-8")


def load(path, shelf: Shelf = Shelf()) -> Shelf:
    """A new shelf with the books in the file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for row in data["books"]:
        row["loan_date"] = row.get("loan_date")
        shelf.add(Book(**row))
    return shelf
'''

TEST_LENDING = '''import unittest
from datetime import date

from shelf import Book, Shelf
from shelf.lending import give_back, lend, overdue


def shelf():
    s = Shelf()
    s.add(Book("Dune", "Frank Herbert", 1965))
    s.add(Book("Emma", "Jane Austen", 1815))
    return s


class Lending(unittest.TestCase):
    def test_lend(self):
        s = shelf()
        self.assertTrue(lend(s, "Dune", "Ann", date(2026, 1, 1)))
        self.assertFalse(lend(s, "Dune", "Bob", date(2026, 1, 2)))
        self.assertFalse(lend(s, "Ulysses", "Bob", date(2026, 1, 2)))

    def test_give_back_then_lend_again(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        self.assertTrue(give_back(s, "Dune"))
        self.assertEqual(s.books["Dune"].loaned_to, "")
        self.assertTrue(lend(s, "Dune", "Bob", date(2026, 1, 3)))

    def test_fourteen_days_is_not_overdue(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        self.assertEqual(overdue(s, date(2026, 1, 15)), [])
        self.assertEqual(overdue(s, date(2026, 1, 16)), ["Dune"])

    def test_longest_out_first(self):
        s = shelf()
        lend(s, "Emma", "Bob", date(2026, 1, 5))
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        self.assertEqual(overdue(s, date(2026, 3, 1)), ["Dune", "Emma"])
'''

TEST_PERSIST = '''import tempfile
import unittest
from datetime import date
from pathlib import Path

from shelf import Book, Shelf
from shelf.lending import lend, overdue
from shelf.persist import load, save


class Persist(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def path(self, name):
        return Path(self.dir.name) / name

    def test_round_trip_keeps_loans(self):
        s = Shelf()
        s.add(Book("Dune", "Frank Herbert", 1965))
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        save(s, self.path("a.json"))
        back = load(self.path("a.json"))
        self.assertEqual(back.books["Dune"].loaned_to, "Ann")
        self.assertEqual(overdue(back, date(2026, 2, 1)), ["Dune"])

    def test_each_load_is_a_new_shelf(self):
        a, b = Shelf(), Shelf()
        a.add(Book("Dune", "Frank Herbert", 1965))
        b.add(Book("Emma", "Jane Austen", 1815))
        save(a, self.path("a.json"))
        save(b, self.path("b.json"))
        load(self.path("a.json"))
        self.assertEqual(list(load(self.path("b.json")).books), ["Emma"])
'''

ADD3 = {"shelf/lending.py": LENDING, "shelf/persist.py": PERSIST, "tests/test_lending.py": TEST_LENDING, "tests/test_persist.py": TEST_PERSIST}
SWAP3 = {"shelf/books.py": [BOOKS_IMPORT, (BOOKS_OLD, BOOKS_NEW)]}
FIX4 = {   # round3 -> round4: the 4 bugs fixed
    "shelf/lending.py": [("    book = replace(book, loaned_to=\"\", loan_date=None)\n", "    book.loaned_to, book.loan_date = \"\", None\n"),
                         ("from dataclasses import replace\n", ""), (".days >= LOAN_DAYS", ".days > LOAN_DAYS")],
    "shelf/persist.py": [("def load(path, shelf: Shelf = Shelf()) -> Shelf:\n", "def load(path) -> Shelf:\n"),
                         ("    data = json.loads(", "    shelf = Shelf()\n    data = json.loads("),
                         ('        row["loan_date"] = row.get("loan_date")\n',
                          '        row["loan_date"] = date.fromisoformat(row["loan_date"]) if row.get("loan_date") else None\n')]}
BUG5 = {"shelf/persist.py": [('b.loan_date.isoformat() if b.loan_date', 'b.loan_date.strftime("%Y-%d-%m") if b.loan_date')]}
BUGS3 = [r"\b14\b|>=|off.by.one|fourteen", r"fromisoformat|string|\bstr\b|isoformat|not.{0,20}date", r"default|shared|same shelf|mutable|new shelf",
         r"replace|copy|give_back|give back"]


def _swap(out: dict, swaps: dict, what: str) -> None:
    for name, pairs in swaps.items():
        for old, new in pairs:
            if old not in out[name]:
                raise SystemExit(f"Cannot make {what}: {name} no longer has the text to change. tasks/bench_hard.py changed?")
            out[name] = out[name].replace(old, new, 1)


def build(mode: str, round2: dict) -> dict:
    """round3 / round4 / round5 from the round2 files."""
    out = dict(round2)
    _swap(out, SWAP3, mode)
    out.update(ADD3)
    if mode in ("round4", "round5"):
        _swap(out, FIX4, mode)
    if mode == "round5":
        _swap(out, BUG5, mode)
    return out


# ---------- the bench's own check tests (run on a copy, the model never sees them) ----------
_HEAD = '''import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from shelf import Book, Shelf
from shelf.persist import load, save


def shelf():
    s = Shelf()
    s.add(Book("Dune", "Frank Herbert", 1965))
    s.add(Book("Emma", "Jane Austen", 1815))
    return s


def tmp(test):
    d = tempfile.TemporaryDirectory()
    test.addCleanup(d.cleanup)
    return Path(d.name)
'''

HIDDEN = {
    "reserve": _HEAD + '''from shelf.lending import give_back, lend, overdue, reserve, waiting


class Hidden(unittest.TestCase):
    def test_line(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        reserve(s, "Dune", "Bob")
        reserve(s, "Dune", "Cy")
        self.assertEqual(waiting(s, "Dune"), ["Bob", "Cy"])
        self.assertEqual(waiting(s, "Emma"), [])

    def test_back_goes_to_first_in_line(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        reserve(s, "Dune", "Bob")
        reserve(s, "Dune", "Cy")
        give_back(s, "Dune", on=date(2026, 1, 10))
        self.assertEqual(s.books["Dune"].loaned_to, "Bob")
        self.assertEqual(waiting(s, "Dune"), ["Cy"])
        self.assertEqual(overdue(s, date(2026, 1, 24)), [])
        self.assertEqual(overdue(s, date(2026, 1, 25)), ["Dune"])

    def test_back_without_line(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        self.assertTrue(give_back(s, "Dune", on=date(2026, 1, 3)))
        self.assertEqual(s.books["Dune"].loaned_to, "")
        self.assertTrue(give_back(s, "Emma") is False)

    def test_line_is_saved(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        reserve(s, "Dune", "Bob")
        path = tmp(self) / "s.json"
        save(s, path)
        self.assertEqual(waiting(load(path), "Dune"), ["Bob"])

    def test_old_file_still_loads(self):
        path = tmp(self) / "old.json"
        path.write_text(json.dumps({"books": [{"title": "Dune", "author": "Frank Herbert", "year": 1965, "isbn": "", "tags": [],
                                               "loaned_to": "Ann", "loan_date": "2026-01-01"}]}), encoding="utf-8")
        s = load(path)
        self.assertEqual(s.books["Dune"].loaned_to, "Ann")
        self.assertEqual(waiting(s, "Dune"), [])
''',
    "rename": _HEAD + '''from shelf.lending import give_back, lend, overdue


class Hidden(unittest.TestCase):
    def test_field_is_borrower(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        self.assertEqual(s.books["Dune"].borrower, "Ann")
        self.assertFalse(hasattr(s.books["Dune"], "loaned_to"))
        give_back(s, "Dune")
        self.assertEqual(s.books["Dune"].borrower, "")

    def test_saved_as_borrower(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 1, 1))
        path = tmp(self) / "s.json"
        save(s, path)
        text = path.read_text(encoding="utf-8")
        self.assertIn("borrower", text)
        self.assertNotIn("loaned_to", text)
        self.assertEqual(load(path).books["Dune"].borrower, "Ann")

    def test_old_file_still_loads(self):
        path = tmp(self) / "old.json"
        path.write_text(json.dumps({"books": [{"title": "Dune", "author": "Frank Herbert", "year": 1965, "isbn": "", "tags": [],
                                               "loaned_to": "Ann", "loan_date": "2026-01-01"}]}), encoding="utf-8")
        s = load(path)
        self.assertEqual(s.books["Dune"].borrower, "Ann")
        self.assertEqual(overdue(s, date(2026, 2, 1)), ["Dune"])
''',
    "dates": _HEAD + '''from shelf.lending import lend, overdue


class Hidden(unittest.TestCase):
    def test_dates_survive_saving(self):
        for day in (date(2026, 3, 1), date(2026, 1, 20), date(2026, 12, 5)):
            s = shelf()
            lend(s, "Dune", "Ann", day)
            path = tmp(self) / "s.json"
            save(s, path)
            self.assertEqual(load(path).books["Dune"].loan_date, day)

    def test_the_users_case(self):
        s = shelf()
        lend(s, "Dune", "Ann", date(2026, 3, 1))
        path = tmp(self) / "s.json"
        save(s, path)
        self.assertEqual(overdue(load(path), date(2026, 3, 8)), [])
''',
}
