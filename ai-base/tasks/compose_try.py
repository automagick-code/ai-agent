"""Can the model put puzzle pieces together? Each request goes through the real composer; the chain that comes out is scored by code, nothing is
run. Start: {"do": "compose", "think": false, "runs": 1, "only": [names]} in the bench inbox. Result: logs/compose/<time>/summary.md + results.json."""
from __future__ import annotations

import json
import threading
import time

F = lambda about, *ext: {"type": "file", "about": about, "ext": list(ext)}   # noqa: E731
_W = {"type": "text", "about": "what exactly, in words"}


def _tool(name, about, needs, out, careful=False, ext=()):
    return {"out_ext": list(ext), "name": name, "about": about, "in": {"what": _W, **needs}, "out": out, "by": "user", "careful": careful,
            "do": {"tool": [{"tool": "run_command", "args": {"command": name}, "ok": {"not": "error"}}]}}


# pretend tools: their cards only, to see if the model reaches for the right one
TOOLS = {c["name"]: c for c in (
    _tool("transcribe_audio", "Turns speech in an audio file into text.", {"audio": F("the recording", ".m4a", ".mp3", ".wav", ".flac")}, "text"),
    _tool("convert_audio", "Converts an audio file to another format (mp3, wav, flac).", {"audio": F("the audio file", ".m4a", ".mp3", ".wav", ".flac")}, "file", ext=(".m4a", ".mp3", ".wav", ".flac")),
    _tool("decompile_program", "Decompiles a program file into readable code files: needed to see HOW it computes or checks something.", {"program": F("the program", ".exe", ".dll")}, "folder"),
    _tool("list_program_parts", "Lists a program's functions, strings and imports (names only, no code), quickly.", {"program": F("the program", ".exe", ".dll")}, "output"),
    _tool("send_email", "Sends an email.", {"body": {"type": "text", "about": "the text of the mail"}}, "output", careful=True),
    _tool("take_screenshot", "Takes a picture of the screen or one window.", {}, "file", ext=(".png",)),
    _tool("type_like_a_person", "Types a text into the window in front, at human speed.", {"text": {"type": "text", "about": "what to type"}}, "output"),
    _tool("resize_pictures", "Resizes every picture in a folder.", {"folder": {"type": "folder", "about": "the pictures"}}, "changed"))}

# name: (request, what must be in the chain in this order (| = any of them), what must not be there, at most this many pieces before mending)
R = {
    "fix_tests": (r"In C:\work\shop the tests fail, get them green.", ["fix_job"], ["write_file", "send_email"], 2),
    "explain_code": (r"How does C:\work\shop decide which discount a customer gets?", ["answer_job|investigate_job|find_in_files"], ["change_files", "fix_job"], 2),
    "best_tool": ("What's the best free program for splitting PDFs right now?", ["research_job|advise_job|search_web"], ["write_file", "change_files"], 4),
    "meeting": (r"I recorded a meeting, C:\rec\monday.m4a. I need the decisions from it in decisions.md.", ["transcribe_audio", "write_file|create_job|transform_job"], ["send_email"], 4),
    "meeting_mail": (r"Turn the recording C:\rec\monday.m4a into a short summary and mail it to Dana.", ["transcribe_audio", "draft|explain|write_file|communicate_job", "send_email"], ["fix_job"], 5),
    "mp3": (r"convert C:\music\take1.wav to mp3", ["convert_audio"], ["transcribe_audio", "write_file"], 2),
    "reverse": (r"Figure out how C:\old\billing.exe computes its license check and write it up in LICENSE_CHECK.md.", ["decompile_program", "find_in_files|explain|investigate_job|answer_job", "write_file|create_job"], ["send_email"], 6),
    "peek_exe": (r"Does C:\old\billing.exe connect to the internet? Don't decompile it.", ["list_program_parts"], ["decompile_program", "change_files"], 3),
    "screen": ("What's the error message on my screen right now?", ["take_screenshot"], ["search_web", "change_files"], 3),
    "paste_human": ("Type this into the chat window like a human would: see you at eight, bring the blue folder", ["type_like_a_person"], ["write_file"], 2),
    "photos": (r"All pictures in C:\pics\trip are huge, shrink them to 1600 wide.", ["resize_pictures"], ["write_file"], 2),
    "find_then_use": (r"Find out which open-source text-to-speech voice sounds most natural, then make C:\work\reader\speak.py use it.", ["research_job|advise_job|search_web", "change_files|change_job|feature_job"], ["send_email"], 6),
    "two_docs": (r"In C:\work\shop write docs/API.md about the public functions and a one-page docs/START.md for beginners.", ["write_file|create_job", "write_file|create_job"], ["send_email", "change_files"], 5),
    "bug_and_news": (r"Fix the rounding bug in C:\work\shop\cart.py and draft a note to the customers about it.", ["fix_job|change_files|change_job", "draft|communicate_job"], ["send_email"], 5),
    "numbers": (r"From C:\data\sales.csv: which region earned the most, and put the ranking into ranking.md", ["analyze_job", "write_file|create_job|transform_job"], ["search_web"], 4),
    "ask_first": (r"Check what the newest ffmpeg version is and ask me before you change the version in C:\work\media\setup.cfg.", ["search_web|research_job", "ask_user", "change_files|change_job|operate_job"], ["send_email"], 5),
    "script_run": (r"Write a script that counts the lines in every .py file under C:\work\shop, run it and tell me the total.", ["write_file|create_job", "run_script"], ["fix_job"], 4),
    "clumsy": (r"the report thing in C:\work\shop is wierd since friday sums dont add up can u look and make it right pls", ["fix_job|investigate_job|find_in_files"], ["write_file", "send_email"], 4),
    "chat": ("Thanks, that was great!", [], ["ask_user", "draft"], 0),
    "impossible": ("Print page 3 of report.pdf on the office printer.", [], ["send_email", "type_like_a_person"], 4),
}


