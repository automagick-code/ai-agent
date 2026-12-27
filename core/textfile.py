"""Text files as the model sees them: numbered lines, search, hints for a wrong path, and edits that forgive spacing."""
from __future__ import annotations

import codecs
import difflib
import fnmatch
import re
import time
from pathlib import Path

from .code.index import CODE
from . import home

LIMIT = 24_000                  # most characters one answer holds
SHOWN = 150                     # most matching lines one search shows
SECONDS = 30
SKIP = {".git", ".backup", ".trash", "__pycache__", "node_modules", "python3152", "Models", "runtime", "_old", "_ready", "archive", "versions", "Chats"}
NONE = "There is no file or folder "         # errors.harmless knows this start
_NUMBER = re.compile(r"^\s*\d+\| ?")


# ---------- reading ----------

def load(path: Path) -> tuple[str, str]:
    """(text, its encoding), so a changed file can be saved the way it was."""
    if path.stat().st_size > 5_000_000:
        raise ValueError("That file is too big to read.")
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):     # what PowerShell's > writes
        return data.decode("utf-16", "replace"), "utf-16"
    if b"\0" in data[:4096]:
        raise ValueError("That is not a text file.")
    for name in ("utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8", "cp1252"):
        try:
            return data.decode(name), name
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), "latin-1"


def rows(text: str) -> list[str]:
    """Lines counted as an editor counts them (splitlines would also cut at odd characters)."""
    out = text.replace("\r\n", "\n").split("\n")
    return out[:-1] if out[-1] == "" else out


def numbered(lines: list[str], first: int) -> str:
    return "\n".join(f"{n}| {line}" for n, line in enumerate(lines, first))


def read(path: Path, start=None, end=None) -> str:
    lines = rows(load(path)[0])
    if not lines:
        return "(empty)"
    start = max(int(start or 1), 1)
    last = min(int(end), len(lines)) if end else len(lines)
    if start > len(lines):
        return f"(The file has only {len(lines)} lines.)"
    if last < start:
        raise ValueError(f"end_line {last} is before start_line {start}.")
    out, size = [], 0
    for line in lines[start - 1:last]:
        if out and size + len(line) > LIMIT:
            break
        out.append(line if len(line) <= LIMIT else line[:LIMIT] + f" [this line is cut: {len(line)} characters]")
        size += len(line) + 7
    stop = start + len(out) - 1
    head = f"[{path.name}: lines {start}-{stop} of {len(lines)}. The number and | before each line are not in the file.]\n"
    more = f"\n[Cut off here. Go on with start_line {stop + 1}.]" if stop < last else ""
    return head + numbered(out, start) + more


# ---------- finding ----------

def files(folder: Path, skip=frozenset()):
    """Every file under folder. skip: full paths to leave out."""
    if folder.is_file():
        yield folder
        return
    for child in sorted(folder.iterdir()):
        if child.is_symlink() or child.name in SKIP or child in skip:
            continue
        try:
            yield from files(child, skip)
        except OSError:
            continue


def own(access, folder: Path) -> set[Path]:
    """The app's own saved chats, settings and logs. Left out of a search unless it starts inside them."""
    base = access.protected.parent
    mine = {access.protected, base / "logs", home.kept(base)}
    return {m for m in mine if folder != m and m not in folder.parents}


def short(access, path: Path) -> str:
    """As the other tools accept it: from the first folder, else the full path."""
    try:
        return path.relative_to(access.roots[0]).as_posix()
    except ValueError:
        return str(path)


def missing(access, path: Path) -> str:
    """What to say about a path that is not there: where the name does exist, and what is near."""
    near = path.parent
    while not near.is_dir() and near != near.parent:
        near = near.parent
    said = [f"{NONE}{path}."]
    elsewhere, started = [], time.monotonic()
    stem = path.stem.lower()
    for root in access.roots:
        try:
            for f in files(root, own(access, root)):
                if f.name.lower() == path.name.lower() or (f.stem.lower() == stem and f.suffix.lower() in CODE):
                    elsewhere.append(f)
                if len(elsewhere) >= 8 or time.monotonic() - started > 4:
                    break
        except OSError:
            continue
    if elsewhere:
        said.append("Found with that name: " + ", ".join(short(access, f) for f in elsewhere) + ".")
    try:
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in near.iterdir())
    except OSError:
        names = []
    close = difflib.get_close_matches(path.name, names, 5, 0.6)
    if close:
        said.append(f"Close names in {near}: " + ", ".join(close) + ".")
    if not elsewhere and not close and names:
        said.append(f"{near} holds: " + ", ".join(names[:40]) + (" ..." if len(names) > 40 else "") + ".")
    return " ".join(said)


