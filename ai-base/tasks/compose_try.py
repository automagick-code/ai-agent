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


def run(ask, base, out, only=(), runs: int = 1, state: dict | None = None) -> list[dict]:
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
                chain, added = compose.make(heard, R[name][0], None, True, extra=TOOLS)
                wrong = score(name, chain)
            except Exception as exc:
                chain, added, wrong = [], [], f"error: {exc}"
            rows.append({"name": name, "round": rnd + 1, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0, 1), "tries": len(asked), "added": added,
                         "chain": [f"{r['use']}: {r['what']}" for r in chain], "raw": asked})
            good = sum(r["ok"] for r in rows)
            text = [f"# Putting pieces together: {good}/{len(rows)} right", ""] + [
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


def compare(ask, out) -> None:
    """The model's pieces next to what the keyword rules would do, for every bench message and some traps. Read by a person: no score."""
    from core.pieces import compose
    from core.workplan import jobs
    lines = ["# The model's pieces next to the keyword rules", ""]
    for name, words in bench_words().items():
        t0 = time.time()
        try:
            chain, _added = compose.make(ask, words, None, True)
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
    ask = closing.asker(app.server.status()["port"], think, 6000 if think else 1500)

    def work():
        try:
            compare(ask, out) if req.get("set") == "bench" else run(ask, app.base, out, tuple(req.get("only") or ()), max(1, min(int(req.get("runs") or 1), 5)))
        except Exception as exc:
            api_bench._state["error"] = str(exc)
        finally:
            api_bench._state.update(running=False, now="", done=1)
    api_bench._state.update(running=True, stop=False, now="putting pieces together" + (" (thinking)" if think else ""), done=0, total=1, folder=str(out), error="")
    threading.Thread(target=work, daemon=True).start()
    return str(out)
