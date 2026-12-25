"""Mends a command that was wrong: known fixes from the card of the tool "run", then fixes by code, then one short question to a model.
What is mended may never do more than what was asked for: see too_much()."""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from . import cards, danger, desk_build as build, kinds, shell
from .desk_sort import COMMAND, UNSURE, Why, _Where
from .lang import tools as lang_tools

CARD = "run"
SYSTEM = "You mend one command line. You do not do the work, and you do not change the program. The mended command does the same as was wanted, nothing more. Answer in English."
SHAPE = {"type": "object", "required": ["mend", "command", "why"], "properties": {"mend": {"enum": ["a corrected command", "it can not be mended here"]}, "command": {"type": "string", "maxLength": 600}, "why": {"type": "string", "maxLength": 160}}}
CD = re.compile(r"^\s*(?:cd|Set-Location|pushd)\s+(?:/d\s+|-Path\s+)?(\"[^\"]+\"|'[^']+'|[^;&|\n]+?)\s*(?:;|&&|\n)\s*(.+)$", re.S | re.I)
QUIET = re.compile(r"^\s*(?:$|(?:cd|Set-Location|pushd|popd|echo|Write-\w+|ls|dir|cat|type|pwd|where|which|findstr|grep|rg|tree|chcp|export|set|source|Get-\w+|Test-Path|Select-\w+|if|then|fi)\b|\$env:|\$\w+\s*=|[A-Za-z_]\w*=\S*\s*$|(?:&\s*)?\S*(?:python[\d.]*|py)(?:\.exe)?\s+(?:-m\s+(?:unittest|pytest|py_compile)\b|--version|-V)|pytest\b|git\s+(?:status|diff|log|show)\b)", re.I)
FORCE = re.compile(r"(?<!\S)(?:-\w*[rf]\w*|-Recurse|-Force|--force|--hard|--no-preserve-root|/[sqf]|--delete|--yes|-y)(?!\S)", re.I)


class Fix:
    def __init__(self, text: str, cwd: Path, why: str, words: list | None = None, tests: bool = False, by: str = "code") -> None:
        self.text, self.cwd, self.why, self.words, self.tests, self.by = text, Path(cwd), why, words, tests, by

    def key(self) -> tuple:
        return re.sub(r"\s+", " ", self.text.strip()), str(self.cwd)


def of(b, why: str) -> Fix:
    return Fix(b.text, b.cwd, why, b.words, b.tests)


# ---------- what is never done ----------
def ran_already(command: str, why: Why) -> str:
    """A line of several commands: one of them may have done its work already, a second time would do it twice."""
    if why.cause in ("quoting", "bash") and "does not understand this line" in why.why:
        return ""                                     # nothing of it ran
    rows = [r for part in shell._split(command, ";") for a in shell._split(part, "&&") for o in shell._split(a, "||") for r in (o.split("\n") if "<<" not in o and '"' not in o and "'" not in o else [o])]
    busy = [r.strip() for r in rows if not QUIET.match(r)]
    return f"of this line, \"{busy[0][:80]}\" may have run already; it is not run twice. Send the part that failed by itself" if len(busy) > 1 else ""