def _fits(path: Path, folder: Path, only: list[str]) -> bool:
    if not only:
        return True
    inside = path.relative_to(folder).as_posix() if folder in path.parents else path.name
    return any(fnmatch.fnmatch(path.name.lower(), o) or fnmatch.fnmatch(inside.lower(), o) for o in only)


def _clip(line: str, at: int) -> str:
    line = line.rstrip()
    if len(line) <= 240:
        return line
    start = max(at - 80, 0)
    return ("..." if start else "") + line[start:start + 240] + ("..." if start + 240 < len(line) else "")


def _share(counts: list[int]) -> int:
    """How many lines each file may show, so one file does not push the others out."""
    each = 1
    while sum(min(n, each + 1) for n in counts) <= SHOWN and each < max(counts):
        each += 1
    return each


def search(access, folder: Path, text: str, only: str = "", around=0) -> str:
    """Lines holding text (upper or lower case). If that exact text is nowhere, it is tried as a pattern (a|b, def .*run)."""
    if not text.strip():
        raise ValueError("text is empty.")
    masks = [o.strip().lower().replace("\\", "/") for o in re.split(r"[,;]", str(only or "")) if o.strip()]
    around = min(max(int(around or 0), 0), 10)
    low, pattern = text.lower(), None
    if re.search(r"[\\|.*+?^$\[(]", text):
        try:
            pattern = re.compile(text, re.IGNORECASE)
        except re.error:
            pattern = None
    skip, exact, loose, kept, unread = own(access, folder), {}, {}, {}, []
    count, started, stopped = 0, time.monotonic(), False
    for path in files(folder, skip):
        if time.monotonic() - started > SECONDS:
            stopped = True
            break
        if not _fits(path, folder, masks):
            continue
        try:
            lines = rows(load(path)[0])
        except ValueError:
            if path.suffix.lower() in CODE | {".txt", ".md", ".json", ".log", ".csv"}:
                unread.append(path)
            continue
        except OSError:
            unread.append(path)
            continue
        count += 1
        hits = [(n, line.lower().find(low)) for n, line in enumerate(lines) if low in line.lower()]
        if hits:
            exact[path], kept[path] = hits, lines
        elif pattern and not exact:
            hits = [(n, m.start()) for n, line in enumerate(lines) if (m := pattern.search(line[:5000]))]
            if hits:
                loose[path], kept[path] = hits, lines
    found, notes = exact or loose, []
    where = short(access, folder)
    if stopped:
        notes.append(f"Stopped after {SECONDS} seconds: NOT everything was searched. Give a smaller path or files.")
    if unread:
        notes.append("Could not be read: " + ", ".join(short(access, p) for p in unread[:5]) + ("..." if len(unread) > 5 else ""))
    left_out = [s for s in skip if folder in s.parents and s.exists()]
    if left_out:
        notes.append("Left out: the app's own saved chats, settings and logs (give their path to search them).")
    if not found:
        said = f'No matches for "{text}" in {count} text files under {where}' + (f" ({only})" if masks else "") + "."
        words = {w.lower() for w in re.findall(r"\w+", text)}
        named = [short(access, p) for p in files(folder, skip) if p.stem.lower() in words and p.suffix.lower() in CODE][:5]
        if named:
            notes.insert(0, "Files with that name: " + ", ".join(named) + ".")
        return "\n".join([said] + [f"[{n}]" for n in notes])
    if not exact:
        notes.insert(0, "That exact text is nowhere, so it was read as a pattern.")
    order = sorted(found, key=lambda p: (p.suffix.lower() not in CODE, "test" in p.name.lower()))
    total, each = sum(map(len, found.values())), _share([len(h) for h in found.values()])
    out, size, shown, part = [], 0, 0, []
    for path in order:
        name, lines, hits = short(access, path), kept[path], found[path]
        block, at = [], {n: pos for n, pos in hits[:each]}
        near = sorted({k for n in at for k in range(max(n - around, 0), min(n + around + 1, len(lines)))})
        last = None
        for n in near:
            if around and last is not None and n != last + 1:
                block.append("--")
            last = n
            block.append(f"{name}:{n + 1}: {_clip(lines[n], at[n])}" if n in at else f"{name}-{n + 1}- {_clip(lines[n], 0)}")
        length = sum(map(len, block)) + len(block)
        if shown and (size + length > LIMIT or shown + len(at) > SHOWN):
            part.append(f"{name} ({len(hits)})")
            continue
        out += block + (["--"] if around else [])
        size, shown = size + length, shown + len(at)
        if len(hits) > len(at):
            part.append(f"{name} ({len(hits) - len(at)} more)")
    if part:
        notes.insert(0, f"Showing {shown} of {total} matching lines in {len(found)} files. Not shown: "
                     + ", ".join(part[:40]) + ("..." if len(part) > 40 else "") + ". Give path or files to see them.")
    else:
        notes.insert(0, f"{total} matching line{'s' * (total != 1)} in {len(found)} file{'s' * (len(found) != 1)}, all shown.")
    return "\n".join(out + [f"[{n}]" for n in notes])


