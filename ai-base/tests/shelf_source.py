"""The practice project "shelf" as it was made, with its 4 bugs: for tests, and to reset ai-agent/playground (python -m tests.shelf_source <folder>)."""
from pathlib import Path
import sys

FILES = {
 "README.md": "# shelf (practice project for testing the agent)\n\nA tiny library for keeping track of books. Made on purpose with a few bugs.\nRun the tests from this folder:  ..\\python3152\\python.exe -m unittest discover -s tests -t .\n",
 "shelf/__init__.py": "\"\"\"shelf: keep track of books.\"\"\"\nfrom .books import Book, isbn_ok\nfrom .store import Shelf\nfrom .report import by_year, summary\n",
 "shelf/books.py": "\"\"\"One book, and checking ISBN numbers.\"\"\"\nfrom __future__ import annotations\n\nfrom dataclasses import dataclass, field\n\n\ndef isbn_ok(isbn: str) -> bool:\n    \"\"\"True for a valid ISBN-10 or ISBN-13. Dashes and spaces are allowed.\"\"\"\n    digits = isbn.replace(\"-\", \"\").replace(\" \", \"\")\n    if len(digits) == 10:\n        if not digits.isdigit():\n            return False\n        total = sum((10 - i) * int(d) for i, d in enumerate(digits))\n        return total % 11 == 0\n    if len(digits) == 13 and digits.isdigit():\n        total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits))\n        return total % 10 == 0\n    return False\n\n\n@dataclass\nclass Book:\n    title: str\n    author: str\n    year: int\n    isbn: str = \"\"\n    tags: list[str] = field(default_factory=list)\n\n    def __post_init__(self) -> None:\n        if self.isbn and not isbn_ok(self.isbn):\n            raise ValueError(f\"bad ISBN: {self.isbn}\")\n",
 "shelf/store.py": "\"\"\"A shelf of books.\"\"\"\nfrom __future__ import annotations\n\nfrom .books import Book\n\n\nclass Shelf:\n    def __init__(self) -> None:\n        self.books: dict[str, Book] = {}\n\n    def add(self, book: Book) -> None:\n        self.books[book.title] = book\n\n    def remove(self, title: str) -> bool:\n        \"\"\"False when there was no such book.\"\"\"\n        del self.books[title]\n        return True\n\n    def by_author(self, name: str) -> list[Book]:\n        \"\"\"Books whose author contains name, any upper/lower case, sorted by year.\"\"\"\n        found = [b for b in self.books.values() if name in b.author]\n        return sorted(found, key=lambda b: b.year)\n\n    def tagged(self, tag: str) -> list[Book]:\n        return [b for b in self.books.values() if tag in b.tags]\n",
 "shelf/report.py": "\"\"\"Counting what is on the shelf.\"\"\"\nfrom __future__ import annotations\n\nfrom .store import Shelf\n\n\ndef by_year(shelf: Shelf) -> dict[int, int]:\n    \"\"\"year -> number of books, years in order.\"\"\"\n    counts: dict[int, int] = {}\n    for b in shelf.books.values():\n        counts[b.year] = counts.get(b.year, 0) + 1\n    return dict(sorted(counts.items(), key=lambda kv: kv[1]))\n\n\ndef summary(shelf: Shelf) -> str:\n    years = by_year(shelf)\n    if not years:\n        return \"The shelf is empty.\"\n    first, last = min(years), max(years)\n    return f\"{len(shelf.books)} books from {first} to {last}.\"\n",
 "tests/__init__.py": "",
 "tests/test_books.py": "import unittest\n\nfrom shelf import Book, isbn_ok\n\n\nclass Isbn(unittest.TestCase):\n    def test_isbn13(self):\n        self.assertTrue(isbn_ok(\"978-0-306-40615-7\"))\n        self.assertFalse(isbn_ok(\"978-0-306-40615-8\"))\n\n    def test_isbn10(self):\n        self.assertTrue(isbn_ok(\"0-306-40615-2\"))\n\n    def test_isbn10_with_x(self):\n        self.assertTrue(isbn_ok(\"0-8044-2957-X\"))\n\n    def test_bad_isbn_refused(self):\n        with self.assertRaises(ValueError):\n            Book(\"A\", \"B\", 2000, isbn=\"123\")\n",
 "tests/test_store.py": "import unittest\n\nfrom shelf import Book, Shelf\n\n\ndef shelf():\n    s = Shelf()\n    s.add(Book(\"Dune\", \"Frank Herbert\", 1965))\n    s.add(Book(\"Emma\", \"Jane Austen\", 1815))\n    s.add(Book(\"Persuasion\", \"Jane Austen\", 1817))\n    return s\n\n\nclass Store(unittest.TestCase):\n    def test_by_author_any_case(self):\n        self.assertEqual([b.title for b in shelf().by_author(\"austen\")], [\"Emma\", \"Persuasion\"])\n\n    def test_remove_missing_says_false(self):\n        self.assertFalse(shelf().remove(\"Ulysses\"))\n\n    def test_remove(self):\n        s = shelf()\n        self.assertTrue(s.remove(\"Dune\"))\n        self.assertEqual(len(s.books), 2)\n",
 "tests/test_report.py": "import unittest\n\nfrom shelf import Book, Shelf, by_year, summary\n\n\nclass Report(unittest.TestCase):\n    def test_years_in_order(self):\n        s = Shelf()\n        for t, y in [(\"a\", 2001), (\"b\", 1999), (\"c\", 1999), (\"d\", 2010)]:\n            s.add(Book(t, \"x\", y))\n        self.assertEqual(list(by_year(s)), [1999, 2001, 2010])\n\n    def test_summary(self):\n        s = Shelf()\n        s.add(Book(\"a\", \"x\", 1990))\n        self.assertEqual(summary(s), \"1 books from 1990 to 1990.\")\n"
}


def make(folder) -> Path:
    folder = Path(folder)
    for name, text in FILES.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


if __name__ == "__main__":
    make(sys.argv[1])
