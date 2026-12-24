"""CODING, the ground of it (pieces/code): the changes of a job, a check that is run, the permission, the saving.
The project stays as it is until a change is proved: a change lives in the job, is put on the disk only while the check runs, and is taken off again at once (trial).
Killed in between: the next start puts it right. How a file is written (line ends, a mark at the start, its signs) stays as it was."""
from __future__ import annotations

import base64
import copy
import difflib
import re
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from .. import textfile
from ..code import live
from ..policy import NotRun
from . import checks, finders, tools

SECONDS = 150                                         # a check of a small program that is not through by then never ends


# ---------- files: how they are written stays as it was ----------
def full(s, name: str) -> Path:
    return Path(s.job.root) / name


def inside(s, name) -> str:
    """The name as it stands in the project, "" when it is no good name for a file in there."""
    text = str(name or "").strip().strip("\"'`").replace("\\", "/")
    root = Path(s.job.root).resolve()
    try:
        p = (Path(text) if Path(text).is_absolute() else root / text).resolve()
        got = p.relative_to(root).as_posix()
    except (ValueError, OSError):
        return ""
    parts = got.split("/")
    if got in ("", ".") or len(got) > 200 or any(x in tools.SKIP or x.startswith(".") or re.search(r"[<>:\"|?*\x00-\x1f]|[. ]$", x) or re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", x) for x in parts) or not Path(got).suffix:
        return ""
    return got


def flat(raw: str) -> str:
    return raw.replace("\r\n", "\n")


def text_of(s, name: str) -> str:
    """The file as this job has it: with the changes that stand."""
    if name in s.d["now"]:
        return s.d["now"][name]
    try:
        return flat(textfile.load(full(s, name))[0])
    except (OSError, ValueError):
        return ""


def as_bytes(s, name: str, text: str) -> bytes:
    """The new text the way the old file was written. ValueError when a sign does not fit into it."""
    was = s.d["was"].get(name)
    if was is None:
        near = next((p for n, p in finders.files(s.job).items() if Path(n).suffix == Path(name).suffix and n != name and n not in s.d["now"]), None)
        crlf = name.lower().endswith((".bat", ".cmd")) or bool(near and b"\r\n" in near.read_bytes()[:20000])
        return (text.replace("\n", "\r\n") if crlf else text).encode("utf-8-sig" if name.lower().endswith(".ps1") and not text.isascii() else "utf-8")
    data = base64.b64decode(was)
    enc, raw = decoded(data)
    out = text
    if "\r\n" in raw and "\n" not in raw.replace("\r\n", ""):
        out = text.replace("\n", "\r\n")
    elif "\r\n" in raw:                               # some lines so, some so: only the new ones are ours
        old, new = raw.split("\n"), text.split("\n")
        match = difflib.SequenceMatcher(None, [x.rstrip("\r") for x in old], new, autojunk=False)
        out = "\n".join(x for op, a, b, c, d in match.get_opcodes() for x in (old[a:b] if op == "equal" else new[c:d]))
    try:
        return out.encode(enc)
    except UnicodeEncodeError as exc:
        raise ValueError(f"{name} is written in {enc}, which has no {text[exc.start:exc.end]!r}: write it without that sign") from None


def decoded(data: bytes) -> tuple[str, str]:
    """(how it is written, its text)."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16", data.decode("utf-16", "replace")
    for enc in ("utf-8-sig" if data[:3] == b"\xef\xbb\xbf" else "utf-8", "cp1252"):
        try:
            return enc, data.decode(enc)
        except UnicodeDecodeError:
            continue
    return "latin-1", data.decode("latin-1")


def _put(path: Path, data: bytes | None) -> None:
    for n in range(8):                                # Windows: a virus scanner or an editor may hold it for a moment
        try:
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            return
        except PermissionError:
            if n == 7:
                raise
            time.sleep(0.1 * (n + 1))


def keep_old(s, name: str) -> None:
    """How it was, before the first change of it."""
    if name not in s.d["was"]:
        p = full(s, name)
        s.d["was"][name] = base64.b64encode(p.read_bytes()).decode() if p.is_file() else None
        up, new = p.parent, []
        while up != Path(s.job.root) and not up.exists():
            new.append(up.relative_to(s.job.root).as_posix())
            up = up.parent
        s.d["folders"] = [*s.d.get("folders", []), *new]


def as_it_was(s, names) -> None:
    """These files as before this job."""
    for name in names:
        was = s.d["was"].get(name)
        p, data = full(s, name), None if was is None else base64.b64decode(was)
        if (p.read_bytes() if p.is_file() else None) != data:
            _put(p, data)
    for folder in s.d.get("folders", []):             # made for a new file only
        try:
            full(s, folder).rmdir()
        except OSError:
            pass


def recover(s) -> None:
    """The first thing after a kill: what lay on the disk only for a look goes."""
    if s.d.get("on_disk"):
        as_it_was(s, s.d["on_disk"])
        s.d["on_disk"] = []


@contextmanager
def trial(s, now: dict | None = None):
    """The changes are on the disk only inside of this."""
    now = dict(s.d["now"] if now is None else now)
    recover(s)
    if not now:
        yield
        return
    for name in now:
        keep_old(s, name)
    data = {name: as_bytes(s, name, text) for name, text in now.items()}
    s.d["on_disk"] = list(now)
    s.job.save()                                      # first written down, then done: a kill can not leave it like that
    try:
        for name, raw in data.items():
            _put(full(s, name), raw)
        yield
    finally:
        recover(s)


def others_hand(s) -> list[str]:
    """Files of ours that somebody else changed while we worked: then ours are out of date."""
    out = []
    for name, was in s.d["was"].items():
        p = full(s, name)
        if (base64.b64encode(p.read_bytes()).decode() if p.is_file() else None) != was:
            out.append(name)
    return out


# ---------- running: a check, the tests ----------
class _Clock:
    """The app's patience has no clock, so that long work may go on. A check that spins for ever needs one."""

    def __init__(self, real, most: float) -> None:
        self.real, self.most, self.over = real, most, False

    def __call__(self, programs, out, spent: float) -> str:
        if spent > self.most:
            self.over = True
            return "silent"
        return self.real(programs, out, spent)

    @property
    def said(self) -> str:
        return f"Stopped after {self.most:g} seconds: it never ends" if self.over else self.real.said


class _Desk:
    def __init__(self, real, most: float) -> None:
        self.__dict__.update(real=real, most=most)

    def __getattr__(self, name):
        return getattr(self.real, name)

    def __setattr__(self, name, value) -> None:
        setattr(self.real, name, _Clock(value, self.most) if name == "patient" and value else value)


def run(s, check: dict, before_undo=lambda: None, most: float = SECONDS) -> tuple[str, str, dict | None]:
    """checks.run with a clock, and what the program itself wrote or deleted is put back: a look changes nothing."""
    job = copy.copy(s.job)
    job.box = copy.copy(s.job.box)
    if job.box.desk is not None:
        job.box.desk = _Desk(job.box.desk, most)
    look = SimpleNamespace(job=job, d={}, args=s.args, tray=s.tray, ask_user=s.ask_user)
    point = tools.checkpoint(s.job.box, "code: before a look")
    try:
        state, said, need = checks.run(look, check)
        before_undo()
    finally:
        try:
            s.job.box.execute("undo", {"op": "back", "name": point})
        except Exception:                             # nothing was touched
            pass
    if state == "broken" and "it never ends" in said:
        return "wrong", f"it never ends (stopped after {most:g} seconds). " + said, None
    if state in ("wrong", "need") and (why := own_fault(s, check, said, need)):
        return "broken", why, None
    return state, said, need


def own_fault(s, check: dict, said: str, need: dict | None) -> str:
    """The check itself is at fault, not the program: then no change of the program can ever make it right (12-24: 14 of 20 failed runs had the right change at once, and lost it to such a check)."""
    root, wish = Path(s.job.root), f"{s.args.get('goal') or ''} {s.job.d.get('wish') or ''}".lower()
    gone = re.fullmatch(r"the program (\S+)", str((need or {}).get("what") or ""))
    if gone and check["how"] in ("command", "python") and gone[1].lower() not in wish and not (root / gone[1]).exists() and not any(gone[1] in text_of(s, n) for n in s.d["now"]) and re.search(rf"(?<![\w.]){re.escape(gone[1])}(?![\w.])", check["command"]):
        return f"the check itself uses {gone[1]}, which is no program of this PC: do it without, in Python with subprocess. {said[-300:]}"
    if check["how"] == "command" and re.search(r"ParserError|CommandNotFoundException|is not recognized as (?:an internal|the name)|was unexpected at this time", said) and not re.search(r"^Traceback", said, re.M):
        return f"the check is no command that can be run. {said[-400:]}"
    if check["how"] != "python":
        return ""
    trace = said.rpartition("Traceback (most recent call last)")[2]
    frames = [f.replace("\\", "/") for f in re.findall(r'File "([^"]+)", line \d+', trace)]
    if not frames or not all(re.search(r"/check-\w+\.py$|/subprocess\.py$|/run_check\.py$", f) for f in frames):      # it went through the program
        return ""
    slip = re.search(r"^(FileNotFoundError|NotADirectoryError|PermissionError|ModuleNotFoundError|AttributeError|json\.decoder\.JSONDecodeError): (.+)", trace, re.M)
    if not slip:
        return ""
    module = re.search(r"No module named '([\w.]+)'", slip[2])
    if module:
        stem = module[1].split(".")[-1]
        other = next((n for n in finders.files(s.job) if Path(n).stem == stem and Path(n).suffix.lower() not in (".py", ".pyw")), "")
        return f"{other} is no Python: it can not be imported. Run it with its own program" if other else f"the check itself has a mistake: {slip[0][:300]}" if s.d["kind"] == "fix" else ""
    if slip[1] == "AttributeError" and s.d["kind"] != "fix":      # what is not made yet
        return ""
    return f"the check itself has a mistake, the program was not even asked: {slip[0][:300]}"


def python(root) -> str:
    own = live.python_for(Path(root))
    return ("& " if tools.WINDOWS else "") + f'"{own}"' if Path(root).resolve() in Path(own).parents else "python"


def allowed(s, name: str, text: str) -> str:
    """The app's one permission check for writing this file. "" = yes; else why not. He is asked once for each file."""
    card = s.job.box.card("write_file")
    args = {"path": str(full(s, name)), "content": text}
    if name in s.d["granted"]:
        return ""
    try:
        asks = s.job.box.gate(card, args)
        if asks is None:
            return ""
        what, more = asks.get("summary") or f"May I change {name}?", str(asks.get("detail") or "")[:600]
    except NotRun as exc:
        if "never allowed" in str(exc):
            return str(exc)
        what, more = f"Your settings do not allow this by itself. May I change {name}, just for this job?", str(exc)[:300]
    except ValueError as exc:
        return str(exc)
    from .pieces.use_tool.v1 import yes
    said = s.ask_user(f"{what}\n{more}".strip(), ["yes", "no"], "yes")
    if not yes(said):
        return "you said no"
    s.d["granted"].append(name)
    return ""


def _save(s, name: str) -> str:
    text = s.d["now"][name]
    want, p = as_bytes(s, name, text), full(s, name)
    have = p.read_bytes() if p.is_file() else None
    enc, raw = decoded(want)
    box = s.job.box
    call = box.call_once if name in s.d["granted"] else box.call
    if enc in ("utf-8", "utf-8-sig") or have is None:
        got = call(box.card("write_file"), {"path": str(p), "content": ("\ufeff" if enc == "utf-8-sig" else "") + raw})
    else:
        got = call(box.card("edit_file"), {"path": str(p), "old_text": decoded(have)[1], "new_text": raw})
    if got.state not in ("ok", "news"):
        return got.text[-600:]
    if p.read_bytes() != want:                        # the tool wrote it in another way than the file was
        _put(p, want)
    return ""


def save(s) -> str:
    """The proved changes go into the project, over the app's own desk (so Undo knows them): all of them or none. "" or why it did not work."""
    recover(s)
    names = list(s.d["now"])
    for name in names:
        keep_old(s, name)
    s.d["on_disk"] = names
    s.job.save()
    try:
        for name in names:
            if why := _save(s, name):
                recover(s)
                return f"{name}: {why}"
    except BaseException:
        recover(s)
        raise
    s.d["on_disk"] = []
    return ""