def too_much(old: str, new: str, old_cwd: Path, new_cwd: Path, model: bool = False) -> str:
    """"" = the new command does no more than the old one. Only what stands in the lines counts here; the gate reads the scripts."""
    nowhere = Path("/nowhere-at-all")
    a, b = kinds.look(old, nowhere)[0], kinds.look(new, nowhere)[0]
    more = set(b) - set(a) - {"scripts"}
    if more:
        return f"it would also do this: {', '.join(sorted(more))}"
    plain = lambda t: re.sub(r"\d?>\s*(?:\$null|/dev/null|nul\b|&\d)", "", t, flags=re.I)   # noqa: E731
    if len(kinds._WRITES.findall(plain(new))) > len(kinds._WRITES.findall(plain(old))) and not re.search(r"\bmkdir\b|\bcat\s*<<", old):
        return "it would write something the first one did not"
    said = lambda t: {w.replace("\\", "/").removeprefix("./").lower() for w in build.words(t)}   # noqa: E731
    if set(a) - {"scripts"} or kinds._WRITES.search(plain(old)):      # it deletes, writes, sends ..: only its form may change, nothing it works on
        if old_cwd != new_cwd:
            return "a command that changes something is not moved to another folder"
        if set(map(str.lower, FORCE.findall(new))) - set(map(str.lower, FORCE.findall(old))):
            return "it would delete or change with more force"
        extra = {w for w in said(new) - said(old) if not re.match(r"[-&|;<>$]", w) and not danger.DELETE.fullmatch(w) and not kinds._WRITES.fullmatch(w)}
        if extra and (model or re.search(r"[*?]", " ".join(extra)) or "delete" in a):
            return f"it would work on something else: {', '.join(sorted(extra))[:120]}"
    if model:
        code = re.search(r"(?:^|\s)-(?:c|e)\s", old)
        if re.search(r"(?:^|\s)-(?:c|e)\s", new) and not code:
            return "it is other code, not the same command"
        if code and difflib.SequenceMatcher(None, re.sub(r"\W+", " ", old), re.sub(r"\W+", " ", new)).ratio() < 0.7:
            return "it is other code, not the same command"
        if not code:
            was = said(old)
            names = {re.sub(r"\.\w+$", "", p) for w in was for p in re.split(r"[/.:\s]", w) if p} | was
            for w in said(new):
                if re.search(r"\.(?:py|js|ps1|bat|cmd|exe|sh)$", w) and not difflib.get_close_matches(re.sub(r"\.\w+$", "", w.rsplit("/", 1)[-1]), names, 1, 0.75):
                    return f"it would start {w}, which nobody asked for"
            for w in _asked(old):
                if not any(w in n for n in said(new)) and not difflib.get_close_matches(w, said(new), 1, 0.6):
                    return f"it leaves out \"{w}\", which was asked for"
            for w in _asked(new):
                if not any(w in n for n in was) and not difflib.get_close_matches(w, was, 1, 0.6):
                    return f"it adds \"{w}\", which nobody asked for"
    return ""


def _asked(command: str) -> list[str]:
    """The words behind the program: what it is to do. No switches, no paths, nothing of a shell."""
    m = re.search(r"\.(?:py|js|ps1|bat|cmd|exe|sh)[\"']?\s+(.*)$", command, re.S)
    return [w.lower() for w in build.words(m[1]) if re.fullmatch(r"[\w.,@+-]+", w) and not w.startswith("-")] if m else []


# ---------- known fixes ----------
def folder_of(cwd: Path, root: Path) -> str:
    return "" if cwd == root else cwd.relative_to(root).as_posix() if root in cwd.parents else str(cwd)


def known(command: str, cwd: Path, root: Path, project) -> list[Fix]:
    """What helped before: here first, then what helped in two projects."""
    rows = [f for r in reversed(cards.find(CARD, project)) for f in reversed(r["card"].get("fixes") or [])]
    out = []
    for one in rows:
        new, used, _keep = cards.fix(command, [one])
        place = root / one["cwd"] if one.get("cwd") else root if one.get("cwd") == "" else cwd
        if used and place.is_dir():
            out.append(Fix(new, place, one.get("why") or "helped before", by="card"))
        elif one.get("find") == command and place.is_dir() and place != cwd:
            out.append(Fix(command, place, one.get("why") or "helped before", by="card"))
    return out


def difference(old: str, new: str) -> tuple[str, str]:
    """The piece that changed, whole words; the whole line when something was only added or the piece says too little."""
    a, b = old.split(" "), new.split(" ")
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    e = 0
    while e < min(len(a), len(b)) - n and a[-1 - e] == b[-1 - e]:
        e += 1
    find, put = " ".join(a[n:len(a) - e]), " ".join(b[n:len(b) - e])
    if len(re.sub(r"\W", "", find)) < 3 or not put or n + e == 0 or find.count("'") % 2 or find.count('"') % 2:
        return old, new
    return find, put


