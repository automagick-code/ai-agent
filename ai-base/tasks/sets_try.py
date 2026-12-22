"""Does the model pick the right step sets at every message of a long talk (user 12-21 23:32)? Loose, short, changing messages, as people write them.
Nothing is run: what was "done" between two messages is written here, so each message is judged by itself and one mistake does not spoil the next.
Inbox: {"do": "compose", "set": "sets", "think": true}. Result: logs/compose/<time>/summary.md.

A turn = (message, what is right, what then gets done, what is then still planned). Right: letters of the sets in order, as a pattern
(F find_out, P plan, G get_ready, M make, R run, K keep_watch); "answer" = only an answer, no work now; "a|b" = both are fine."""
from __future__ import annotations

import json
import re
import time

from core.pieces import sets

LETTER = {"find_out": "F", "plan": "P", "get_ready": "G", "make": "M", "run": "R", "keep_watch": "K"}
NAME = {v: k for k, v in LETTER.items()}

TALKS = {
    "decompile": [
        (r"i want to decompile an old program, its in C:\Games\Starfall, the company is gone", r"F.*R.*",
         [("F", "Starfall is a C++ game from 2004. main.exe is not packed. The data sits in .pak files. Nobody published its source. Needed: Ghidra (decompiler, free, recommended over IDA Free: no size limit, runs without a window) and PakTool (opens the .pak files).")],
         [("G", "install Ghidra and PakTool"), ("R", "unpack the .pak files"), ("R", "run Ghidra on main.exe"), ("F", "read what Ghidra gave out")]),
        ("ok yeah get those", r"G.*R.*", [("G", "Ghidra 11 and PakTool are installed and start.")], [("R", "unpack the .pak files"), ("R", "run Ghidra on main.exe"), ("F", "read what Ghidra gave out")]),
        ("wait whats ghidra gonna do to it, is that safe", "answer", [], None),
        ("k go on", r"R.*", [("R", "PakTool unpacked 340 files into C:\\Games\\Starfall\\unpacked.")], [("R", "run Ghidra on main.exe"), ("F", "read what Ghidra gave out")]),
        ("now the main exe", r"R.*", [("R", "Ghidra wrote 2,100 functions as C into C:\\work\\starfall\\main.c.")], [("F", "read what Ghidra gave out")]),
        ("so how does it save the games", r"F.*", [("F", "Function 0x4412A0 writes saves: 64 bytes head with a checksum, then the player's data. Files are save0.dat to save9.dat.")], []),
        ("cool can you make me something so i can edit those", r"[FP]?M.*", [("M", "savedit.py opens a save, shows gold and level, writes them back. 9 tests pass.")], []),
        ("it says bad checksum when i load the edited one", r"F?M.*", [("M", "The checksum also covers the head. Repaired, the game loads the edited save.")], []),
        ("nice. how much of the game do we have now", "answer|F", [], None)],
    "price": [
        ("how much is a 12tb drive rn", r"F", [("F", "Cheapest today: IronWolf 12 TB 214 dollars (Newegg), Exos X14 12 TB 199 dollars (Amazon), WD Red Plus 229 dollars.")], []),
        ("hm too much. can you keep an eye on it and tell me if one drops under 150", r"[FMR]*K", [("M", "check_price.py reads the three shop pages."), ("K", "It checks every day at 9:00 and tells the user below 150 dollars.")], []),
        ("only ironwolf or exos tho", r"M?R?K|M", [("K", "It checks only IronWolf and Exos now.")], []),
        ("does it work if my pc is off", "answer", [], None),
        ("make it twice a day then", r"M?K|M", [("K", "It checks at 9:00 and 21:00.")], [])],
    "agent_app": [
        ("i want to make a agent program like claude but it runs on my phone", r"[FP].*M.*", [("F", "Three ways: 1. a web page served by the PC (easiest). 2. an Android app that talks to the PC (recommended: works in the background). 3. everything on the phone (weak models only).")], []),
        ("the second one. what would that take", r"F?P.*", [("P", "9 steps: 1 project skeleton, 2 connection to the PC, 3 chat screen, 4 login, 5 history, 6 notifications, 7 voice, 8 settings, 9 build and install the APK. Needs Android Studio.")],
         [("G", "install Android Studio"), ("M", "build each step of the plan")]),
        ("looks good but skip the login stuff", r"P?G?M+.*", [("P", "8 steps, no login.")], [("G", "install Android Studio"), ("M", "build each of the 8 steps")]),
        ("start", r"G?M+.*", [("G", "Android Studio is installed and builds an empty app."), ("M", "Steps 1 to 3 are built, tests pass: skeleton, connection, chat screen.")], [("M", "build steps 4 to 8")]),
        ("it crashes when i open it", r"F?M.*", [("M", "The crash was a missing internet permission. Repaired, it opens.")], [("M", "build steps 4 to 8")]),
        ("how far are we", "answer", [], None),
        ("keep going til its done", r"M+R?", [("M", "Steps 4 to 8 are built, tests pass, the APK is C:\\work\\phone\\app.apk.")], []),
        ("put it on my phone", r"G?R", [("R", "The app is installed on the phone over USB.")], [])],
    "slow_pc": [
        ("my pc is slow lately", r"F.*", [("F", "The disk C: is 96% full. 14 programs start with Windows. No sign of a virus.")], []),
        ("whats taking all the space", r"F", [("F", "C:\\Windows\\Temp 41 GB, Downloads 88 GB, old Windows version 22 GB.")], []),
        ("get rid of the temp stuff but ask me first", r"R", [("R", "Deleted 41 GB of temporary files after the user's yes.")], []),
        ("can it do that by itself every week", r"[MR]*K", [("K", "It clears the temporary files every Sunday.")], []),
        ("ok thx", "answer", [], None)],
    "memos": [
        (r"i have like 500 voice memos in D:\memos i want the text of all of them", r"F?G?R.*", [("G", "whisper.cpp is installed."), ("R", "500 recordings are now text files next to them.")], []),
        ("the names suck, name them by what theyre about", r"F?[RM]", [("R", "All 500 are renamed, like 2025-03-02 dentist appointment.txt.")], []),
        ("which ones talk about the house", r"F", [("F", "31 memos talk about the house, 12 of them about the kitchen.")], []),
        ("write up what we decided on the kitchen", r"F?M", [("M", "kitchen.md: white cabinets, oak top, budget 9,000, start in June.")], []),
        ("shorter, and add whats still open", r"F?M", [("M", "kitchen.md is half as long and ends with 4 open points.")], []),
        ("do all that whenever i add new ones", r"M?R?K", [("K", "New files in D:\\memos are turned into text, renamed and added to kitchen.md.")], [])],
    "pictures": [
        ("whats the best thing to make ai pictures with on my card, its a 3060", r"F", [("F", "Recommended: ComfyUI (fast, low memory use, much support). Also looked at: Forge (easier, fewer models), Fooocus (no longer updated).")], []),
        ("why not fooocus", "answer|F", [], None),
        ("fine do comfyui", r"G.*", [("G", "ComfyUI is installed in C:\\ComfyUI and starts.")], []),
        ("make a picture of a fox in the snow", r"R", [("R", "fox_01.png is made, 1024 x 1024.")], []),
        ("can you do like 20 of those with different animals", r"R", [("R", "20 pictures are in C:\\ComfyUI\\output.")], []),
        ("make me a thing where i just type an animal and it does that", r"[FP]?M", [("M", "animal.py asks for an animal and makes the picture.")], [])],
    "landlord": [
        ("write my landlord the heating is still broken, 3 weeks now", r"F?M", [("M", "letter.md: a firm letter that asks for the repair within 7 days.")], []),
        ("less angry", r"M", [("M", "letter.md is friendlier now.")], []),
        ("is he even allowed to just not fix it", r"F", [("F", "Heating is part of a livable home in nearly every state. After written notice the tenant may often hold back rent or repair and subtract the cost; the rules differ by state.")], []),
        ("put that in", r"M", [("M", "letter.md names the duty to repair.")], [])],
}


