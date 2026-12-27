"""THE JOBS, one function each: the tool of the model (tool.py) and the page Videos (web/api_video.py) start the same ones. Each gives back a function for jobs.start()."""
from __future__ import annotations

from pathlib import Path

from core import trash

from . import copies, edits, ffmpeg, looks, overview, render, resolve, shelf, sorting


def find_copies(base, folders: list, out: Path, videos: bool = False, alike: bool = False):
    def work(job):
        found = copies.find(base, folders, videos, job.stopped, job.tell)
        if alike:
            found["alike"] = looks.find(base, folders, job.stopped, job.tell)
        table, data = copies.report(found, out)
        job.files += [str(table), str(data)]
        return f"{copies.text(found)}\nThe whole list: {table} (for Excel) and {data}."
    return work


def look(base, paths: list, every: int, voice_model: str, again: bool = False):
    def work(job):
        if len(paths) == 1 and Path(paths[0]).is_file():
            return overview.text(overview.one(base, paths[0], job, None, voice_model, again, every=every))
        return overview.folder(base, paths, job, every=every, voice_model=voice_model)
    return work


def drafts(base, paths: list, out: Path, name: str = "", each: bool = False, quiet: bool = False):
    """First edit lists out of the topics; quiet: without the silences."""
    def work(job):
        rows = []
        for path in paths:
            id_, f = looks.measured(base, path, job.stopped)
            topics = (shelf.video(base, id_).get("about") or {}).get("topics") or []
            if not topics and not quiet:
                raise ValueError(f"No topics are known of {Path(path).name}. First: op overview with its path. Or write the edit list yourself with write_file.")
            for t in topics or [{"at": 0.0, "to": f["length"], "title": Path(path).stem}]:
                row = {"source": str(path), "from": t["at"], "to": t["to"], "title": t["title"]}
                if quiet and f["sound"]:
                    job.tell(f"Listening for silences: {t['title']}")
                    row["parts"] = edits.silences(base, path, t["at"], t["to"], job.stopped) or [(t["at"], t["to"])]
                rows.append(row)
        made = [(edits.write(d, out), d) for d in edits.draft(name or Path(paths[0]).stem, rows, each)]
        job.files += [str(p) for p, _d in made]
        saved = sum(r["to"] - r["from"] - sum(b - a for a, b in r["parts"]) for r in rows if r.get("parts"))
        return "\n".join(f"{p} ({len(d['pieces'])} pieces, {ffmpeg.clock(sum(x['to'] - x['from'] for x in d['pieces']))})" for p, d in made[:40]) + (f"\n{ffmpeg.clock(saved)} of silence left out." if quiet else "") \
            + "\nThese are edit lists, nothing is cut yet. Change them with edit_file (from, to, title, transition cut/crossfade/fade, size, subtitles none/file/inside/burn), then op render, or op resolve for DaVinci Resolve."
    return work


def clip(base, path: Path, out: Path):
    return lambda job: render.render(base, edits.read(path), out, job)["said"]


def cut(base, path: Path, start: float, end: float, out: Path, fast: bool, title: str):
    return lambda job: render.cut(base, path, start, end, out, job, fast, title)["said"]


def to_resolve(base, path: Path, out: Path):
    return lambda job: resolve.hand_over(base, edits.read(path), out, job)


def sort(base, folder: Path, to: Path, wish: str, out: Path):
    def work(job):
        plan = sorting.propose(base, folder, to, wish, job)
        if not plan["rows"]:
            return "Everything lies where it belongs already. Nothing to move."
        file = sorting.write(plan, out, f"{folder.name or 'videos'} sorted")
        job.files += [str(file), str(file.with_suffix(".csv"))]
        return f"A proposal, nothing is moved yet:\n{sorting.text(plan)}\nThe table: {file}. Show it to the user. Changes: edit_file. When they agree: op move with this path."
    return work


def move(base, rows: list, changes, writable):
    return lambda job: sorting.move(base, rows, changes, job, writable)


def to_trash(base, report: Path, wanted: list, writable, put=trash.put):
    """His click on the page: extra copies into the app's trash. Before each one it is looked at once more that the original is there and that both are what they were."""
    def work(job):
        found = copies.load(report)
        done, size, bad, left = 0, 0, [], set(wanted)
        def same(path: str, group: dict) -> bool:
            return Path(path).is_file() and Path(path).stat().st_size == group["size"] and copies.current(base, path, job.stopped) == group["full"]
        for g in found["groups"]:
            for path in [c for c in g["copies"] if c in left]:
                job.look()
                job.tell(f"To the trash: {done + 1} of {len(wanted)}", done / max(1, len(wanted)))
                try:
                    if g["linked"]:
                        raise ValueError("it is only a second name of the same file")
                    if not same(g["keep"], g) or not same(path, g):
                        raise ValueError(f"it or the original ({g['keep']}) has changed or is gone. Look for copies again")
                    put(base, writable(path))
                    done, size = done + 1, size + g["size"]
                except (OSError, ValueError) as exc:
                    if isinstance(exc, ffmpeg.Stopped):
                        raise
                    bad.append(f"{path}: {exc}")
        return f"{done} copies are in the trash now, {copies.gb(size)}. They can be put back: Permissions, Undo and trash." + (f" Left alone ({len(bad)}): " + "; ".join(bad[:5]) if bad else "")
    return work