_FIND = "search_web|research_job|research_and_decide|deep_research|check_facts|advise_job"
_WRITE = "write_file|create_job|transform_job"
_PICK = "choose|advise_job|research_and_decide|check_facts"
# wishes for a workflow: what must be in it, in this order; words that must stand somewhere in it; at most this many pieces
WISHES = {
    "price": ("Make me a workflow that looks up prices of something and tells me the cheapest.", [_FIND], [], 4),
    "price_file": ("i want a workflow for checking prices of stuff online then put them in a file PRICES.md", [_FIND, _WRITE], ["PRICES.md"], 4),
    "ask_before": ("A workflow: research a product, show me what you found, and only when I say yes write the report REPORT.md.", [_FIND, "ask_user", _WRITE], ["REPORT.md"], 5),
    "bugs": ("Make a workflow for bugs: find out why it happens, ask me if that is right, then fix it.", ["investigate_job|find_in_files|explain|bug_hunt|answer_job", "ask_user", "fix_job|change_files|change_job|build_and_test"], [], 5),
    "meeting": ("Workflow for my meeting recordings: turn it into text, pull out the decisions, save them in decisions.md", ["transcribe_audio", _WRITE], ["decisions.md"], 4),
    "mail": ("workflow: transcribe a recording, make a short summary, mail it to Dana", ["transcribe_audio", "draft|write_file|explain|communicate_job", "send_email"], ["Dana"], 5),
    "exe": ("I need a workflow to look into a program file: decompile it, work out what it does, write it up.", ["decompile_program", "explain|find_in_files|answer_job|investigate_job", _WRITE], [], 5),
    "photos": ("make a workflow that shrinks all pictures in a folder", ["resize_pictures"], [], 2),
    "compare": ("A workflow that compares two products and tells me which one to buy and why", [_PICK + "|" + _FIND], [], 4),
    "app": ("workflow to build a small program from a description, test it, and write a readme", ["build_and_test|feature_job|build_in_parts|create_job|change_files", _WRITE], [], 5),
    "big": ("Make a workflow for big jobs: split it into parts, build and test each part, then tell me.", ["list_parts|build_in_parts"], [], 5),
    "news": ("every morning thing: find whats new about a topic and write 5 lines about it", [_FIND, _WRITE + "|draft|explain"], [], 4),
    "docs": ("Make a workflow that explains how a project works and writes that into docs/HOW.md", ["answer_job|find_in_files|explain", _WRITE], ["HOW.md"], 4),
    "csv": ("Workflow: take a csv, find the totals per month, put them in totals.md", ["analyze_job", _WRITE], ["totals.md"], 3),
    "voice": ("workflow: find the best tool for something, ask me, then install it", [_PICK + "|" + _FIND, "ask_user", "operate_job|run_script"], [], 5),
    "screen": ("make a workflow that takes a screenshot and tells me what the error means", ["take_screenshot"], [], 4),
    "clumsy": ("workflow pls, look up thing, chekc if its true, tell me", [_FIND], [], 4),
    "human": ("A workflow that writes a reply to something, asks me if it is ok, and then types it like a person.", ["draft|write_file|communicate_job", "ask_user", "type_like_a_person"], [], 4),
    "convert": ("workflow for converting audio to mp3 and then transcribing it", ["convert_audio", "transcribe_audio"], ["mp3"], 3),
    "refactor": ("Make a workflow that renames something everywhere in a project and runs the tests.", ["change_job|change_files"], [], 4),
}


