"""HOW IT RUNS RIGHT, the reading part (his word 12-28 21:49: "it just needs to save the ways that work"). Two command lines are compared by plain code: is it the same file or program, wanted the same way, only started differently (another folder, python -m, a variable, another Python, a switch)?
Is such a change a plain exchange, which the app may do by itself, or does it change what is asked for? And does it hang on this one project or count everywhere?
core/learn.py keeps it on the cards, core/ways_desk.py uses it at the command desk."""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from . import desk_build as build, shell
from .desk_fix import CD
from .guard_limits import SECRET

AGAIN = 30 * 86400                                    # so long a failed form is not tried; after that it gets its chance: programs change
SAME = {"python3": "python", "py": "python", "pip3": "pip"}
STARTERS = {"python", "node", "bash", "sh", "pwsh", "powershell"}
TESTS = {"unittest", "pytest", "py.test"}
SCRIPT = re.compile(r"\.(?:pyw?|[cm]?js|ts|ps1|bat|cmd|sh)$", re.I)
_ENV = re.compile(r"^\s*(?:\$env:(\w+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s;]+)\s*;|set\s+(\w+)=([^&\n]*?)\s*&&|([A-Za-z_]\w*)=(\"[^\"]*\"|'[^']*'|[^\s;&|]*)(?=\s))\s*", re.I)
_SWITCH = re.compile(r"-{1,2}[A-Za-z?]|/[A-Za-z?](?::|$)")


class Form:
    """One way a command was written. thing: what it is about ("file:report", "program:git", "tests"), "" = the app does not compare it."""

    def __init__(self, raw: str, cwd: Path, env: dict | None = None) -> None:
        self.raw, self.env, rest = str(raw).strip(), {k: str(v) for k, v in (env or {}).items()}, str(raw)
        self.cwd = Path(cwd)
        while True:
            if m := CD.match(rest):
                self.cwd, rest = self.cwd / m[1].strip("\"'"), m[2]
            elif m := _ENV.match(rest):
                self.env[m[1] or m[3] or m[5]] = (m[2] or m[4] or m[6] or "").strip("\"'")
                rest = rest[m.end():]
            else:
                break
        try:
            self.cwd = self.cwd.resolve()
        except (OSError, RuntimeError):
            pass
        rest = shell._split(rest, "|")[0] if "||" not in rest else rest      # "| Select-Object -Last 20" only shortens the answer
        self.text = re.sub(r"\s*\d?>\s*&\d", "", rest).strip()
        self.thing, self.start, self.at, self.words, self.switches = "", "", "", [], []
        if not any(len(shell._split(self.text, s)) > 1 for s in (";", "&&", "||", "\n")) and not re.search(r"<<|[<>]", self.text):
            self._read([w for w in build.words(self.text) if w != "&"])

    def _read(self, said: list[str]) -> None:
        if not said:
            return
        name = re.sub(r"\.(?:exe|com)$", "", said[0].replace("\\", "/").rsplit("/", 1)[-1], flags=re.I).lower()
        first, behind, self.start = SAME.get(name, name), said[1:], said[0]
        if re.fullmatch(r"python[\d.]*", first):
            while behind and re.fullmatch(r"-[uBIEsSP]|-X", behind[0]):
                behind = behind[2 if behind[0] == "-X" else 1:]
            if not behind or behind[0] == "-c":
                return
            if behind[0] == "-m" and len(behind) > 1:
                self.start, module, behind = f"{said[0]} -m", behind[1], behind[2:]
                self.at = module.replace(".", "/") + ".py"
                last = module.removesuffix(".py").removesuffix(".__main__").replace("\\", "/").replace("/", ".").rsplit(".", 1)[-1].lower()
                self.thing = "tests" if module in TESTS else f"program:{module}" if module in ("pip", "mypy", "ruff", "black", "venv") else f"file:{last}"
            elif SCRIPT.search(behind[0]):
                self._file(behind[0])
                behind = behind[1:]
            else:
                return
        elif first in STARTERS:
            behind = behind[1:] if behind and behind[0].lower() == "-file" else behind
            if behind and behind[0] == "--test":
                self.thing = "tests"
            elif behind and SCRIPT.search(behind[0]):
                self._file(behind[0])
            else:
                return
            behind = behind[1:]
        elif first in TESTS:
            self.thing = "tests"
        elif SCRIPT.search(first):
            self._file(said[0])
        elif re.fullmatch(r"[\w.+-]+", first):
            self.thing = f"program:{first}"
        self.switches = [w for w in behind if _SWITCH.match(w)]
        self.words = [w.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower() for w in behind if not _SWITCH.match(w)]
        if self.thing == "tests":
            self.words = [re.sub(r"^tests?\.", "", w.removesuffix(".py")) for w in self.words if w not in ("discover", "tests", "test", ".", "")]

    def _file(self, path: str) -> None:
        self.at, stem = path, SCRIPT.sub("", path.replace("\\", "/").rsplit("/", 1)[-1]).lower()
        self.thing = "file:" + (Path(path.replace("\\", "/")).parent.name.lower() if stem == "__main__" else stem)

    def key(self) -> tuple:
        return " ".join(self.text.split()), str(self.cwd), tuple(sorted(self.env.items()))


