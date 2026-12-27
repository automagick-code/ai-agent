"""THE TOOL "video" as the model sees it: one tool, short ops, every answer says what comes next. Only in the prompt while the switch video.on is on."""
from __future__ import annotations

from pathlib import Path

from core import hands, policy, undo

from . import about, edits, ffmpeg, jobs, looks, shelf, sorting, words, work

SPEC = {"type": "function", "function": {"name": "video", "description": "The user's videos: find copies, see what they are about, sort them, cut clips. The originals are never changed. op: status (what is ready, what runs), "
        "copies (path: folders, several with ; between: identical files and folders of ANY kind; videos true: only videos; alike true: also videos that look the same, a guess), "
        "overview (path: a video or a folder: length, what is said, pictures, summary, topics; a long one takes a while; away true: only while nobody is at the PC, when the user wants that), find (text: words; what is known of all videos looked at), text (path, from, to: what is said, with times), "
        "draft (path: makes edit lists out of the topics; each true: one clip per topic; quiet true: leaves silences out), render (path of an edit list: makes the clip), resolve (path of an edit list: files for DaVinci Resolve), "
        "cut (path, from, to, title: one piece; fast true: no new encoding, not exact), sort (path: folder, to: where to, text: what the user wants: only a table of what goes where), move (path of that table, after the user's yes), wait (seconds), stop. "
        "Order for clips: overview, draft, change the list with edit_file, render. Times like 1:02:03.5. Copies are deleted with the tool delete, only after the user has seen the list.",
        "parameters": {"type": "object", "required": ["op"], "properties": {"op": {"type": "string"}, "path": {"type": "string"}, "text": {"type": "string"}, "from": {"type": "string"}, "to": {"type": "string"}, "title": {"type": "string"},
                                                                            "videos": {"type": "boolean"}, "alike": {"type": "boolean"}, "each": {"type": "boolean"}, "quiet": {"type": "boolean"}, "fast": {"type": "boolean"}, "again": {"type": "boolean"}, "away": {"type": "boolean"}, "seconds": {"type": "integer"}}}}}
OPS = ("status", "copies", "overview", "find", "text", "draft", "render", "resolve", "cut", "sort", "move", "wait", "stop")
WRITES = ("draft", "render", "resolve", "cut", "sort", "move")
NEEDS = {"copies": "the folder to look through", "overview": "a video or a folder", "text": "a video", "draft": "a video that op overview has looked at", "render": "an edit list (NAME.edit.json)", "resolve": "an edit list (NAME.edit.json)",
         "cut": "a video", "sort": "the folder with the videos", "move": "the table that op sort made (NAME.sort.json)"}
WAIT, MOST = 240, 1500                                # seconds


def _op(args: dict) -> str:
    op = str(args.get("op") or "").strip().lower()
    if op not in OPS:
        raise ValueError(f"There is no op \"{op}\". op is one of: {', '.join(OPS)}.")
    if op in NEEDS and not str(args.get("path") or "").strip():
        raise ValueError(f"path is missing: {NEEDS[op]}.")
    return op


def _paths(access, text: str, full) -> list[Path]:
    """One path, or several with ; or line ends between."""
    whole = full(text.strip().strip('"'))
    parts = [whole] if whole.exists() else [full(p.strip().strip('"')) for p in text.replace("\n", ";").split(";") if p.strip().strip('"')]
    if gone := next((p for p in parts if not p.exists()), None):
        raise ValueError(f"There is nothing at {gone}. find_files finds a file or folder by its name" + ("; op find knows the videos that were looked at." if gone.suffix.lower() else "."))
    return parts


def gate(access, args: dict) -> dict | None:
    """Reading follows the rows for reading, making files the rows for changing, and moving always asks."""
    if access.opt("video.on") is not True:
        raise policy.NotRun("Working with videos is switched off (page Tools, video).")
    op, verdict, state = _op(args), policy.Verdict(), access.opt("tool.video")
    mode = access.modes["change" if op in WRITES else "read"]
    if state == "off" or mode == "off":
        raise policy.NotRun("The user has switched this off on the Tools page. Say what you left out.")
    shown = str(args.get("path") or args.get("text") or op)[:800]
    if op in NEEDS:
        for path in _paths(access, str(args["path"]), access._full):
            policy.place(access, verdict, path, "read", str(path))
    if op == "sort" and args.get("to"):
        policy.place(access, verdict, access._full(args["to"]), "read")
    if op == "move":
        rows = sorting.read(access._full(args["path"]))
        for r in rows:
            for p in (r["from"], r["to"]):
                if access.own(p):
                    raise policy.NotRun(f"{p} belongs to the app itself.")
                policy.place(access, verdict, p, "change", str(p))
        shown = f"{len(rows)} files. Undo puts them back.\n" + "\n".join(f"{r['from']}  ->  {r['to']}" for r in rows)
        if verdict.answer in ("yes", "think"):
            verdict = policy.Verdict()
        verdict.add("ask", f"move {len(rows)} videos to other folders", shown[:4000])
    elif "ask" in (mode, state):
        verdict.add("ask", f"work with videos ({op})", shown)
    return policy.settle(access, "video", args, verdict)


def out_folder(access) -> Path:
    return access.writable(str(Path(access.roots[0]) / "videos"))