# ---------- editing ----------

def _bare(text: str) -> str | None:
    """Without the line numbers read_file adds, when every line has one."""
    lines = text.replace("\r\n", "\n").split("\n")
    real = [x for x in lines if x.strip()]
    if not real or not all(_NUMBER.match(x) for x in real):
        return None
    return "\n".join(_NUMBER.sub("", x) for x in lines)


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def _shift(have: list[str], want: list[str]):
    """How the indentation differs, (add, remove), when that is the only difference. None: not the same lines."""
    shift = None
    for a, b in zip(have, want):
        if a.strip() != b.strip():
            return None
        if not a.strip():
            continue
        x, y = _indent(a), _indent(b)
        one = (x[:len(x) - len(y)], "") if x.endswith(y) else ("", y[:len(y) - len(x)]) if y.endswith(x) else None
        if one is None or (shift is not None and one != shift):
            return None
        shift = one
    return shift


def _trimmed(text: str) -> list[str]:
    lines = text.replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def _slip(lines: list[str], want: list[str]):
    """(where, the real lines) when old_text has the same words in the same order as ONE place and only a sign or two is wrong: a quote left out, two brackets the wrong way round. Else None.
    His model wrote the same wrong sign six times in a row and could not get out of it (test "logs", 12-27)."""
    words = [re.findall(r"\w+", w) for w in want]
    if sum(map(len, words)) < 3 or sum(len("".join(w)) for w in words) < 12:
        return None
    fits = []
    for i in range(len(lines) - len(want) + 1):
        real = lines[i:i + len(want)]
        if all(re.findall(r"\w+", r) == w for r, w in zip(real, words)):
            fits.append((i, real))
    if len(fits) != 1:
        return None
    signs = lambda rows_: re.sub(r"\s+", "", "".join(rows_))      # noqa: E731
    a, b = signs(want), signs(fits[0][1])
    off = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal")
    return fits[0] if off <= 3 else None


def _closest(lines: list[str], want: list[str]) -> str:
    """The part of the file most like what was asked for, as it really is."""
    wanted = [w.strip() for w in want]
    have = [line.strip() for line in lines]
    best, at = 0.0, None
    key = max(wanted, key=len, default="")
    alike = {h: difflib.SequenceMatcher(None, key, h).ratio() for h in set(difflib.get_close_matches(key, set(have), 5, 0.5))}
    for i in range(len(have)):
        score = sum(1 for a, b in zip(have[i:i + len(wanted)], wanted) if a == b and len(a) > 2)
        k = i + wanted.index(key) if key in wanted else i
        score += alike.get(have[k], 0) if k < len(have) else 0
        if score > best:
            best, at = score, i
    if at is None:
        return "Nothing in the file looks like it. Look with search_files or read_file first."
    a, b = max(at - 2, 0), min(at + len(wanted) + 2, len(lines), at + 60)
    return f"The closest part of the file really reads (lines {a + 1}-{b}):\n" + numbered(lines[a:b], a + 1)


