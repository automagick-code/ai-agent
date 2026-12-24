"""What FIND OUT can use, and its notebook. Each is a tool of the app's own code with a card, so it goes through USE A TOOL like every other; none of them changes anything.
The notebook belongs to the job: everything a tool brought is kept there whole, also for the next question. The model sees only what the app shows it."""
from __future__ import annotations

import codecs
import difflib
import hashlib
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..deepweb import pages
from . import pc, peek, places, tables
from .values import norm

WHOLE = "(the folder itself)"
KEPT, BIG = 400_000, 80_000_000                       # characters that are kept of one thing; bytes of a file that is read as text
PLACE = {"search_in_files": "files", "read_files": "files", "count_in": "files", "compare_files": "files", "calculate": "", "look_at_pc": "pc", "search_web": "web", "open_pages": "web"}
TELLS = {"search_in_files": "finds every line with one of these words, in all files or in the named ones", "read_files": "shows files", "count_in": "the app counts, adds up, sorts or filters rows, lines, words or files: exact, also with a million rows",
         "compare_files": "what is different between two files", "calculate": "the app reckons with figures that are known already", "look_at_pc": "ready looks at this computer", "search_web": "searches the web", "run_command": "runs his program once, to see what it really does"}
MINE = "\n(Note of the app: llama-server is the language model that answers right now. It belongs to this app and holds that memory only while the app is open.)"


# ---------- the notebook ----------
def book(job) -> list[dict]:
    return job.d.setdefault("book", [])


def keep(job, tool: str, what: str, text: str, *, at: str = "", title: str = "", date: str = "", place: str = "", of=None) -> dict:
    """Saved whole. The same thing found again takes the place of the old one. of: the files it comes from ([] = all), so that it is seen when they change."""
    rows = book(job)
    old = next((r for r in rows if (r["tool"], r["what"], r["at"]) == (tool, what, at)), None)
    row = old or {"n": 0 if tool == "list_files" else 1 + max((r["n"] for r in rows), default=0)}
    title = (title or what) + (" (only its start: it is too long to be shown whole)" if len(text) > KEPT else "")
    row.update({"tool": tool, "what": what, "text": text[:KEPT], "at": at, "title": title, "date": date, "from": place or PLACE.get(tool, ""), **({"of": list(of), "stamp": _stamp(job, of)} if of is not None else {})})
    if not old:
        rows.append(row)
    return row


def _stamp(job, names) -> str:
    """How these files are now; they may be changed while a question is being answered."""
    there, out = everything(job), []
    for n in names or there:
        try:
            st = there[n].stat()
            out.append(f"{n}:{st.st_mtime_ns}:{st.st_size}")
        except (KeyError, OSError):
            out.append(f"{n}: gone")
    return hashlib.sha1("\n".join(sorted(out)).encode("utf-8", "replace")).hexdigest()


def refresh(job) -> list[str]:
    """What was found in files that have changed since is not true any more: a file is read anew, a count or a search is thrown away (it is done again when it is needed)."""
    said, seen = [], {}
    for r in list(book(job)):
        if "stamp" not in r:
            continue
        key = tuple(r["of"])
        if key not in seen:
            seen[key] = _stamp(job, r["of"])
        if seen[key] == r["stamp"]:
            continue
        if r["tool"] == "read_files":
            text, why = text_of(everything(job).get(r["at"]), r["at"])
            r.update({"text": (text or f"{r['at']}: {why}")[:KEPT], "stamp": seen[key]})
            said.append(f"{r['at']} was changed since; it was read anew")
        else:
            book(job).remove(r)
            said.append(f"the files were changed since, so this no longer holds: {r['tool'].replace('_', ' ')} {r['what'][:80]}")
    return said


def tried(job) -> list[str]:
    """One line for each thing that is there already."""
    return [f"- {r['tool'].replace('_', ' ')}: {r['what'][:120]}" + (f" ({r['title'][:70]})" if r["from"] == "web" and r["tool"] == "open_pages" else "") for r in book(job)[-24:] if r["tool"] != "list_files"]


# ---------- the files ----------
def files(job) -> dict[str, Path]:
    """Everything in the folder that can be looked into, by its name there. Listed once per job, kept in the notebook as names only."""
    from ..workplan import moves
    return {n: p for n, p in everything(job).items() if (p.suffix.lower() in moves.TEXT or p.suffix.lower() in peek.DATA) and not moves.SKIP_DIRS & set(n.split("/")[:-1])}