def status(base, opt, port: int) -> str:
    ff, heard, n = ffmpeg.status(base), words.ready(base, str(opt("voice.model"))), len(shelf.listing(base))
    return "\n".join(["ffmpeg is here." if ff["ready"] else ffmpeg.MISSING, f"Listening: {heard[1].name}." if heard else words.MISSING, "The loaded model can see pictures." if about.can_see(port) else "The loaded model can not see pictures: overviews go by what is said.",
                      f"{n} videos were looked at so far (op find).", *([f"{'Running' if jobs.now.running else 'Last'}: {jobs.now.name}. {jobs.now.text if jobs.now.running else jobs.now.error or jobs.now.said}"[:1500]] if jobs.now else [])])


def listed(rows: list, most: int = 25) -> str:
    if not rows:
        return "No video that was looked at has these words. Without text: all of them. New ones: op overview with their folder."
    line = lambda r: f"- {r['title'] or r['name']} ({ffmpeg.clock(r['length'])}{', ' + r['kind'] if r['kind'] else ', not summed up yet'}) {r['path'] or 'NOT FOUND any more: ' + r['name']}" + (f"\n  {r['summary'][:220]}" if r["summary"] and len(rows) <= 40 else "")      # noqa: E731
    return f"{len(rows)} videos:\n" + "\n".join(map(line, rows[:most])) + (f"\n... and {len(rows) - most} more. Use text to look for some of them." if len(rows) > most else "")


def run(access, args: dict) -> str:
    op, base, opt = _op(args), access.base, access.opt
    flag = lambda k: args.get(k) is True              # noqa: E731
    seconds = min(MOST, max(1, float(args.get("seconds") or WAIT)))
    if op == "status":
        return status(base, opt, hands.port_of[0])
    if op == "stop":
        return jobs.stop()
    if op == "wait":
        return jobs.wait(jobs.now, seconds) if jobs.now else "Nothing is running."
    if op == "find":
        return listed(shelf.listing(base, str(args.get("text") or "")))
    paths = _paths(access, str(args["path"]), access.resolve)
    path, wish = paths[0], str(args.get("text") or args.get("title") or "")
    if op == "text":
        id_, _f = looks.measured(base, path)
        said = shelf.video(base, id_).get("words")
        if not said:
            raise ValueError(f"What is said in {path.name} is not written down yet. First: op overview with this path.")
        start, end = ffmpeg.seconds_of(args.get("from") or 0, "from"), ffmpeg.seconds_of(args["to"], "to") if args.get("to") else 1e9
        text = words.text(said["rows"], start, end, 15)
        if len(text) > 11_000:
            text = text[:text.rfind("\n", 0, 11_000)]
            text += f"\n(There is more: call it again with from {text[text.rfind('[') + 1:text.rfind(']')]})"
        return text or "Nothing is said there."
    if op not in ("copies", "sort", "move"):
        ffmpeg.need(base)
    out = out_folder(access)
    if op in ("copies", "sort") and (one := next((p for p in paths if not p.is_dir()), None)):
        raise ValueError(f"{one} is a file. op {op} needs a folder.")
    if op in ("draft", "cut", "render", "resolve", "move") and (one := next((p for p in paths if p.is_dir()), None)):
        raise ValueError(f"{one} is a folder. op {op} needs {NEEDS[op]}.")
    if op in ("render", "resolve"):
        edits.read(path)                              # faults are said at once
    if op == "copies":
        name, do = f"Looking for copies in {', '.join(str(p) for p in paths)}", work.find_copies(base, paths, out, flag("videos"), flag("alike") and bool(ffmpeg.need(base)))
    elif op == "overview":
        name, do = f"Looking at {', '.join(p.name for p in paths)}", work.look(base, paths, int(opt("video.every")), str(opt("voice.model")), flag("again"))
    elif op == "draft":
        name, do = f"Edit lists for {path.name}", work.drafts(base, paths, out, wish, flag("each"), flag("quiet"))
    elif op == "render":
        name, do = f"Making the clip of {path.name}", work.clip(base, path, out)
    elif op == "resolve":
        name, do = f"Files for DaVinci Resolve from {path.name}", work.to_resolve(base, path, out)
    elif op == "cut":
        if not args.get("to"):
            raise ValueError("to is missing: the time at which the piece ends, like 2:10.")
        name, do = f"Cutting {path.name}", work.cut(base, path, ffmpeg.seconds_of(args.get("from") or 0, "from"), ffmpeg.seconds_of(args["to"], "to"), out, flag("fast"), str(args.get("title") or ""))
    elif op == "sort":
        name, do = f"Sorting {path}", work.sort(base, path, access._full(args["to"]) if args.get("to") else path, wish, out)
    else:
        rows, changes = sorting.read(path), undo.Changes(base, access.chat_id)
        changes.step(f"video move {len(rows)} files")
        name, do = f"Moving {len(rows)} files", work.move(base, rows, changes, lambda p: access.writable(str(p)))

    def whole(job):
        said = do(job)
        access.made([Path(f) for f in job.files])
        return said
    job = jobs.start(name, whole, access.chat_id, away=op == "overview" and flag("away"))
    said = jobs.wait(job, seconds)
    return said + ("\nBefore anything is deleted, show the user the list. Then: tool delete, one file or one whole folder at a time." if op == "copies" and not job.running and ": " in said else "")
