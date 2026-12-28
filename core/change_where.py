"""FIND + COMPARE + EDIT IN ONE REQUEST (his word, 12-24): the worker says what it looks for and what it shall become, the app walks the way.
It finds every place with plain code, compares what stands there with what the worker says stands there, changes the places that match and shows the ones that do not.
Nothing is bent to fit and no model is asked. Look() finds and compares and writes nothing; then may() asks the settings for every file, write() saves, say() is the answer."""
from __future__ import annotations

import ast
import difflib
import re
from pathlib import Path

from . import checks, places as places_, same_text, textfile, find_text, word_everywhere
from .code import index
from .policy import NotRun

NAME = "change_where"
SPEC = {"type": "function", "function": {"name": NAME, "description": "Finds and changes in one go: the app searches the project, compares each place with old and changes the places that match. You need not read the file first. A place that differs is not changed but shown. Without new it only looks and shows the places side by side.",
        "parameters": {"type": "object", "required": ["what"], "properties": {
            "what": {"type": "string", "description": "Where it is: the name of the function, or a word or text that stands there."},
            "where": {"type": "string", "description": "A file or a folder, only when you know it."},
            "old": {"type": "string", "description": "The text that stands there now and shall go. Leave it out to rename what, or to replace a whole function."},
            "new": {"type": "string", "description": "What shall stand there instead: a text, a new name, or a whole new function. \"\" with old = delete old."},
            "which": {"type": "string", "description": "Nothing = there must be only one such place. \"all\" = every place. Or the places you mean: \"shop.py:12, main.py:3\". Or whole files: \"shop.py, main.py\"."},
            "everywhere": {"type": "boolean", "description": "true = the word what goes out of the whole project and new takes its place: also inside longer names (find_client, Clients), in texts, comments and data, with the same capitals. One call for all files; the answer counts what was changed, and one undo takes all of it back. Without new it only counts which words there are."},
            "but": {"type": "string", "description": "What must stay as it is: files, folders or whole words. \"bank.py, docs/bank.md, client_id\": here client_id stays and next_client_id changes."},
            "why": {"type": "string", "description": "Only after the app said think twice."}}}}}
MOST, LINES = 6000, 40                                # characters of an answer; lines shown of one place
WORD = re.compile(r"[A-Za-z_$][\w$]*")
DEFINES = re.compile(rf"\s*(?:@|(?:export\s+)?(?:default\s+)?{find_text.BEGIN})")
CHANGE, ALREADY, DIFFERS, TEXT, LEFT, FITS, FAILED = "changed", "already so", "differs", "in a text", "left", "fits", "failed"


class Said(str):
    """The answer, and the files that were really changed (relative to the project)."""
    files: list = []


class Place:
    def __init__(self, path: Path, start: int, end: int, state: str, put: str = "", why: str = "") -> None:
        self.path, self.start, self.end, self.state, self.put, self.why = path, start, end, state, put, why


def clean(what: str) -> str:
    """"def to_pay(order):" -> to_pay"""
    what = what.strip().strip("`")
    begins = find_text.WORDS_OF_CODE.match(what)
    name = re.match(r"[\w$.]+", what[begins.end():]) if begins else re.fullmatch(r"([\w$.]+)\(\)", what)
    return (name[1] if name.re.groups else name[0]).strip(".") if name else what


def defined(path: Path, lines: list[str], name: str) -> list[tuple[int, int, int]]:
    """[(first line with its comments, the line where it begins, last line)] of what is called so. "Cart.total": the total inside of Cart."""
    if "." in name and re.fullmatch(r"[\w$.]+", name):
        owner, name = name.rsplit(".", 1)
        inside = defined(path, lines, owner.rsplit(".", 1)[-1])
        return [d for d in defined(path, lines, name) if any(a < d[1] <= b for _, a, b in inside)]
    if not WORD.fullmatch(name):
        return []
    good, spans = find_text.places(lines, name)
    ends, out = {}, []
    if good == 3 and path.suffix.lower() in index.PY:  # Python itself knows best where it ends
        try:
            for node in ast.walk(ast.parse("\n".join(lines))):
                if isinstance(node, ast.stmt):
                    ends[node.lineno - 1] = max(ends.get(node.lineno - 1, 0), node.end_lineno - 1)
        except (SyntaxError, ValueError, RecursionError):
            pass
    for a, b in spans if good == 3 else ():
        at = next((n for n in range(a, b + 1) if lines[n].strip() and not lines[n].strip().startswith(("@", "#", "//"))), a)
        while at not in ends and b + 1 < len(lines) and lines[b + 1].strip() == "{":      # the brace stands in a line of its own
            b = find_text.block(lines, b + 1)[1]
        out.append((a, at, ends.get(at, b)))
    return out