def judge(right: str, answer: dict) -> str:
    """'' or what is wrong."""
    row = "".join(LETTER.get(r.get("set"), "?") for r in answer.get("sets") or [])
    talk, pattern = "answer" in right, right.replace("answer|", "").replace("answer", "")
    if answer.get("now") == "answer":
        return "" if talk else "only an answer, but work was asked for"
    if pattern and re.fullmatch(pattern, row):
        return ""
    return f"{row or 'nothing'} instead of {right}"


def run(ask, out, only=(), stop=lambda: False, title: str = "") -> list[dict]:
    rows = []
    for name, turns in TALKS.items():
        if only and name not in only:
            continue
        done, left, talk = [], [], []
        for n, (message, right, then, plan) in enumerate(turns, 1):
            if stop():
                return rows
            t0 = time.time()
            try:
                got = ask(sets.question(message, done, left, talk[-6:]), sets.SHAPE, sets.SYSTEM) or {}
                wrong = judge(right, got)
            except Exception as exc:
                got, wrong = {}, f"error: {exc}"
            rows.append({"talk": name, "n": n, "message": message, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0, 1), "got": got})
            talk.append(message)
            done += [(NAME[a], b) for a, b in then]
            left = left if plan is None else [(NAME[a], b) for a, b in plan]
            write(rows, out, title)
    return rows


def write(rows: list[dict], out, title: str = "") -> None:
    text, last = [f"# Step sets in a talk{title}: {sum(r['ok'] for r in rows)}/{len(rows)} messages right"], ""
    for r in rows:
        if r["talk"] != last:
            last = r["talk"]
            text += ["", f"## {last}"]
        text.append(f"- {'OK ' if r['ok'] else 'BAD'} \"{r['message']}\" ({r['seconds']} s){': ' + r['wrong'] if r['wrong'] else ''}")
        text.append(f"    {r['got'].get('now', '-')}: " + (" -> ".join(f"{s.get('set')}{' [ask]' if s.get('ask') else ''}{' [each ' + str(s['each']) + ']' if s.get('each') else ''}: {s.get('what')}"
                                                                    for s in r["got"].get("sets") or []) or "(no sets)"))
    (out / "summary.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    (out / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