def keep(old: str, new: Fix, cwd: Path, root: Path, why: str, project, opt=None) -> str:
    """Writes a fix that worked on the card: for this project; for all once it helped in a second one. Says where it went, "" = nowhere."""
    if project is None or new.by == "card" and any(f.get("cwd", None) == _place(new, cwd, root) and cards.fix(old, [f])[0] == new.text for r in cards.find(CARD, None, exact=True) for f in r["card"].get("fixes") or []):
        return ""
    if opt is not None:
        try:
            cards.may("fix", opt)
        except ValueError:
            return ""
    find, put = difference(old, new.text) if old != new.text else (old, old)
    if len(find) > 300 or "\n" in find + put or re.search(r"\{[a-z]\}", find + put):
        return ""                                     # a long piece of code helps nobody a second time
    one = {"find": find, "put": put, "keep_first": "", "keep_last": "", "why": why[:160]}
    if (place := _place(new, cwd, root)) is not None:
        one["cwd"] = place
    same = lambda f: f.get("find") == find and f.get("put") == put and f.get("cwd") == one.get("cwd")   # noqa: E731
    everywhere = next(iter(cards.find(CARD, None, exact=True)), None)
    if everywhere and any(map(same, everywhere["card"].get("fixes") or [])):
        return ""
    others = [r for r in cards.every() if r["name"] == CARD and r["project_id"] not in (None, project) and any(map(same, r["card"].get("fixes") or []))]
    for_all = bool(others) and not Path(put.strip("\"'")).is_absolute()
    if for_all:
        _save(everywhere, one, None, "it helped in a second project")
    here = next(iter(cards.find(CARD, project, exact=True)), None)
    if not (here and any(map(same, here["card"].get("fixes") or []))):
        _save(here, one, project, "it was wrong before and worked like this")
        return "all projects" if for_all else "this project"
    return "all projects" if for_all else ""


def _place(new: Fix, cwd: Path, root: Path) -> str | None:
    return folder_of(new.cwd, root) if new.cwd != cwd else None


def _save(row: dict | None, one: dict, project, why: str) -> None:
    card = dict(row["card"]) if row else {}
    card["fixes"] = [*(card.get("fixes") or []), one][-40:]
    cards.save(CARD, row["kind"] if row else "built in", card, f"fix: {one['find']} -> {one['put']}"[:300], why, "the app", project, "kept")