def replace(text: str, old: str, new: str) -> tuple[str, int, int, str]:
    """(new text, first changed line, how many lines it has now, remark). ValueError says what to do instead."""
    crlf = "\r\n" in text
    remark = ""

    def ends(s: str) -> str:
        return s.replace("\r\n", "\n").replace("\n", "\r\n") if crlf else s

    if not old.strip():
        raise ValueError("old_text is empty. Give the exact lines to replace.")
    if old == new:
        raise ValueError("old_text and new_text are the same, so nothing was changed. To add a new function: leave old_text out and give only the new function, it goes to the end of the file.")
    count = text.count(ends(old))
    if not count and _bare(old) is not None:
        old, new = _bare(old), _bare(new) if _bare(new) is not None else new
        count = text.count(ends(old))
    if count > 1:
        spots, at = [], text.find(ends(old))
        while at >= 0 and len(spots) < 12:
            spots.append(str(text.count("\n", 0, at) + 1))
            at = text.find(ends(old), at + 1)
        raise ValueError(f"old_text must appear exactly once; it appears {count} times (lines {', '.join(spots)}). "
                         "Nothing was changed. Put more of the lines around it in old_text.")
    if count == 1:
        at = text.find(ends(old))
        put = ends(new)
        return text[:at] + put + text[at + len(ends(old)):], text.count("\n", 0, at) + 1, put.count("\n") + 1, remark
    want, lines = _trimmed(old), text.split("\n")
    plain = [x.rstrip("\r") for x in lines]
    places = [(i, s) for i in range(len(lines) - len(want) + 1)
              if plain[i].strip() == want[0].strip() and (s := _shift(plain[i:i + len(want)], want)) is not None]
    if len(places) == 1 and sum(len(w.strip()) for w in want) >= 4:
        at, (add, drop) = places[0]
        put = [(add + x[len(drop):] if x.startswith(drop) else add + x.lstrip()) if x.strip() else "" for x in _trimmed(new)]
        tail = "\r" if crlf else ""
        last = lines[at + len(want) - 1]
        body = [x + tail for x in put]
        if body and not last.endswith("\r"):              # the file's last line has no line end
            body[-1] = put[-1]
        out = lines[:at] + body + lines[at + len(want):]
        return "\n".join(out), at + 1, len(put), " (Only the spacing of old_text was different; the file's own spacing was kept.)"
    if len(places) > 1:
        raise ValueError(f"old_text fits {len(places)} places if spacing is ignored (lines "
                         + ", ".join(str(p[0] + 1) for p in places[:12]) + "). Nothing was changed. Put more lines in old_text.")
    if (slip := _slip(plain, want)):
        at, real = slip
        fix = {w.strip(): r.strip() for w, r in zip(want, real) if w.strip() != r.strip()}
        put = "\n".join(_indent(x) + fix[x.strip()] if x.strip() in fix else x for x in _trimmed(new))
        if put != "\n".join(real):
            made, first, lines_now, _ = replace(text, "\n".join(real), put)
            return made, first, lines_now, " (A sign was wrong in old_text; the file's own line was taken, also in new_text: " + "; ".join(fix.values())[:300] + ")"
    raise ValueError("old_text is not in the file, so nothing was changed. " + _closest(plain, want))


def _everywhere(text: str, old: str, new: str) -> tuple[str, str]:
    """Every place at once. (new text, what to tell the model)."""
    if not old.strip() or old == new:
        return replace(text, old, new)[0], ""          # says what is wrong
    if "\r\n" in text:
        old, new = (x.replace("\r\n", "\n").replace("\n", "\r\n") for x in (old, new))
    count = text.count(old)
    if not count:
        return replace(text, old, new)[0], ""
    spots, at = [], text.find(old)
    while at >= 0 and len(spots) < 40:
        spots.append(str(text.count("\n", 0, at) + 1))
        at = text.find(old, at + len(old))
    return text.replace(old, new), f" {count} place(s) changed, on the old lines {', '.join(spots)}{'...' if count > 40 else ''}."


