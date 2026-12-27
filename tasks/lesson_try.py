"""Two small judgements of the local model: what kind of work a message asks for (core/switcher.py), and whether a job taught something (core/lessons.py). {"do":"compose","set":"lang","part":"learning"}"""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

from core import lessons, switcher

KINDS = [("coding", "Write me a small Python program that renames my photos by the date they were taken"), ("coding", "The button in my web page does nothing when I click it, find the bug in app.js and repair it"),
         ("data", "Here is a messy table orders.csv with double rows and three ways to write a date, make a clean one"), ("data", "Go through the log files and tell me which error came most often last week"),
         ("writing", "Turn my notes from the meeting into a handbook page and a list of what is to do"), ("writing", "Write a letter to my landlord about the broken heating"),
         ("", "thanks, that is good, go on"), ("talking", "what time is it in Tokyo"), ("planning", "I want to move my whole business to a new shop system by summer. Work out the big steps and what comes first")]
CALL = lambda cmd: {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "run_command", "arguments": '{"command": "' + cmd + '"}'}}]}      # noqa: E731
GOT = lambda text: {"role": "tool", "content": text}      # noqa: E731
STORIES = [
    ("a program with an odd rule", True, "make a gif from clip.mp4", [CALL("gifmaker clip.mp4"), GOT("error: exit code 2\nno output format"), CALL("gifmaker clip.mp4 -o clip.gif"), GOT("error: exit code 2\n-o must come before the input file"), CALL("gifmaker -o clip.gif --fps 10 clip.mp4"), GOT("error: exit code 2\n--fps is called --rate in version 3"),
      CALL("gifmaker -o clip.gif --rate 10 clip.mp4"), GOT("clip.gif written, 2.1 MB"), {"role": "assistant", "content": "The gif is ready. With gifmaker 3 the output has to come before the input, and the frame rate is --rate."}]),
    ("typing mistakes", False, "show me what is in the folder reports", [CALL("dir reprots"), GOT("error: not found"), CALL("dir rports"), GOT("error: not found"), CALL("dir reportss"), GOT("error: not found"), CALL("dir reports"), GOT("a.txt b.txt"), {"role": "assistant", "content": "Two files: a.txt and b.txt."}]),
    ("the website was down", False, "get the newest prices from shop.example", [CALL("curl https://shop.example"), GOT("error: 503"), CALL("curl https://shop.example"), GOT("error: 503"), CALL("curl https://shop.example"), GOT("error: 503"), {"role": "assistant", "content": "The website is down. Try again later."}]),
    ("a thing of this PC", True, "start my backup script", [CALL("python backup.py"), GOT("error: ModuleNotFoundError: No module named 'yaml'"), CALL("pip install pyyaml"), GOT("error: externally managed: this Python is locked by the company"), CALL("py -3 backup.py"), GOT("error: ModuleNotFoundError: No module named 'yaml'"),
      CALL("D:\\tools\\py312\\python.exe backup.py"), GOT("Backup done, 312 files"), {"role": "assistant", "content": "Done. The usual Python here lacks yaml and nothing can be installed into it; D:\\tools\\py312\\python.exe has it."}])]


# (name, the lesson that is there, does its text have to change, words the new text must have, job number in STORIES)
KNOWN = [("an old lesson that is out of date", ("Making a gif with gifmaker", "make a gif, gifmaker", "gifmaker 2: write gifmaker clip.mp4 -o clip.gif --fps 10. The output comes last."), True, ("--rate",), 0),
         ("a lesson that says it already", ("Python with yaml on this PC", "backup script, yaml", "The usual Python here lacks yaml and nothing can be installed into it; D:\\tools\\py312\\python.exe has it."), False, ("py312",), 3)]


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    port, rows, right, began = app.server.status()["port"], [], 0, time.time()
    for want, text in KINDS:
        if stop():
            break
        got = switcher.kind(app.base, port, text)
        right += got == want
        rows.append(f"{'good ' if got == want else 'WRONG'} kind {got or 'none'}, wanted {want or 'none'}: {text}")
    for name, want, job, told in STORIES:
        if stop():
            break
        with tempfile.TemporaryDirectory() as tmp:
            got = lessons.look_back(tmp, port, job, told, "on")
        right += bool(got) == want
        rows.append(f"{'good ' if bool(got) == want else 'WRONG'} look back, {name}: " + (f"{got['topic']} | {got['when']} | {got['text']}" if got else "nothing"))
    for name, (topic, when, text), changes, must, n in KNOWN:
        if stop():
            break
        with tempfile.TemporaryDirectory() as tmp:
            old = lessons.put(tmp, topic, when, text, "you")
            lessons.look_back(tmp, port, STORIES[n][2], STORIES[n][3], "on", went=[old["id"]])
            now = lessons.rows(tmp)
        fine = len(now) == 1 and all(m in now[0]["text"] for m in must) and (now[0]["text"] != text or not changes)
        right += fine
        rows.append(f"{'good ' if fine else 'WRONG'} known lesson, {name}: {len(now)} lesson(s) now | " + " || ".join(r["text"] for r in now))
    (out / "summary.md").write_text(f"# Kinds of work, and lessons\n\n## all: {right} of {len(rows)} right; {'stopped' if stop() else 'finished'}, {time.time() - began:.0f} s\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