# ---------- by code ----------
def by_code(command: str, cwd: Path, root: Path, why: Why, windows: bool, wish: str = "") -> list[Fix]:
    """The mends the app knows itself, the likeliest first."""
    out, at = [], _Where(command, root, cwd)
    m = CD.match(command)
    inside, rest = (m[1].strip("\"'"), m[2].strip()) if m else ("", command.strip())

    def tests(target: str, said: str) -> None:
        try:
            out.append(of(build.tests(root, target, windows), said))
        except ValueError:
            pass

    def program(target: str, args: list, said: str) -> None:
        try:
            out.append(of(build.program(root, target, args, windows), said))
        except ValueError:
            pass
    args = _behind(command, at.script)
    testfile = re.search(r"(?:^|/)test_\w+\.py$", at.script or "")
    if why.cause == "quoting":
        code = lang_tools.compiles(rest) if re.search(r"-c\s", rest) else ""
        if code:
            parts = ["python", "-c", code]
            out.append(Fix(build.line(parts, windows), at.cwd or cwd, "the code is handed over whole", parts))
    if why.cause == "folder" and m and not (cwd / inside).is_dir():
        last = inside.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        place = next((p for p in (root / inside, root / last) if p.is_dir()), None)
        if place is None and (last == root.name or not nearest_folder(last, root)):
            place = root
        place = place or nearest_folder(last, root)
        out.append(Fix(rest, place, f"there is no folder {inside}; it runs in {folder_of(place, root) or 'the main folder of the project'}"))
    if why.cause == "folder" and at.script and why.name != at.cd:
        script = _script(at, root)
        if script:
            for place in (root, script.parent):
                if (place / why.name).exists() and place != at.cwd:
                    out.append(_from(place, script, args, windows, f"{why.name} lies in {folder_of(place, root) or 'the main folder'}, so it starts there"))
    if why.cause == "no tests" or why.cause in ("module", "module file") and (at.testing or testfile) or why.cause == "folder" and at.testing:
        tests(at.script if testfile and not at.testing else _tests_in(rest), "this is how the tests of this project are started")
        if at.testing and why.cause == "no tests" and not why.name:
            tests("", "all tests of this project")
    elif why.cause in ("module", "module file", "relative") and at.script:
        script = _script(at, root)
        home = next((h for h in at.homes(why.name) if h in ("src", "lib", "python")), None) if why.name else None
        if script and why.cause == "relative" or script and script.parent != root and "" in at.homes(why.name):
            top = build.above(script.parent, root) if why.cause == "relative" else root
            if root in script.parents:
                parts = [build.python(root, top), "-m", script.relative_to(top).with_suffix("").as_posix().replace("/", "."), *args]
                out.append(Fix(build.line(parts, windows), top, "started as a part of its project, so its imports work", parts))
        elif home and script and root in script.parents:
            run = build.line([build.python(root, root), script.relative_to(root).as_posix(), *args], windows)
            out.append(Fix(f"$env:PYTHONPATH='{home}'; {run}" if windows else f"PYTHONPATH={home} {run}", root, f"the project's own files lie in {home}"))
        elif script and script.parent == root and at.cwd != root:
            program(script.name, args, "started from the project's folder")
    elif why.cause in ("module", "module file"):
        name = re.sub(r"\.pyw?$", "", why.name.replace("\\", "/")).replace(".", "/")
        hit = next((f for f in (name + ".py", name + "/__main__.py") if f in at.files), "") or next(iter(build.nearest(name + ".py", root, at.files)), "")
        if hit:
            program(hit, _behind(command, at.module), "this is how it is started")
    if why.cause == "script":
        hit = build.nearest(why.name, root, at.files)
        full = [f for f in at.files if " " in f and f in command.replace("\\", "/")]
        if len(full) == 1:
            behind = command.replace("\\", "/").split(full[0], 1)[1]
            program(full[0], build.words(behind), "a name with a blank stands in quotes")
        elif len(hit) == 1:
            (tests if testfile and "__main__" not in (root / hit[0]).read_text(encoding="utf-8", errors="replace") else lambda t, said: program(t, args, said))(hit[0], f"the file is {hit[0]}")
    if why.cause == "path" and why.name:
        base = why.name.replace("\\", "/").rsplit("/", 1)[-1]
        hit = [f for f in at.files if f.rsplit("/", 1)[-1].lower() == base.lower()]
        if len(hit) == 1:
            spot = re.compile(r"(?<![\w./\\-])(?:[\w.\\/:-]*[\\/])?" + re.escape(base) + r"(?![\w])")
            text = build.os.path.relpath(root / hit[0], at.cwd or cwd).replace("\\", "/")
            out.append(Fix(spot.sub(lambda _m: text, command, count=1), cwd, f"the file is {hit[0]}"))
    if why.cause == "start":
        name = (why.name or "").replace("\\", "/").removeprefix("./")
        hit = build.nearest(name or at.words[0], root, at.files) if name or at.words else []
        if windows and re.match(r"\s*[\"']", rest):
            out.append(Fix(command.replace(rest, "& " + rest, 1), cwd, "a program in quotes is started with & in PowerShell"))
        elif len(hit) == 1:
            program(hit[0], _behind(command, name.rsplit("/", 1)[-1] if name else at.words[0]), "this is how the file is started")
    if why.cause == "word":
        plain = why.name.replace("py.test", "pytest")
        if plain in ("pytest", "unittest"):
            if plain == "pytest" and build.has_pytest(root):
                out.append(Fix(_swap(command, why.name, "python -m pytest"), cwd, "pytest is started through python"))
            tests(_tests_in(rest), "this is how the tests of this project are started")
        elif plain in ("pip", "pip3", "mypy", "ruff", "black"):
            out.append(Fix(_swap(command, why.name, f"python -m {plain.rstrip('3')}"), cwd, f"{plain} is started through python"))
        else:
            near = (difflib.get_close_matches(plain, ["python", "node", "npm", "git", "pytest"], 1, 0.75) or [""])[0] if plain not in ("python3", "py") else "python"
            if near:
                out.append(Fix(_swap(command, why.name, near), cwd, f"it is called {near} here"))
    if why.cause == "npm":
        homes = [root / Path(f).parent for f in at.files if f.rsplit("/", 1)[-1] == "package.json"]
        scripts = build.package(at.cwd or root).get("scripts") or {}
        m2 = re.search(r"Missing script: [\"']?([\w:.-]+)", why.why)
        if m2 and (near := difflib.get_close_matches(m2[1], list(scripts), 1, 0.6)):
            out.append(Fix(re.sub(r"(?<![\w:.-])" + re.escape(m2[1]) + r"(?![\w:.-])", near[0], command, count=1), cwd, f"the script is called {near[0]}"))
        elif not m2 and len(homes) == 1:
            out.append(Fix(rest, homes[0], "started where package.json lies"))
    if windows and (why.cause in ("bash", "quoting", "word") or why.kind == UNSURE):
        other = powershell(command)
        if other != command:
            out.append(Fix(other, cwd, "written for PowerShell, not for bash"))
    return out