def same_wish(a: Form, b: Form) -> bool:
    """The same file or program with the same words behind it, written in another way."""
    if not a.thing or a.thing != b.thing or a.key() == b.key() or len(a.words) != len(b.words):
        return False
    off = [n for n, (x, y) in enumerate(zip(a.words, b.words)) if x != y]
    return not off or off == [0] and a.thing.startswith("program:") and a.words[0].isalpha() and difflib.SequenceMatcher(None, a.words[0], b.words[0]).ratio() >= 0.75


def only_started(a: Form, b: Form) -> bool:
    """Only the folder, a variable or what starts it is another: the program was asked for exactly the same."""
    return a.words == b.words and sorted(a.switches) == sorted(b.switches) and (a.cwd != b.cwd or a.env != b.env or a.start != b.start)


def plain(a: Form, b: Form) -> bool:
    """May the app put one for the other by itself? tar -tzf and tar -xzf are two different wishes; --lits and --list are one."""
    if a.thing == "tests" and b.thing == "tests":
        return True
    old, new = [s for s in a.switches if s not in b.switches], [s for s in b.switches if s not in a.switches]
    if len(old) != len(new):
        return False
    bare = lambda s: re.split(r"[=:]", s.lstrip("-/"), maxsplit=1)      # noqa: E731
    for s in old:
        near = [n for n in new if bare(n)[1:] == bare(s)[1:] and (bare(n)[0] == bare(s)[0] or min(len(bare(n)[0]), len(bare(s)[0])) >= 4 and not re.match(r"no-?|un", bare(n)[0] if len(bare(n)[0]) > len(bare(s)[0]) else bare(s)[0])
                                    and difflib.SequenceMatcher(None, bare(n)[0], bare(s)[0]).ratio() >= 0.7)]
        if not near:
            return False
        new.remove(near[0])
    return True


def secret(*texts) -> bool:
    return any(SECRET.search(str(t)) or re.search(r"\b(?:sk|ghp|hf|xox[bp])[-_]\w{12,}", str(t)) for t in texts)


def of_project(one: dict, text: str, root: Path) -> bool:
    """Does this correction hang on the files of one project: a folder, a file, its tests, its own Python?"""
    if "cwd" in one or one.get("env") or Form(text, root).thing == "tests" or str(root).lower() in f"{one['find']} {one['put']}".lower():
        return True
    for word in {*build.words(one["find"]), *build.words(one["put"])}:
        if re.search(r"[\\/]", word) and not _SWITCH.match(word) or re.search(r"\w\.[A-Za-z]\w{0,4}$", word) and not word.lower().endswith((".exe", ".com")):
            return True
        try:
            if word not in ("", ".") and (root / word).exists():
                return True
        except (OSError, ValueError):
            continue
    return False


def stamp_of(form: Form, failed: Form, where) -> str:
    """The file whose own way of being called this is about ("" = none): when that file changes, the old form gets a new try. where(word, cwd) -> Path of a program."""
    from .desk_help import stamp
    if form.thing.startswith("file:"):
        place = form.cwd / form.at
        return stamp(place) if form.at and place.is_file() and (sorted(form.switches) != sorted(failed.switches) or form.words != failed.words) else ""
    place = where(form.start, form.cwd) if form.thing.startswith("program:") and " " not in form.start else None
    return stamp(place) if place else ""


def moved_on(stamp: str) -> bool:
    from .desk_help import stamp as now
    return bool(stamp) and now(Path(stamp.split("|")[0])) != stamp


def absent(form: Form) -> list[str]:
    """Files the failed line names that were not there: once one is there, the line is tried again."""
    return [w for w in build.words(form.text)[:20] if re.search(r"\w\.\w{1,5}$", w) and len(w) < 200 and not (form.cwd / w).exists()][:5]


def code_changed(root: Path, since: float) -> bool:
    """Was code of the project written after this moment? Then nobody knows whether the other form helped or the change."""
    from .code import index
    return any(changed / 1e9 > since for _p, _size, changed in index.files(Path(root)))