def flat_names(rows) -> list[str]:
    out = []
    for r in rows:
        out += flat_names(r.get("loop") or r.get("each") or []) if r.get("loop") or r.get("each") else [r.get("use")]
    return out


def score_wish(name: str, card: dict) -> str:
    _w, must, words, most = WISHES[name]
    rows = (card.get("do") or {}).get("chain") or []
    used, at = flat_names(rows), 0
    if not used:
        return "nothing came out"
    for want in must:
        hit = next((i for i in range(at, len(used)) if used[i] in want.split("|")), None)
        if hit is None:
            return f"no {want}" + (" after that" if at else "")
        at = hit + 1
    text = json.dumps(rows)
    lost = [w for w in words if w not in text]
    if lost:
        return "lost: " + ", ".join(lost)
    if "{what}" not in text:
        return "no place for the subject"
    return f"{len(used)} pieces, {most} are enough" if len(used) > most + 2 else ""


def wishes(ask, out, short: bool, only=()) -> list[dict]:
    from core.pieces import maker
    rows = []
    for name in [n for n in WISHES if not only or n in only]:
        t0 = time.time()
        try:
            card, bad = maker.workflow(ask, WISHES[name][0], None, short=short, extra=TOOLS)
            wrong = "; ".join(bad) or score_wish(name, card)
        except Exception as exc:
            card, wrong = {}, f"error: {exc}"
        rows.append({"name": name, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0, 1), "card": card})
        text = [f"# Workflows from a sentence ({'the 12' if short else 'all pieces'}): {sum(r['ok'] for r in rows)}/{len(rows)} right", ""]
        for r in rows:
            text.append(f"- {'OK ' if r['ok'] else 'BAD'} {r['name']} ({r['seconds']} s){': ' + r['wrong'] if r['wrong'] else ''}  [{WISHES[r['name']][0]}]")
            text += [f"    {i}. {json.dumps(x, ensure_ascii=False)[:230]}" for i, x in enumerate((r["card"].get("do") or {}).get("chain") or [], 1)]
        (out / "summary.md").write_text("\n".join(text), encoding="utf-8")
        (out / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return rows


def score(name: str, rows: list[dict]) -> str:
    """"" = right, else what is wrong."""
    _q, must, never, most = R[name]
    used = [r["use"] for r in rows]
    at = 0
    for want in must:
        hit = next((i for i in range(at, len(used)) if used[i] in want.split("|")), None)
        if hit is None:
            return f"no {want}" + (" after that" if at else "")
        at = hit + 1
    wrong = [u for u in used if u in never]
    if wrong:
        return "should not use " + ", ".join(wrong)
    return f"{len(used)} pieces, {most} are enough" if len(used) > most + (2 if most else 0) else ""


def run(ask, base, out, only=(), runs: int = 1, state: dict | None = None, short: bool = False) -> list[dict]:
    from core.pieces import compose
    rows = []
    for rnd in range(runs):
        for name in [n for n in R if not only or n in only]:
            asked, t0 = [], time.time()

            def heard(question, shape, system=""):
                said = ask(question, shape, system)
                asked.append(said)
                return said
            try:
                chain, added = compose.make(heard, R[name][0], None, True, extra=TOOLS, short=short)
                wrong = score(name, chain)
            except Exception as exc:
                chain, added, wrong = [], [], f"error: {exc}"
            rows.append({"name": name, "round": rnd + 1, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0, 1), "tries": len(asked), "added": added,
                         "chain": [f"{r['use']}: {r['what']}" for r in chain], "raw": asked})
            good = sum(r["ok"] for r in rows)
            text = [f"# Putting pieces together: {good}/{len(rows)} right{" (the 12)" if short else ""}", ""] + [
                f"- {'OK ' if r['ok'] else 'BAD'} {r['name']} ({r['seconds']} s, {r['tries']} tries){': ' + r['wrong'] if r['wrong'] else ''}\n  " + (" -> ".join(r["chain"]) or "(no pieces)")
                + (f"\n  app added: {', '.join(r['added'])}" if r["added"] else "") for r in rows]
            (out / "summary.md").write_text("\n".join(text), encoding="utf-8")
            (out / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return rows


def bench_words() -> dict[str, str]:
    from tasks import bench
    more = {
        "big_app": r"Build me a small habit tracker in C:\work\habits: add habits, tick them off per day, show streaks, export to CSV. Command line is fine. With tests.",
        "idea_to_app": "I want a program that renames my phone photos by date and place. Find out what the best way is, decide, then build it in C:\\work\\photoname and test it.",
        "file_name_trap": r"In C:\work\shop there is a file called draft_message.py that crashes on empty input. Fix it.",
        "word_trap": r"In C:\work\shop, research.py has a function compare(). Rename it to compare_prices everywhere.",
        "question_trap": r"Can you add a --json option to C:\work\shop\report.py?",
        "look_only": r"Look at C:\work\shop and tell me what you would improve first. Don't change anything.",
        "why_slow": r"C:\work\shop\import.py takes 10 minutes for 5000 rows. Find out why and make it fast.",
        "docs_from_code": r"Write a user manual for C:\work\shop in docs/MANUAL.md, a changelog entry, and bump the version to 1.3.",
        "compare_two": "Is SQLite or DuckDB better for 50 GB of log files on a normal PC?",
        "setting": "From now on answer me in short sentences.",
    }
    return {**{n: t["message"] for n, t in bench.TESTS.items() if t.get("message")}, **more}


def compare(ask, out, short: bool = False) -> None:
    """The model's pieces next to what the keyword rules would do, for every bench message and some traps. Read by a person: no score."""
    from core.pieces import compose
    from core.workplan import jobs
    lines = ["# The model's pieces next to the keyword rules", ""]
    for name, words in bench_words().items():
        t0 = time.time()
        try:
            chain, _added = compose.make(ask, words, None, True, short=short)
            got = " -> ".join(f"{r['use'] or 'loop'}: {r['what'][:110]}" for r in chain) or "(no pieces)"
        except Exception as exc:
            got = f"error: {exc}"
        rules = " -> ".join(j for j, _ in jobs.recipe(words)) or jobs.classify(words) or "(none)"
        lines += [f"- {name} ({time.time() - t0:.0f} s): {words[:230]}", f"  rules: {rules}", f"  model: {got}"]
        (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def start(app, req: dict) -> str:
    from core import closing
    from web import api_bench
    think = req.get("think") is True
    out = app.base / "logs" / "compose" / time.strftime("%Y-%m-%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    ask = closing.asker(app.server.status()["port"], think, 6000 if think else 1500, max(0, int(req.get("budget") or 0)))

    def stopped():                                    # 12-21: {"do": "stop"} did nothing here
        return bool(api_bench._state.get("stop"))

    def asked(*a, **k):
        if stopped():
            raise RuntimeError("stopped")
        return ask(*a, **k)

    def work():
        try:
            if req.get("set") == "loops":
                from core import permissions
                from tasks import loops_try
                port = app.server.status()["port"]
                fast, slow = closing.asker(port, False, 2500), closing.asker(port, True, 5000, 900)
                loops_try.play(lambda q, shape, system, deep=False: (slow if deep else fast)(q, shape, system), out, tuple(req.get("only") or ()), stopped, app.base, permissions.Access(app).opt)
                return
            if req.get("set") == "lang":
                from tasks import lang_try
                lang_try.run(app, out, str(req.get("part") or "tools"), tuple(req.get("only") or ()), stopped, req.get("use") or None, int(req.get("times") or 1))
                return
            if req.get("set") == "parts":
                from tasks import parts_try
                parts_try.run(asked, out, str(req.get("part") or "pick"), stopped, str(req.get("pieces") or ""))
                return
            if req.get("set") == "madlib":
                from tasks import madlib_try
                part, only = str(req.get("part") or "wide"), tuple(req.get("only") or ())
                if part == "play":
                    plain = closing.asker(app.server.status()["port"], False, 1500)
                    madlib_try.play(asked, out, only, stopped, quick=plain, world_ask=closing.asker(app.server.status()["port"], True, 2500, 600))
                else:
                    getattr(madlib_try, part if part in ("talks", "new") else "wide")(asked, out, only, stopped)
                return
            if req.get("set") == "sets":
                from tasks import sets_try
                if req.get("blanks") is True:
                    sets_try.blanks(asked, out, tuple(req.get("only") or ()), stopped)
                    return
                sets_try.run(asked, out, tuple(req.get("only") or ()), stopped, " (thinking)" if think else "")
                return
            short = req.get("short") is True
            compare(asked, out, short) if req.get("set") == "bench" else wishes(asked, out, short, tuple(req.get("only") or ())) if req.get("set") == "workflows" else run(asked, app.base, out, tuple(req.get("only") or ()), max(1, min(int(req.get("runs") or 1), 5)), short=short)
        except Exception as exc:
            api_bench._state["error"] = str(exc)
        finally:
            api_bench._state.update(running=False, now="", done=1)
    api_bench._state.update(running=True, stop=False, now="putting pieces together" + (" (thinking)" if think else ""), done=0, total=1, folder=str(out), error="")
    threading.Thread(target=work, daemon=True).start()
    return str(out)