def nearest_folder(name: str, root: Path) -> Path | None:
    folders = sorted({p for f in build.files(root) for p in Path(f).parents if str(p) != "."})
    same = [f for f in folders if f.name.lower() == name.lower()]
    return root / same[0] if len(same) == 1 else None


def _swap(command: str, word: str, new: str) -> str:
    return re.sub(r"(?<![\w./\\-])" + re.escape(word) + r"(?:\.exe)?(?![\w./\\-])", lambda _m: new, command, count=1, flags=re.I)


def _behind(command: str, name: str) -> list[str]:
    """The words behind the script, up to the next command."""
    said = [w for w in build.words(command)]
    at = next((n for n, w in enumerate(said) if name and w.replace("\\", "/").endswith(name)), None)
    out = []
    for w in said[at + 1:] if at is not None else []:
        if w in (";", "&&", "||", "|", ">", ">>") or re.match(r"\d?>", w):
            break
        out.append(w)
    return out


def _script(at: _Where, root: Path) -> Path | None:
    for place in (at.cwd, root):
        if at.script and place and (place / at.script).is_file():
            return (place / at.script).resolve()
    hit = build.nearest(at.script, root, at.files) if at.script else []
    return (root / hit[0]).resolve() if len(hit) == 1 else None


def _from(place: Path, script: Path, args: list, windows: bool, why: str) -> Fix:
    parts = ["python" if script.suffix in (".py", ".pyw") else "node", build.os.path.relpath(script, place).replace("\\", "/"), *args]
    return Fix(build.line(parts, windows), place, why, parts)


def _tests_in(command: str) -> str:
    """Which tests a command wanted."""
    m = re.search(r"\s-p\s+(\S+\.py)", command)
    k = re.search(r"\s-k\s+(\"[^\"]+\"|'[^']+'|\S+)", command)
    if m and "*" not in m[1]:
        return m[1] + (f"::{k[1].strip(chr(34) + chr(39))}" if k else "")
    if k:
        return k[1].strip("\"'")
    m = re.search(r"(?:unittest|pytest|py\.test)(?:\.exe)?\s+(.*)$", re.split(r"\s*(?:;|&&|\||\d?>)\s*", command.strip())[0], re.S)
    rest = re.sub(r"(?<!\S)(?:discover|-[a-zA-Z]+|--\S+|-[st]\s+\S+)(?!\S)", " ", re.sub(r"-[stp]\s+(?:\"[^\"]*\"|'[^']*'|\S+)", " ", m[1])) if m else ""
    return next((w for w in reversed(build.words(rest)) if re.search(r"test", w, re.I) and w.strip("./\\") not in ("tests", "test")), "")