def everything(job) -> dict[str, Path]:
    """All files of the folder, also pictures and programs that hold no text. 12-24: "which pictures are not used": nobody was told which pictures there are."""
    from .tools import SKIP
    if not job.root or not Path(job.root).is_dir():
        return {}
    root, out = Path(job.root), {}
    for folder, dirs, names in os.walk(root):         # it follows no links to folders: no circles, and nothing outside of his folder
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for n in sorted(names):
            p = Path(folder) / n
            if not n.startswith(".") and not (p.is_symlink() and not _inside(p, root)):
                out[p.relative_to(root).as_posix()] = p
        if len(out) > 20000:
            break
    return out


def _inside(p: Path, root: Path) -> bool:
    try:
        return p.exists() and p.resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError):                   # a link in a circle
        return False


def text_of(p: Path | None, name: str, whole: bool = False) -> tuple[str, str]:
    """(the text of a file, "") or ("", why there is none). whole: every row of an Excel file or a database, for searching; else their first rows."""
    if p is None:
        return "", "there is no such file"
    try:
        size = p.stat().st_size
        with open(p, "rb") as f:
            f.read(1)
    except OSError as exc:
        return "", f"it is there, but it can not be opened ({exc.strerror or type(exc).__name__})"
    kind = p.suffix.lower()
    if kind in (".xlsx", ".xlsm", ".db", ".sqlite", ".sqlite3"):
        got = tables.of_file(name, p)
        most = 10 ** 9 if whole else max(5, 200 // max(1, len(got)))
        return "\n".join(f"table {t.name.split('#')[-1]} ({len(t.rows)} rows{'' if len(t.rows) <= most else f'; only the first {most} are here, the app can count over all of them'}): {' | '.join(t.columns)}\n" + "\n".join(tables._row(r) for r in t.rows[:most]) for t in got), "" if got else "it holds no table that can be read"
    if size > BIG:
        return "", f"it is too big to be read ({size // 1_000_000} MB)"
    try:
        text = peek._word(p).split("\n", 1)[-1] if kind == ".docx" else peek.text(p)
    except Exception:
        text = ""
    text = re.sub(r"\A\[this file is written in [^\]\n]*\]\n", "", text)      # it moved every line number by one
    return text, "" if text.strip() else "it is empty" if not size else "it is there, but it is no text (a picture, a program) or empty"


def begins(p: Path, many: int) -> list[str]:
    """The first lines, without reading a file of 200 MB for it."""
    try:
        if p.suffix.lower() in peek.DATA:
            text = peek.text(p)
        else:
            with open(p, "rb") as f:
                raw = f.read(6000)
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                text = peek.decode(raw[:len(raw) // 2 * 2])[0]
            else:
                try:                                  # the last letter may be cut in two
                    text = "" if b"\0" in raw else codecs.getincrementaldecoder("utf-8-sig")().decode(raw)
                except UnicodeDecodeError:
                    text = peek.decode(raw)[0]
    except OSError:
        return ["(it can not be opened)"]
    return [x.strip()[:150] for x in text.splitlines() if x.strip()][:many]


def named(job, name: str, whole: bool = False) -> list[str]:
    """The files somebody means with this name: exactly it, a file of that name anywhere, all in a folder, a pattern, or the one that is nearly called that."""
    there, want = everything(job) if whole else files(job), re.sub(r"^\./", "", str(name).strip().strip("\"'").replace("\\", "/")).rstrip("/")
    try:
        want = Path(want).relative_to(Path(job.root).as_posix()).as_posix() if Path(want).is_absolute() else want
    except ValueError:
        pass
    low = want.lower()
    if want in there:
        return [want]
    if low in ("", ".", "*", WHOLE, "all", "all files"):
        return list(there)
    for found in ([n for n in there if n.lower() == low], [n for n in there if Path(n).name.lower() == low], [n for n in there if Path(n).stem.lower() == low], [n for n in there if n.lower().startswith(low + "/")],
                  [n for n in there if "*" in low and re.fullmatch(re.escape(low).replace(r"\*", ".*"), n.lower())], [n for n in there if re.search(r"\w{4,}", low) and low in n.lower()]):
        if found:
            return found
    near = [n for n in there if difflib.SequenceMatcher(None, Path(n).name.lower(), Path(low).name).ratio() >= .84]
    return near if len(near) == 1 else []


def norm_lines(text: str) -> str:
    return "\n".join(norm(x) for x in text.splitlines())


def _search(job, words, names=()):
    there = files(job)
    some = {n: there[n] for n in names if n in there} or there
    want = [norm(w) for w in words if len(str(w).strip()) > 1]
    if not want:
        raise ValueError("no word to search for")
    out, hits, where, shut = [], 0, [], []
    for n, p in sorted(some.items(), key=lambda x: (x[0].count("/"), x[0])):      # his own files before copies deep down
        text, why = text_of(p, n, True)
        lines = text.splitlines()
        shut += [f"{n} ({why})"] if why and "empty" not in why else []
        low = text.lower() if text.isascii() else norm_lines(text)
        found = [i for i, x in enumerate(low.splitlines()) if any(w in x for w in want)] if any(w in low for w in want) else []
        if any(w in norm(n) for w in want):
            where.append(n)
        if not found:
            continue
        hits += len(found)
        shown = sorted({j for i in found[:60] for j in range(max(0, i - 2), min(len(lines), i + 4))})
        out += [f"{n}:{i + 1}: {lines[i].rstrip()[:400]}" for i in shown] + ([f"{n}: and {len(found) - 60} more lines"] if len(found) > 60 else [])
    what = ", ".join(words) + (f" in {', '.join(names)}" if names else "")
    head = f"{hits} lines in {len({x.split(':')[0] for x in out})} of {len(some)} files hold {' or '.join(words)}" + (" (with the lines around them)" if hits else "") + (f"; in the name of a file: {', '.join(where[:20])}" if where else "")
    head += f"; careful, these could not be searched: {', '.join(shut[:10])}" + (f" and {len(shut) - 10} more" if len(shut) > 10 else "") if shut else ""
    keep(job, "search_in_files", what, "\n".join([head, *out]), of=names)
    return head


def _read(job, names):
    got, gone, there = [], [], everything(job)
    for n in names:
        text, why = text_of(there.get(n), n)
        if why:
            gone.append(f"{n}: {why}")
            continue
        keep(job, "read_files", n, text, at=n, title=f"{n}{peek.habits(n, text)}", of=[n])
        got.append(n)
    if not got:
        raise ValueError("; ".join(gone) or "no file was named")
    for g in gone:
        n = g.partition(": ")[0]
        keep(job, "read_files", n, g, at=n, of=[n])
    return "read: " + ", ".join(got) + (f"; not read: {'; '.join(gone)}" if gone else "")


def tables_of(job, names) -> list[tables.Table]:
    """The tables of these files; for the folder: its files as a table."""
    there, out = files(job), []
    for n in names:
        if n == WHOLE:
            out.append(tables.of_folder(Path(job.root), list(everything(job).values())))
        elif n in there:
            out += tables.of_file(n, there[n])
    return [*out, *tables.joined(out)]


def _count(job, names, over, what, column="", times="", where=None, group="", part="", most=10):
    some = [t for t in tables_of(job, names) if t.name in over]
    if not some:
        raise ValueError(f"there is no table {', '.join(over)}")
    said = tables.count(some, what, column or "", times or "", where or [], group or "", part or "", most or 10)
    keep(job, "count_in", f"{what} {column or 'rows'}{f' x {times}' if times else ''} of {', '.join(over)}" + "".join(f", {w['column']} {w['test']} {w['value']}" for w in where or [] if w.get("column")) + (f" by {group} {part}".rstrip() if group else ""), said, title="counted by the app in " + ", ".join(dict.fromkeys(re.sub(r"#.*| with its .*", "", x) for x in over)), of=[] if WHOLE in names else names)
    return said


def _compare(job, one, two, column_one="", column_two=""):
    there = files(job)
    for n in (one, two):
        if n not in there:
            raise ValueError(f"there is no file {n}")
    if column_one and column_two:
        ta, tb = (next((t for t in tables_of(job, [n]) if c.lower() in [x.lower() for x in t.columns]), None) for n, c in ((one, column_one), (two, column_two)))
        if not ta or not tb:
            raise ValueError("one of the columns is not there")
        said = tables.compare(ta, tb, column_one, column_two)
    else:
        (a, why_a), (b, why_b) = text_of(there[one], one, True), text_of(there[two], two, True)
        if why_a or why_b:                            # two files that can not be read are not "exactly the same"
            raise ValueError("; ".join(f"{n}: {w}" for n, w in ((one, why_a), (two, why_b)) if w))
        rows = [x for x in difflib.unified_diff(a.splitlines(), b.splitlines(), one, two, lineterm="", n=1)]
        said = "\n".join([f"{sum(x.startswith('-') and not x.startswith('---') for x in rows)} lines only in {one} (-), {sum(x.startswith('+') and not x.startswith('+++') for x in rows)} only in {two} (+)", *rows[:400]]) if rows else f"{one} and {two} hold exactly the same"
    keep(job, "compare_files", f"{one} and {two}" + (f" by {column_one}" if column_one else ""), said, of=[one, two])
    return said


def _calculate(job, steps):
    said = tables.reckon(steps)
    keep(job, "calculate", "; ".join(str(x.get("name") or "") for x in steps)[:120], said, title="reckoned by the app")
    return said


# ---------- this PC and the web ----------
def _pc(job, looks):
    src, said, bad = places.source(job, "pc"), [], []

    def look(name: str):
        try:
            return name, "\n".join(src.open(name, "")["parts"])[:14000], ""
        except Exception as exc:                      # one look less, nothing more
            return name, "", str(exc)[:100]
    job.say(f"Looking at this PC: {', '.join(looks)}")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for name, text, why in pool.map(look, looks):
            if text:
                text = re.sub(r"^\d+\| ", "", text, flags=re.M)
                keep(job, "look_at_pc", name, text + (MINE if re.search("llama-server", text, re.I) else ""), title=f"this PC: {pc.LOOKS[name][0] if name in pc.LOOKS else name}")
                said.append(name)
            else:
                bad.append(f"{name}: {why}")
    if not said:
        raise ValueError("; ".join(bad))
    return "looked at: " + ", ".join(said) + (f"; not: {'; '.join(bad)}" if bad else "")


def _web(job, searches):
    src, hits, down = places.source(job, "web"), job.d.setdefault("hits", []), ""
    read = {r["at"] for r in book(job)}
    new = 0
    for words in searches:                            # one after the other: the engines want it so
        if job.stopped():
            break
        job.say(f"Searching: {words}")
        rows = []
        for turn in range(2):
            try:
                rows = src.search(words)
                break
            except src.Rest:
                if turn or not src.wait(job.stopped):
                    down = src.why_down()
                    break
        fresh = [{**r, "for": words} for r in rows[:8] if r["at"] not in {h["at"] for h in hits} and r["at"] not in read]
        hits += fresh
        new += len(fresh)
        keep(job, "search_web", words, f"{len(rows)} pages found" + "".join(f"\n{r['title'][:140]} | {pages.host(r['at'])}: {' '.join(r['text'].split())[:300]}" for r in rows[:8]))
    if not new and down:
        raise ValueError(down)
    return f"{new} new pages found"


def _open(job, addresses, about=""):
    src, dead = places.source(job, "web"), []
    job.say(f"Reading {len(addresses)} pages")

    def one(at: str):
        try:
            return at, src.open(at, about, 3)
        except Exception as exc:
            return at, str(exc)[:120]
    t0, good = time.monotonic(), 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for at, page in pool.map(one, addresses):
            if isinstance(page, str):
                dead.append(f"{pages.host(at)}: {page}")
                continue
            text = "\n[...]\n".join(p[:3200] for p in page["parts"])
            if any(r["tool"] == "open_pages" and pages.bare(r["text"])[:1500] == pages.bare(text)[:1500] for r in book(job)):
                continue
            keep(job, "open_pages", pages.host(at), text, at=at, title=page["title"], date=page.get("date") or "")
            good += 1
    job.d["hits"] = [h for h in job.d.get("hits", []) if h["at"] not in addresses]
    if not good and not job.d["hits"]:
        raise ValueError("no page could be opened: " + "; ".join(dead[-6:]))
    return f"{good} pages in {time.monotonic() - t0:.0f} s" + (f"; not opened: {'; '.join(dead)}" if dead else "")


def cards(job) -> dict[str, dict]:
    """The cards of these tools, for this job."""
    text, many, yes = {"type": "string"}, {"type": "array", "need": True}, {"need": True}
    rows = {"search_in_files": (_search, {"words": many, "names": {"type": "array"}}), "read_files": (_read, {"names": many}),
            "count_in": (_count, {"names": many, "over": many, "what": {**text, **yes, "from": list(tables.WHAT)}, "column": text, "times": text, "where": {"type": "array"}, "group": text, "part": text, "most": {"type": "integer"}}),
            "compare_files": (_compare, {"one": {**text, **yes}, "two": {**text, **yes}, "column_one": text, "column_two": text}), "calculate": (_calculate, {"steps": many}),
            "look_at_pc": (_pc, {"looks": many}), "search_web": (_web, {"searches": many}), "open_pages": (_open, {"addresses": many, "about": text})}
    return {n: {"name": n, "kind": "app", "about": TELLS.get(n, "opens pages"), "blank": True, "finder": True, "inputs": inputs, "run": lambda run=run, **args: run(job, **args)} for n, (run, inputs) in rows.items()}


def ready(job) -> None:
    """The cards hold code, so they are put in anew whenever a job goes on."""
    if job.box is not None and "search_in_files" not in job.box.cards:
        job.box.cards.update(cards(job))