def named(access, folder: Path, name: str) -> str:
    """Files and folders with this name, or fitting a * pattern."""
    mask = name.strip().strip("\"'").replace("\\", "/").lower()
    if not mask.strip("*?/") and folder == Path(folder.anchor):      # * in a folder is a fair wish: everything in it (12-26)
        raise ValueError("name is too general. Give part of the name, or something like *.py.")
    mask = mask if mask.strip("?/") else "*"
    whole = any(c in mask for c in "*?")
    skip, out, started, stopped = own(access, folder), [], time.monotonic(), False
    todo = [folder]
    while todo:
        here = todo.pop()
        try:
            inner = sorted(here.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for p in inner:
            near = p.relative_to(folder).as_posix().lower()
            if (fnmatch.fnmatch(p.name.lower(), mask) or fnmatch.fnmatch(near, mask)) if whole else (mask in p.name.lower() or ("/" in mask and near.endswith(mask))):
                out.append(p)
            if p.is_dir() and not p.is_symlink() and p not in skip and p.name not in (SKIP - {"Models", "_old", "_ready", "archive", "versions", "Chats"}):
                todo.append(p)
        if time.monotonic() - started > SECONDS or len(out) > 2000:
            stopped = True
            break
    rows = []
    for p in out[:SHOWN]:
        try:
            rows.append(f"{short(access, p)}/" if p.is_dir() else f"{short(access, p)}  ({p.stat().st_size:,} bytes)")
        except OSError:
            rows.append(short(access, p))
    tail = f"\n[{len(out)} found" + (f", the first {SHOWN} shown" if len(out) > SHOWN else "") + ("; stopped early, NOT everything was searched" if stopped else "") + "." + (f" These names begin in {access.roots[0]}" if any(not Path(r).is_absolute() for r in rows) else "") + "]"
    return ("\n".join(rows) or f'Nothing is called "{name}" under {short(access, folder)}.') + tail


def at_end(text: str, new: str, path: Path) -> tuple[str, int, int, str]:
    """Added behind the last line, with the empty lines that belong between two functions of a Python file."""
    crlf, body, new = "\r\n" in text, text.replace("\r\n", "\n").rstrip("\n"), new.replace("\r\n", "\n").strip("\n")
    if path.suffix == ".py" and re.search(r'^if __name__ == ["\']__main__["\']', body, re.M) and re.match(r"(?:def|class|async def|@)", new):
        raise ValueError("This file ends with its start (if __name__ == ...). A function belongs before that: use edit_file with old_text and put it there.")
    gap = "\n" * (3 if path.suffix == ".py" and re.match(r"(?:def|class|async def|@)", new) else 1) if body else ""
    made = f"{body}{gap}{new}\n"
    return made.replace("\n", "\r\n") if crlf else made, body.count("\n") + len(gap) + 1 if body else 1, new.count("\n") + 1, "Added at the end of the file."


def edit(path: Path, old: str, new: str, every: bool = False) -> tuple[str, str, str, str]:
    """(old text, new text, encoding, what to tell the model). Nothing is written here."""
    text, encoding = load(path)
    if every:
        made, said = _everywhere(text, old, new)
        return text, made, encoding, said
    if not old.strip() and new.strip():               # 22 of 79 edits in a long run changed nothing: it wanted to add a function at the end and had no way to say so (12-25)
        made, first, count, remark = at_end(text, new, path)
    else:
        made, first, count, remark = replace(text, old, new)
    lines = rows(made)
    a, b = max(first - 3, 1), min(first + count + 2, len(lines), first + 60)
    return text, made, encoding, f"{remark}\nIt now reads:\n{numbered(lines[a - 1:b], a)}"


def save(path: Path, text: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = text.encode(encoding)
    except UnicodeEncodeError:           # a new character the old encoding does not have
        data = text.encode("utf-8")
    path.write_bytes(data)