def powershell(command: str) -> str:
    """Bash as PowerShell writes it. Only pieces that mean exactly the same; nothing that deletes."""
    m = re.match(r"^\s*(?:python3?|py)\s*-?\s*<<\s*-?[\"']?(\w+)[\"']?\s*\n(.*?)\n\1\s*$", command, re.S)
    if m:
        return "python -c " + build.quote(m[2], True)
    out = re.sub(r"^\s*source\s+\S+activate\s*(?:&&|;)\s*", "", command)
    out = re.sub(r"(?:^|(?<=[;&|]))(\s*)export\s+(\w+)=(\"[^\"]*\"|'[^']*'|[^\s;&]*)", lambda m: f"{m[1]}$env:{m[2]}={_text(m[3])}", out)
    out = re.sub(r"^(\s*)((?:[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|[^\s;&]*)\s+)+)(?=\S)", lambda m: m[1] + "".join(f"$env:{a}={_text(b)}; " for a, b in re.findall(r"(\w+)=(\"[^\"]*\"|'[^']*'|\S*)\s", m[2])), out)
    for find, put in ((r"\bpython3\b(?!\.)", "python"), (r"(\d?)>\s*/dev/null", r"\1>$null"), (r"\|\s*head\s+(?:-n\s*|-)(\d+)", r"| Select-Object -First \1"), (r"\|\s*head(?=\s*(?:$|[;|&]))", "| Select-Object -First 10"),
                      (r"\|\s*tail\s+(?:-n\s*|-)(\d+)", r"| Select-Object -Last \1"), (r"\|\s*tail(?=\s*(?:$|[;|&]))", "| Select-Object -Last 10"), (r"\|\s*grep\s+-i\s+", "| Select-String "), (r"\|\s*grep\s+(?!-)", "| Select-String -CaseSensitive "),
                      (r"\|\s*wc\s+-l", "| Measure-Object -Line"), (r"(?:^|(?<=[;&]))(\s*)which\s+", r"\1Get-Command "), (r"(?:^|(?<=[;&]))(\s*)ls\s+-(?=[la]+\b)[la]+", r"\1Get-ChildItem -Force"),
                      (r"(?:^|(?<=[;&]))(\s*)mkdir\s+-p\s+(\S+)", r"\1New-Item -ItemType Directory -Force \2")):
        out = re.sub(find, put, out)
    return out


def _text(value: str) -> str:
    return value if value.startswith(("'", '"')) else f"'{value}'"


# ---------- by a model ----------
def question(wish: str, command: str, cwd: Path, root: Path, said: str, why: Why, tried: list, windows: bool, more: str = "") -> str:
    have = build.files(root)
    return (f"Wanted: {wish}\nThis ran: {command}\nIn the folder: {cwd}\nIt said:\n{said[:300] + chr(10) + '[...]' + chr(10) + said[-900:] if len(said) > 1300 else said}\n\n{more + chr(10) * 2 if more else ''}The app thinks: {why.why}.\n"
            + ("Tried already, did not help:\n" + "\n".join(f"- {t}" for t in tried) + "\n" if tried else "") + f"The shell: {'Windows PowerShell 5 (no bash)' if windows else 'sh on Linux'}. Files of the project: {', '.join(have[:60])}{' ...' if len(have) > 60 else ''}\n\n"
            "Which command does what was wanted? It must do the same, on the same files, and change or delete nothing more. It may begin with cd FOLDER;. "
            "When the command is right and the program can not do this (yet), or something must be installed: \"it can not be mended here\", command \"\", and why in one sentence.")


def by_model(ask, wish: str, command: str, cwd: Path, root: Path, said: str, why: Why, tried: list, windows: bool, more: str = "") -> tuple[Fix | None, str]:
    """(the mended command, "") or (None, why not)."""
    try:
        got = ask(question(wish, command, cwd, root, said, why, tried, windows, more), SHAPE, SYSTEM)
        text = str(got.get("command") or "").strip().strip("`").strip()
        reason = " ".join(str(got.get("why") or "").split())[:160]
        if got.get("mend") != "a corrected command" or not text:
            return None, reason or "no reason was given"
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        return None, f"the question brought no answer ({type(exc).__name__})"
    place, m = cwd, CD.match(text)
    if m and (root / m[1].strip("\"'")).is_dir():
        place, text = (root / m[1].strip("\"'")).resolve(), m[2].strip()
        if place != root and root not in place.parents:
            return None, "the mended command would leave the project"
    return Fix(text, place, reason or "corrected", by="model"), ""


def may_mend(why: Why) -> bool:
    return why.kind in (COMMAND, UNSURE)
