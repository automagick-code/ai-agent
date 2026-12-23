"""Files in a folder as a source for find.py. The proof is a line: the app takes the text of that line from the file itself."""
from __future__ import annotations

import re
from pathlib import Path

from ..deepweb import pages
from ..workplan import moves

PART, PARTS = 9000, 5                                 # characters of one part, parts of one file


class Files:
    NAME, AT_ONCE, MORE_ROUNDS = "files", True, 1        # reading a file costs nothing but the model's time
    HOW = "Single words or names that would stand in the files themselves (a function name, a column, a word from the text), or a part of a file name. No whole sentences."
    FOUND, ONE = "The files, best match first, with the lines that match (or what the file is about):", "File"
    BEST = "Where a thing is made or decided comes before where it is only used or tested."
    PROOF = "- line: the number of the line that proves it (the number before the | )."
    PROOF_SHAPE = {"line": {"type": "integer"}}
    WORDS = {"title": "Look in my files", "about": "Searches a folder, reads the files, and keeps only facts with the line they stand on. Changes nothing.", "ready": "Is the folder there, and are there files it can read?", "search": "Searches the files and file names for the next word",
             "resting": "the folder does not answer", "wait": "Tries the folder once more", "pick": "Which of these files should be read?", "open": "Reads the next file",
             "extract": "What stands in this part that helps? The app throws out what has no such line"}

    USES = {"ready": "The app lists the folder", "search": "The app searches every text file and file name in the folder itself; no command is run", "wait": "The app lists the folder again",
            "open": "The app reads the file, with line numbers", "extract": "One question to the model per piece of the file; then the app takes the named line from the file"}

    class Rest(Exception):
        pass

    def __init__(self, root) -> None:
        self.root, self.list, self.other = Path(root) if root else None, [], []

    def ready(self) -> str:
        if not self.root or not self.root.is_dir():
            return f"the folder {self.root or ''} is not there".replace("  ", " ") if self.root else "it is not known which folder to look in"
        self.list = moves.files(self.root)
        kinds = {}
        for p in list(self.root.rglob("*"))[:5000]:
            if p.is_file() and p.suffix.lower() not in moves.TEXT and not any(x in moves.SKIP_DIRS or x.startswith(".") for x in p.relative_to(self.root).parts):
                kinds[p.suffix.lower()] = kinds.get(p.suffix.lower(), 0) + 1
        self.other = [f"{n} {k}" for k, n in sorted(kinds.items(), key=lambda x: -x[1])[:5]]
        return "" if self.list else f"there is no file it can read in {self.root}" + (f" (only {', '.join(self.other)})" if self.other else "")

    def _rel(self, p: Path) -> str:
        return p.relative_to(self.root).as_posix()

    def about(self) -> str:
        return f"{len(self.list)} files" + (f"; not readable: {', '.join(self.other)}" if self.other else "")

    def overview(self) -> list[str]:
        if not self.list:
            self.ready()
        names = [self._rel(p) for p in self.list]
        return [f"The files in {self.root}: " + ", ".join(names[:120]) + (f" and {len(names) - 120} more" if len(names) > 120 else ""), ""]

    def search(self, words) -> list[dict]:
        """All the words together: a file with the rare ones, or with several of them, comes first (12-22: one word at a time led to the wrong file)."""
        if not self.list:
            self.ready()
        terms = [w.lower().strip("\"'` ") for w in ([words] if isinstance(words, str) else words)]
        terms = list(dict.fromkeys([*terms, *(b for t in terms for b in re.findall(r"[^\W_]{3,}", t))]))
        held = {p: moves._read(p) for p in self.list}
        found = {t: {p: [(i, l) for i, l in enumerate(lines, 1) if t in l.lower()] for p, lines in held.items()} for t in terms if t}
        rows = []
        for p, lines in held.items():
            name, score, seen = self._rel(p).lower(), 0.0, {}
            for t, by in found.items():
                rare = 1 / (1 + sum(1 for x in by.values() if x))
                if by[p]:
                    score += rare * (2 + min(len(by[p]), 5) / 5)
                    seen.update({i: l for i, l in by[p][:3]})
                if t in name:
                    score += 3 * rare + .5
            if score:
                rows.append((-score * (.4 if re.search(r"(^|/)tests?[/_]|_test\.", name) else 1), name,
                             {"at": self._rel(p), "title": f"{self._rel(p)} ({len(lines)} lines)", "text": " / ".join(f"{i}: {seen[i].strip()[:90]}" for i in sorted(seen)[:5])}))
        return [r[-1] for r in sorted(rows, key=lambda r: r[:2])][:12]

    def others(self) -> list[dict]:
        """Every file with its first line that says something: a small folder is overlooked as a whole."""
        out = []
        for p in self.list[:60]:
            first = next((l.strip(" #\"'/*-<>!") for l in moves._read(p)[:12] if len(l.strip(" #\"'/*-<>!")) > 12), "")
            out.append({"at": self._rel(p), "title": self._rel(p), "text": first[:140]})
        return out

    def wait(self, stopped) -> bool:
        return not self.ready()

    def why_down(self) -> str:
        return self.ready() or "the folder did not answer"

    def open(self, at: str, about: str, most: int = PARTS) -> dict:
        p = self.root / at
        try:
            size = p.stat().st_size
        except OSError as exc:
            raise ValueError(f"can not be opened: {exc}") from exc
        if size > moves.MAX_FILE:
            raise ValueError(f"is too big ({size // 1_000_000} MB)")
        lines = moves._read(p)
        if not any(l.strip() for l in lines):
            raise ValueError("is empty")
        rows, now = [], ""
        for i, l in enumerate(lines, 1):
            line = f"{i}| {l[:400]}\n"
            if len(now) + len(line) > PART:
                rows.append(now)
                now = ""
            now += line
        rows.append(now)
        if len(rows) > most:                         # a long file: its start and the parts that speak most of the question
            want = pages.words(about)
            best = sorted(range(1, len(rows)), key=lambda i: -sum(rows[i].lower().count(w) for w in want))[:most - 1]
            return {"title": at, "parts": [rows[i] for i in sorted([0, *best])], "left_out": len(rows) - most}
        return {"title": at, "parts": rows}

    def proof(self, fact: dict, part: str, page: dict) -> dict | None:
        shown = dict(re.findall(r"(?m)^(\d+)\| ?(.*)$", part))
        line = str(fact.get("line"))
        if not shown.get(line, "").strip():
            return None
        near = " ".join(shown.get(str(int(line) + k), "") for k in range(-6, 7))
        if pages.numbers_missing(str(fact["fact"]), part, page["title"]) or not pages.words(str(fact["fact"])) & pages.words(near + " " + page["title"]):
            return None
        return {"quote": shown[line].strip()[:300], "line": int(line)}

    def place(self, f: dict) -> str:
        return f"{f['at']}:{f['line']}"

    def too_few(self, facts: list[dict], depth: str) -> str:
        return ""

    def link(self, at: str) -> str:
        return at