class Look:
    """What was found and how it compares."""

    def __init__(self, root, args: dict, access=None) -> None:
        self.root, self.access = Path(root).resolve(), access
        given = lambda key: str(args[key]) if args.get(key) is not None else None
        self.old, self.new, self.why = given("old") if (given("old") or "").strip() else None, given("new"), given("why") or ""
        self.what = (given("what") or "").strip() or next(iter(same_text.rows(self.old or "")), "").strip()
        if not self.what:
            raise ValueError("Say in what where it is: a name, or a text that stands there.")
        if self.old is None and not (self.new or "").strip():
            self.new = None                           # nothing to change was said: it only looks
        if self.old is not None and self.old == self.new:
            raise ValueError("old and new are the same, so there is nothing to change.")
        self.all, but = str(args.get("everywhere")).lower() == "true", word_everywhere.split(given("but") or "")
        self.which, self.named, self.only = "all" if self.all else "", [], []
        if not self.all:
            self.which, self.named, self.only = self._which(given("which") or "")
        self.texts, self.places, self.notes, self.also, self.done, self.new_lines = {}, [], [], {}, {}, {}
        self._read(given("where") or "")
        self.but = [b for b in but if any(word_everywhere.in_files(self.name(p), [b]) for p in self.texts)]
        self.stay = [b for b in but if b not in self.but]                 # no file: a word that stays
        self.notes += [f"\"{b}\" in but is neither a file here nor a word that has \"{self.what}\" in it." for b in self.stay if self.what.lower() not in b.lower()]
        self.spared = {p: t for p, (t, _) in self.texts.items() if word_everywhere.in_files(self.name(p), self.but)}
        self.texts = {p: x for p, x in self.texts.items() if p not in self.spared}
        if self.all:
            return self._everywhere()
        self._find()
        self._choose()

    def _everywhere(self) -> None:
        self.words, only = {}, self.new is None      # only: nothing is changed, it counts
        if self.old is not None or not WORD.fullmatch(self.what) or not only and not WORD.fullmatch(self.new.strip()):
            raise ValueError("everywhere needs one word in what, one word in new, and no old.")
        for p, (text, _) in self.texts.items():
            spots = word_everywhere.places(text, self.what, self.what if only else self.new.strip(), self.stay)
            if spots:
                self.words[p] = word_everywhere.forms(text, spots)
                if only:
                    self.places += [Place(p, a, b, FITS) for a, b, _put in spots]
                    continue
                self.places += [Place(p, a, b, CHANGE, put) for a, b, put in spots]
                twice = word_everywhere.clash(text, self.words[p])
                if twice:
                    self.notes.append(f"Mind: in {self.name(p)} there was {', '.join(twice[:5])} already. Look whether two things are called the same now.")
        self._valid()

    # ---------- which files, which places ----------
    @staticmethod
    def _which(text: str) -> tuple[str, list, list]:
        text = text.strip().strip("\"'")
        if text.lower() in ("", "one", "only one", "1", "the only one"):
            return "one", [], []
        if text.lower() in ("all", "every", "*", "all places"):
            return "all", [], []
        named = [(m[1].strip().replace("\\", "/").removeprefix("./"), int(m[2])) for m in re.finditer(r"([^,;\n]+?):(\d+)(?:-\d+)?(?=\s*(?:[,;\n]|$))", text)]
        files = [] if named else word_everywhere.split(text)
        if files and all(re.search(r"\.\w{1,8}$|/", x) for x in files):
            return "files", [], files
        if not named:
            raise ValueError("which is \"all\", or the places you mean: \"shop.py:12, main.py:3\", or whole files: \"shop.py, main.py\". Leave it out when there is only one.")
        return "named", named, []

    def name(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix() if path.is_relative_to(self.root) else path.as_posix()

    def _read(self, where: str) -> None:
        start = (self.root / where).resolve() if where.strip() else self.root
        if not start.is_relative_to(self.root) and (not Path(where.strip()).is_absolute() or start in (Path(start.anchor), Path.home()) or start in Path.home().parents):
            raise ValueError("That is outside of the project. For a file elsewhere: its full path, or the one folder it is in.")
        if not start.exists():
            raise ValueError(f"There is no {where} in the project. Leave where out: then all files are searched.")
        self.one_file = start.is_file()
        apart = textfile.own(self.access, start) if self.access else set()      # the app's own copies and chats hold every text once more
        for p in find_text.files(start):
            if places_.secret(p) or any(m == p or m in p.parents for m in apart) or set(p.relative_to(start).parts) & textfile.SKIP and not self.one_file:
                continue
            try:
                self.texts[p] = textfile.load(p)
            except (ValueError, OSError):             # no text, or too big
                continue

    # ---------- find and compare ----------
    def _find(self) -> None:
        rename = whole = False
        names = [self.what]
        if find_text.WORDS_OF_CODE.match(self.what) or not any(same_text.pattern(self.what).search(t) for t, _ in self.texts.values()):
            names = list(dict.fromkeys(clean(x) for x in self.what.split("|") if x.strip())) or names
        old = self.old
        if self.new is not None and old is None:      # what itself is what shall go
            if len(names) > 1:
                raise ValueError("One name at a time, or say in old what stands there now.")
            head = re.fullmatch(rf"\s*{find_text.BEGIN}([\w$]+)\s*", self.new)
            self.new = head[1] if head else self.new  # "def to_pay" -> "def due" is a new name, no function without a body
            whole = bool(DEFINES.match(self.new)) or find_text.places(same_text.rows(self.new), names[0])[0] == 3
            rename = not whole and bool(WORD.fullmatch(names[0]))
            if rename and not WORD.fullmatch(self.new.strip()):
                raise ValueError(f"It is not clear what of {names[0]} shall go. Say in old the text that stands there now (it may be several lines).")
            old = None if whole else names[0]
        for one in names:
            self._places(one, old, whole, rename)
        if not self.places:
            self._nothing(names, old)
        elif rename:
            there = [self.name(p) for p, (t, _) in self.texts.items() if same_text.pattern(self.new).search(t)]
            if there:
                self.notes.append(f"Mind: {self.new.strip()} stood already in {', '.join(there[:8])}.")
            longer = {w for t, _ in self.texts.values() for w in WORD.findall(t) if names[0].lower() in w.lower() and w != names[0]}
            if longer:
                self.notes.append(f"Only the whole word {names[0]} counts here. It is also a part of {', '.join(sorted(longer)[:6])}{' ...' if len(longer) > 6 else ''}. Shall these go too: everywhere true, and but for what must stay.")

    def _places(self, one: str, old: str | None, whole: bool, rename: bool) -> None:
        word, found = same_text.pattern(one), {}
        for p, (text, _) in self.texts.items():
            lines = [x.rstrip("\r") for x in text.split("\n")]
            hits = [m.span() for m in word.finditer(text)]
            defs = defined(p, lines, one) if hits or "." in one else []
            if hits or defs:
                found[p] = (text, lines, hits, defs)
        inside = whole or old is None or not word.search(old)     # what only says in which function it is
        any_def = any(f[3] for f in found.values())
        for p, (text, lines, hits, defs) in found.items():
            starts = [0]
            for x in text.split("\n"):
                starts.append(starts[-1] + len(x) + 1)
            at = lambda k: text.count("\n", 0, k)
            stop = lambda n: starts[n] + len(lines[n])      # noqa: E731  without its line end
            if whole or inside and any_def:
                units = [(starts[b if whole and not self._above(lines, a, b) else a], stop(e)) for a, b, e in defs]
                mentions = [at(s) + 1 for s, _ in hits if not any(u[0] <= s < u[1] for u in units)]
                if mentions:
                    self.also.setdefault(p, []).extend(mentions)
            elif inside and self.old is not None:     # some lines around the word
                units = [(starts[a], stop(b)) for a, b in dict.fromkeys(find_text.around(lines, at(s)) for s, _ in hits)]
            elif inside:
                units = list(dict.fromkeys((starts[at(s)], stop(at(e))) for s, e in hits))
            else:
                units = hits
            if whole:
                for s, e in units:
                    a, b, put = same_text.fit(text, s, e, None, self.new)
                    self.places.append(Place(p, a, b, ALREADY if put == text[a:b] else CHANGE, put))
            elif old is None:                         # it only looks
                self.places += [Place(p, s, e, FITS) for s, e in units]
            else:
                self._compare(p, text, units, old, rename)

    def _above(self, lines: list[str], a: int, b: int) -> bool:
        """Does the new function bring its own decorators or comments? Else those above it stay."""
        return a < b and same_text.rows(self.new)[0].strip().startswith(("@", "#", "//"))

    def _compare(self, p: Path, text: str, units: list, old: str, rename: bool) -> None:
        new = self.new if (self.new or "").strip() else None
        olds = [m.span() for m in same_text.pattern(old).finditer(text)]
        news = [m.span() for m in same_text.pattern(new).finditer(text)] if new and not rename else []
        texts = same_text.no_code(p, text) if rename and not (self.one_file and not same_text.is_code(p)) else []
        news = [n for n in news if not any(o[0] <= n[0] and n[1] <= o[1] for o in olds)]
        have = {x.start for x in self.places if x.path == p}
        for s, e in units:
            some = False
            for a, b in olds:
                if a >= e or b <= s:
                    continue
                some = True
                if any(n[0] <= a and b <= n[1] for n in news):
                    continue                          # old is a part of new, and new stands there
                got = same_text.fit(text, a, b, old, self.new if self.new is not None else old)
                if got is None:
                    place = Place(p, a, b, DIFFERS, why="its lines stand differently deep to each other")
                elif self.new is None:
                    place = Place(p, a, b, FITS)
                else:
                    place = Place(p, *got[:2], ALREADY if got[2] == text[got[0]:got[1]] else TEXT if any(x <= a and b <= y for x, y in texts) else CHANGE, got[2])
                    if self._only_head(text, old):
                        place.state, place.why = DIFFERS, "old is only its first line and new a whole function. Leave old out to replace the whole function"
                if place.start not in have:
                    have.add(place.start)
                    self.places.append(place)
            for a, b in news:
                if a < e and b > s:
                    some = True
                    if a not in have:
                        have.add(a)
                        self.places.append(Place(p, a, b, ALREADY))
            if not some:
                a, b = self._nearest(text, s, e, old)
                if a not in have:
                    have.add(a)
                    self.places.append(Place(p, a, b, DIFFERS))

    def _only_head(self, text: str, old: str) -> bool:
        """The head of a function against a whole new one: its old body would stay behind the new one."""
        was, put = same_text.rows(old), same_text.rows(self.new)
        return len(was) == 1 and len(put) > 1 and bool(DEFINES.match(was[0]) and DEFINES.match(put[0]))

    @staticmethod
    def _nearest(text: str, s: int, e: int, old: str) -> tuple[int, int]:
        """The lines of this place that are most like what the worker expected."""
        s = text.rfind("\n", 0, s) + 1
        lines, want = text[s:e].split("\n"), [x.strip() for x in same_text.rows(old)]
        many = min(len(want), len(lines))
        like = lambda n: sum(difflib.SequenceMatcher(None, a, b.strip()).ratio() for a, b in zip(want, lines[n:n + many]))      # noqa: E731
        best = max(range(min(len(lines) - many + 1, 400)), key=like)
        a = s + sum(len(x) + 1 for x in lines[:best])
        return a, a + len("\n".join(lines[best:best + many]))

    def _nothing(self, names: list, old: str | None) -> None:
        for one in names:
            loose = [(p, at) for p, (t, _) in self.texts.items() for good, spans in [find_text.places(t.split("\n"), one)] if good for at in [self._loose(t, one)] if at is not None]
            words = {w for t, _ in self.texts.values() for w in WORD.findall(t) if len(w) > 2} if WORD.fullmatch(one) else set()
            near = difflib.get_close_matches(one, words, 5, .6)
            text = f"\"{one}\" was not found" + (" as a whole word or as a definition" if words else "") + f" in {len(self.texts)} files."
            if loose:
                text += " It stands there only in another form: " + ", ".join(f"{self.name(p)}:{n + 1}| {self.texts[p][0].split(chr(10))[n].strip()[:120]}" for p, n in loose[:8]) + "."
            if near:
                text += " The nearest names: " + ", ".join(f"{w} ({', '.join([self.name(p) for p, (t, _) in self.texts.items() if same_text.pattern(w).search(t)][:3])})" for w in near) + "."
            self.notes.append(text)
        for label, said in (("old", self.old), ("new", self.new)):
            if said and said.strip():
                at = [f"{self.name(p)}:{t.count(chr(10), 0, m.start()) + 1}" for p, (t, _) in self.texts.items() for m in same_text.pattern(said).finditer(t)]
                if at:
                    self.notes.append(f"What you gave as {label} stands in: " + ", ".join(at[:8]) + (f" and {len(at) - 8} more" if len(at) > 8 else "") + ".")

    @staticmethod
    def _loose(text: str, one: str) -> int | None:
        return next((n for n, x in enumerate(text.split("\n")) if one.lower() in x.lower()), None)

    def _lines(self, x: Place) -> tuple[int, int]:
        text = self.texts[x.path][0]
        a = text.count("\n", 0, x.start) + 1
        return a, a + text[x.start:x.end].rstrip("\r\n").count("\n")

    def _choose(self) -> None:
        """All that match, the ones that were named, or the only one. Several where one is wanted: none."""
        self.places.sort(key=lambda x: (str(x.path), x.start))
        if self.named:
            hit = set()
            for x in self.places:
                a, b = self._lines(x)
                mine = {n for n in self.named if a <= n[1] <= b and f"/{self.name(x.path)}".endswith(f"/{n[0]}")}
                hit |= mine
                if x.state in (CHANGE, TEXT):
                    x.state = CHANGE if mine else LEFT
            self.notes += [f"There is no such place at {f}:{n}." for f, n in self.named if (f, n) not in hit]
        if self.only:
            for x in self.places:
                if x.state in (CHANGE, TEXT):
                    x.state = CHANGE if word_everywhere.in_files(self.name(x.path), self.only) else LEFT
            self.notes += [f"\"{self.what}\" does not stand in {f}." for f in self.only if not any(word_everywhere.in_files(self.name(x.path), [f]) for x in self.places)]
        last = {}
        for x in self.places:                         # one inside of another: only the outer one can be changed
            if x.state == CHANGE and x.start < last.get(x.path, 0):
                x.state, x.why = DIFFERS, "it stands inside of a place that is changed"
            elif x.state == CHANGE:
                last[x.path] = x.end
        todo = [x for x in self.places if x.state == CHANGE]
        if self.which == "one" and len(todo) > 1:
            for x in todo:
                x.state = LEFT
            self.notes.append(f"{len(todo)} places match and one was wanted, so nothing was changed. Say in which \"all\", or the ones you mean (\"{self.name(todo[0].path)}:{self._lines(todo[0])[0]}\").")
        self._valid()

    def _valid(self) -> None:
        for p in self.paths():                        # what would not be a program any more is not saved at all
            before = self.texts[p][0]
            wrong = checks.fault(p, self.made(p))
            if wrong and not checks.fault(p, before):
                self.refuse(p, f"the file would no longer be valid: {wrong}")
            elif wrong:
                self.notes.append(f"{self.name(p)} was not valid before and still is not: {wrong}")

    # ---------- change ----------
    def paths(self) -> list[Path]:
        return list(dict.fromkeys(x.path for x in self.places if x.state == CHANGE))

    @property
    def files(self) -> list[str]:
        """The files that will be changed, or were."""
        return [self.name(p) for p in self.paths()]

    def refuse(self, path: Path, why: str) -> None:
        for x in self.places:
            if x.path == path and x.state == CHANGE:
                x.state, x.why = FAILED, why

    def made(self, path: Path) -> str:
        text, out, last = self.texts[path][0], [], 0
        for x in self.places:
            if x.path == path and x.state == CHANGE and x.start >= last:
                out += [text[last:x.start], x.put]
                last = x.end
        return "".join(out) + text[last:]

    def may(self, desk, path: Path, again: bool = False) -> dict | None:
        """The same gate as edit_file. A dict = the question for the user; what the settings refuse is refused here. again: "think twice" is answered at once with why (test runs)."""
        try:
            return desk.gate("edit_file", {"path": str(path), "old_text": self.texts[path][0], "new_text": self.made(path), "why": self.why})
        except NotRun as exc:
            if again and str(exc).startswith("Think twice"):
                return self.may(desk, path)
            self.refuse(path, f"NOT RUN: {exc}")
        except (ValueError, OSError) as exc:
            self.refuse(path, str(exc))
        return None

    def write(self, desk) -> None:
        """All files in one step of undo. Whatever goes wrong with a file is said at its places."""
        rows = [(p, self.texts[p][0], self.made(p), self.texts[p][1]) for p in self.paths()]
        if rows:
            for path, why in desk.change_files(NAME, rows).items():
                self.refuse(path, why)

    # ---------- the answer ----------
    def _now(self, x: Place) -> int:
        """The line where this place begins now, after the changes above it."""
        text = self.texts[x.path][0]
        more = sum(y.put.count("\n") - text[y.start:y.end].count("\n") for y in self.places if y.path == x.path and y.state == CHANGE and y.start < x.start)
        return text.count("\n", 0, x.start) + 1 + more

    def _show(self, x: Place) -> str:
        """file:line and the whole lines, as they read now."""
        text, start, end = self.new_lines.setdefault(x.path, self.made(x.path)), x.start, x.end
        first = self._now(x)
        many = (x.put if x.state == CHANGE else self.texts[x.path][0][start:end]).rstrip("\r\n").count("\n") + 1
        if x.state == CHANGE and not x.put:
            return f"{self.name(x.path)}:{first} (deleted)"
        lines = [y.rstrip("\r")[:300] for y in text.split("\n")[first - 1:first - 1 + many]]
        if many == 1:
            return f"{self.name(x.path)}:{first}| {lines[0].strip()}"
        more = [f"   [{many - LINES} more lines]"] if many > LINES else []
        return "\n".join([f"{self.name(x.path)}:{first}-{first + many - 1}", *(f"{n}| {y}" for n, y in enumerate(lines[:LINES], first)), *more])

    def _side(self, rows: list[Place]) -> str:
        """The first whole, of the others only what differs from it."""
        texts = [[y.strip() for y in self.texts[x.path][0][x.start:x.end].split("\n")] for x in rows]
        out = [self._show(rows[0])]
        for x, t in zip(rows[1:], texts[1:]):
            head = f"{self.name(x.path)}:{self._now(x)}"
            if t == texts[0]:
                out.append(f"{head} the same")
            elif len(t) == 1 or difflib.SequenceMatcher(None, texts[0], t).ratio() < .5:
                out.append(self._show(x))
            else:
                diff = [d for d in difflib.ndiff(texts[0], t) if d[0] in "+-"]
                out.append(f"{head} differs from the first (- only there, + only here):\n" + "\n".join(diff[:LINES]) + (f"\n   [{len(diff) - LINES} more lines]" if len(diff) > LINES else ""))
        return "\n".join(out)

    def _said_everywhere(self) -> Said:
        if self.new is None:
            total: dict[str, int] = {}
            for got in self.words.values():
                for (one, _same), n in got.items():
                    total[one] = total.get(one, 0) + n
            return Said(f"\"{self.what}\" stands {sum(total.values())} times in {len(self.words)} files: " + ", ".join(f"{self.name(p)} ({sum(v.values())})" for p, v in list(self.words.items())[:40])
                        + ".\nWords: " + ", ".join(f"{w} ({n})" for w, n in sorted(total.items(), key=lambda x: -x[1])[:80]) + ".\nNothing was changed. Say in new what it shall be, and in but what must stay.")
        done = self.paths()
        failed = list(dict.fromkeys(f"{self.name(x.path)}: {x.why}" for x in self.places if x.state == FAILED))
        stays = {self.name(p): n for p, t in self.spared.items() if (n := t.lower().count(self.what.lower()))}
        for w in self.stay:
            if n := sum(len(re.findall(rf"(?<![\w$]){re.escape(w)}(?![\w$])", t, re.I)) for t, _ in self.texts.values()):
                stays[w] = n
        said = Said(word_everywhere.say(self, {self.name(p): self.words[p] for p in done}, failed, stays, word_everywhere.files_named(list(self.texts), self, self.but)))
        said.files = self.files
        return said

    def say(self) -> Said:
        if self.all:
            return self._said_everywhere()
        self.new_lines = {}
        by = {}
        for x in self.places:
            by.setdefault((x.state, x.why), []).append(x)
        heads = {CHANGE: "CHANGED, it now reads", FAILED: "NOT CHANGED", LEFT: "It stands here, NOT changed", FITS: "Found" if self.old is None else "old stands here", DIFFERS: "DIFFERS from old, NOT changed", ALREADY: "Already so, left alone",
                 TEXT: "In a text or a comment, NOT changed (name them in which to change them too)"}
        parts, room = list(self.notes), MOST - 400 - sum(len(n) for n in self.notes)
        for state, head in heads.items():
            for (s, why), rows in by.items():
                if s != state:
                    continue
                parts.append(f"{head}{f' ({why})' if why else ''}:")
                share = room // 2 if state == CHANGE and len(by) > 1 else room      # the places that need a decision always find room
                if state == FITS and self.old is None:
                    rows_said = [self._side(rows)] if len(rows) > 1 and len(rows) < 40 else [self._show(x) for x in rows]
                else:
                    rows_said = [self._show(x) for x in rows]
                for n, text in enumerate(rows_said):
                    if len(text) > share:
                        if n == 0 and share > 300:
                            parts.append(text[:share].rsplit("\n", 1)[0])
                            room -= share
                        left = len(rows) - n - (n == 0 and share > 300)
                        parts.append(f"   [left out here: {f'{left} more places' if left > 0 else 'the rest of it'}. Give where to see less at once.]")
                        break
                    parts.append(text)
                    share, room = share - len(text) - 1, room - len(text) - 1
        if self.also:
            rows = [f"{self.name(p)} ({', '.join(map(str, sorted(set(n))[:6]))}{' ...' if len(set(n)) > 6 else ''})" for p, n in self.also.items()]
            parts.append(f"{self.what[:60]} stands also in: " + ", ".join(rows[:10]) + (f" and {len(rows) - 10} more files" if len(rows) > 10 else ""))
        got = [x for x in self.places if x.state == CHANGE]
        if got:
            parts.insert(0, f"{len(got)} place{'s' * (len(got) > 1)} changed in {', '.join(self.files[:12])}{' ...' if len(self.files) > 12 else ''}.")
        elif self.new is not None and not self.notes:
            parts.insert(0, "Nothing was changed.")
        said = "\n".join(parts)
        said = Said(said if len(said) <= MOST else said[:MOST - 30].rsplit("\n", 1)[0] + "\n   [more was left out]")
        said.files = self.files
        return said


def run(root, args: dict, desk, yes=lambda question: True) -> Said:
    """The whole way at once. yes(question) -> may this file be changed? The chat goes it step by step, because it waits for him in between (core/stack_chat.py)."""
    look = Look(root, args, getattr(desk, "access", None))
    for path in look.paths():
        question = look.may(desk, path)
        if question and yes(question) is not True:
            look.refuse(path, "the user did not allow it")
    look.write(desk)
    return look.say()
