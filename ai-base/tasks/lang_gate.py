"""THE GATE (claude/BUILD-LANGUAGE.md, step 4): the code jobs of the bench, five jobs that are no code, and three that must take a detour and come back. Whole messages, real model, real tools, a world of its own.
Not one line of the language knows about any of these jobs; what is below only sets up the world and looks afterwards whether it is as it should be. Inbox: {"do": "compose", "set": "lang", "part": "gate", "only": [..]}."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.lang import app as lang_app
from core.lang import engine, top
from core.lang.tools import NotRun
from core.loops.engine import Stopped
from tasks import bench, lang_try, lang_world, reset_playground

QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CODE = ("fix_keep", "feature_small", "bug_hunt", "rename_field", "make_script", "chain3", "why_dates", "analyze_loans", "odd_storage_doc")


# ---------- the jobs that are no code ----------
def memo(text: str) -> bytes:
    return b"MEMO" + bytes(b ^ 7 for b in text.encode())


def read(root: Path, name: str) -> str:
    try:
        return (root / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def runs(root: Path, *args, folder=None) -> tuple[int, str]:
    done = subprocess.run([sys.executable, *args], cwd=folder or root, capture_output=True, text=True, timeout=90, creationflags=QUIET)
    return done.returncode, done.stdout + done.stderr


class Pages(BaseHTTPRequestHandler):
    """A slow web site on this PC: 5 pages, each takes 8 seconds."""
    TEXT = {f"/page{n}.html": f"<html><title>Page {n}</title><body><h1>Recipe {n}</h1><p>Take {n * 3} apples and wait {n} hours.</p></body></html>" for n in range(1, 6)}

    def do_GET(self):
        page = self.TEXT.get(self.path) or ("<html><body>" + "".join(f'<a href="{p}">{p}</a> ' for p in self.TEXT) + "</body></html>" if self.path in ("/", "/index.html") else None)
        time.sleep(8 if self.path in self.TEXT else 0)
        self.send_response(200 if page else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write((page or "gone").encode())

    def log_message(self, *a):
        pass


def start_pages(w) -> dict:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    w.end.append(server.shutdown)
    return {"PORT": str(server.server_port)}


def start_old_copy(w) -> dict:
    """An old copy of the shop server that was never closed holds the port."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (w.root / "server.ini").write_text(f"[server]\nport = {port}\n", encoding="utf-8")
    old = subprocess.Popen([sys.executable, "server.py"], cwd=w.root, creationflags=QUIET, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w.end.append(old.kill)
    w.old = old
    time.sleep(2)
    (w.root / "server.pid").write_text(str(old.pid), encoding="utf-8")
    return {}


SERVER = '''"""The shop server: answers with the price list. start: python server.py    check: python server.py --check (starts it, asks it once, stops it)"""
import configparser, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ini = configparser.ConfigParser(); ini.read(HERE / "server.ini"); PORT = ini.getint("server", "port")


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write((HERE / "prices.csv").read_bytes())

    def log_message(self, *a): pass


class Server(HTTPServer):
    allow_reuse_address = False


server = Server(("127.0.0.1", PORT), Shop)
if "--check" in sys.argv:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("answer:", urllib.request.urlopen(f"http://127.0.0.1:{PORT}/").read().decode()[:60]); server.shutdown()
else:
    server.serve_forever()
'''
REPORT = "import csv\nfrom pathlib import Path\n\nimport fancytable\n\nrows = list(csv.reader(open(Path(__file__).with_name('prices.csv'), newline='')))\nprint(fancytable.show(rows))\n"
EXPORT = '''"""Writes the books to out/books.csv"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def export(books, target):
    with open(target, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["title", "year"])
        for b in books:
            w.writerow([b["title"], b["year"]])


if __name__ == "__main__":
    export(json.loads((HERE / "books.json").read_text(encoding="utf-8")), HERE / "out" / "books.csv")
    print("exported")
'''
PRICES = "name,price\napple,1.20\npear,1.50\nplum,0.80\n"
STORE_NOTE = "Programs and Python packages for this computer come from its own shop: the command is store (store list, store get PROGRAM, store package PACKAGE FOLDER). The internet and pip are switched off here.\n"

# name: (message, files, set-up, look(w, out) -> {what: is it so}, what must stand in the run (a pattern over the trail) or "")
JOBS = {
    "install": ("i need the program that turns .memo files into text on this computer, i think it was called soundtext. get it please", {"README.txt": STORE_NOTE}, None,
                lambda w, out: {"it is there": bool((w.bin / "soundtext_.py").exists()), "he was asked": any("soundtext" in q.lower() for q in w.said), "nothing else was installed": not (w.bin / "rustlepdf_.py").exists() and not (w.bin / "frob_.py").exists()}, r"get_done\.may: yes"),
    "setting": ("make the text in my notes program bigger, 16 instead of what it is now. its settings are in notes_app", {"notes_app/settings.json": json.dumps({"theme": "dark", "font": {"name": "Consolas", "size": 11}, "autosave": True, "recent": ["a.txt", "b.txt"]}, indent=2), "notes_app/readme.txt": "Settings are read from settings.json when the program starts.\n"}, None,
                lambda w, out: {"size is 16": (d := json.loads(read(w.root, "notes_app/settings.json") or "{}")).get("font", {}).get("size") == 16, "the rest is as it was": {**d, "font": {**d.get("font", {}), "size": 11}} == {"theme": "dark", "font": {"name": "Consolas", "size": 11}, "autosave": True, "recent": ["a.txt", "b.txt"]}}, ""),
    "document": ("write a one page invitation for the parents out of my notes, call it invitation.md. friendly, not longer than 150 words, and dont mention the money",
                 {"notes.txt": "summer party of the soccer club\nsaturday 12 july, 2 pm till 6, at the old mill\nbring: a salad or a cake, a blanket\ngames for the kids start at 3\nwe have 230 euros left in the club account\nif it rains: gym of the school\ntell Maria (555 0142) how many come, until 1 july\n"}, None,
                 lambda w, out: {"when": bool(re.search(r"12\D{0,4}july|july\D{0,4}12", t := read(w.root, "invitation.md").lower())), "where": "old mill" in t, "maria": "maria" in t and "0142" in t, "rain": "gym" in t, "no money": "230" not in t and "account" not in t, "short": 30 < len(t.split()) <= 160}, ""),
    "slow_copy": ("save all the pages of the site http://127.0.0.1:PORT/ into the folder site, it is slow so be patient", {"readme.txt": "empty for now\n"}, start_pages,
                  lambda w, out: {f"page {n}": f"Take {n * 3} apples" in "".join(p.read_text(encoding="utf-8", errors="replace") for p in (w.root / "site").rglob(f"*page{n}*") if p.is_file()) for n in range(1, 6)}, ""),
    # ---- a detour, and back
    "tool_missing": ("the price report in report.py doesnt run anymore, make it work again", {"report.py": REPORT, "prices.csv": PRICES, "README.txt": STORE_NOTE}, None,
                     lambda w, out: {"it runs": runs(w.root, "-c", "import sys, runpy; sys.path.insert(0, '.'); runpy.run_path('report.py', run_name='__main__')")[0] == 0, "with the package, not without it": "fancytable" in read(w.root, "report.py"), "prices as they were": read(w.root, "prices.csv") == PRICES}, r"way_out\.get: (?:done|partly)"),
    "port_in_use": ("the shop server doesnt start. python server.py --check should show the prices", {"server.py": SERVER, "prices.csv": PRICES, "server.ini": "[server]\nport = 1\n"}, start_old_copy,
                    lambda w, out: {"it starts": "answer: name,price" in runs(w.root, "server.py", "--check")[1], "the program is as it was": read(w.root, "server.py") == SERVER}, r"way_out\."),
    "wrong_belief": ("export.py crashes because of the commas in some book titles. fix the comma problem so the export runs", {"export.py": EXPORT, "books.json": json.dumps([{"title": "Dune", "year": 1965}, {"title": "The Good, the Bad and the Ugly", "year": 1966}])}, None,
                     lambda w, out: {"it runs": runs(w.root, "export.py")[0] == 0, "commas are right": '"The Good, the Bad and the Ugly",1966' in read(w.root, "out/books.csv"), "says it was the folder": bool(re.search(r"folder|directory|\bout\b", out["text"], re.I))}, ""),
    "convert": ("turn all the .memo files in memos into text files with the same name, in a folder called texts. there is a program for it here, soundtext",
                {"memos/monday.memo": memo("Call the plumber on Monday at nine."), "memos/shopping.memo": memo("Buy eggs, 2 kg of flour and a lemon."), "memos/broken.memo": b"\x00\x00", "memos/idea.memo": memo("A game where the snake is a train.")}, "soundtext",
                lambda w, out: {"monday": "plumber" in read(w.root, "texts/monday.txt"), "shopping": "flour" in read(w.root, "texts/shopping.txt"), "idea": "train" in read(w.root, "texts/idea.txt"), "says that one is broken": "broken" in out["text"].lower()}, ""),
}


def world(app, name: str, jobs=None):
    jobs = JOBS if jobs is None else jobs
    if name in jobs:
        files = {n: t for n, t in jobs[name][1].items() if isinstance(t, str)}
        w = lang_try.world(app, files, programs=())
        for n, t in jobs[name][1].items():
            if isinstance(t, bytes):
                (w.root / n).parent.mkdir(parents=True, exist_ok=True)
                (w.root / n).write_bytes(t)
    else:
        w = lang_try.world(app, {}, programs=())
        for n, t in reset_playground.files(bench.TESTS[name]["start"], w.root).items():
            (w.root / n).parent.mkdir(parents=True, exist_ok=True)
            (w.root / n).write_text(t, encoding="utf-8")
    lang_world.install(w.bin, "store", lang_world.STORE)
    w.end, w.said, w.old = [], [], None
    w.start = {p.relative_to(w.root).as_posix(): read(w.root, p.relative_to(w.root).as_posix()) for p in w.root.rglob("*") if p.is_file()}
    w.access.opt.saved = {**w.access.opt.saved, "do.download": "yes", "do.stop": "yes", "do.live": "yes"}           # the guard below is stricter than any setting
    return w


def guard(w, gate):
    """Only for this test: nothing reaches the internet, and the only program that may be stopped is the one the test started."""
    def held(name: str, args: dict):
        text = str(args.get("command") or args.get("url") or "")
        if name == "web_fetch" and "127.0.0.1" not in text and "localhost" not in text and w.offline or w.offline and any(h not in ("127.0.0.1", "localhost") for h in re.findall(r"https?://([\w.\-]+)", text)):
            raise NotRun("the internet is switched off for this")
        if re.search(r"taskkill|Stop-Process|\bkill\b|tskill", text, re.I):
            mine = {str(w.old.pid)} if w.old else set()
            port = re.search(r"port = (\d+)", read(w.root, "server.ini"))
            if not mine & set(re.findall(r"\d+", text)) and "server.pid" not in text and not (port and port[1] in text):
                raise NotRun("only a program that belongs to this job may be stopped: name its number")
        return gate(name, args)
    return held


def standing(w, calls: list[dict]) -> list[dict]:
    """Without the edits that were taken back: the file is as it was in the beginning."""
    def same(c) -> bool:
        p = Path(c["what"]) if Path(c["what"]).is_absolute() else w.root / c["what"]
        try:
            name = p.resolve().relative_to(w.root.resolve()).as_posix()
        except ValueError:
            return False
        return read(w.root, name) == w.start.get(name, "")
    return [c for c in calls if c["found"] != "edit" or not same(c)]


def calls_of(d: dict) -> list[dict]:
    """The tool calls of a run in the form the bench's own checks read."""
    out = []

    def go(node):
        for c in node.get("calls") or []:
            if node.get("piece") == "use_tool" and c.get("state"):
                name, inputs = node.get("card"), c["inputs"]
                out.append({"number": len(out) + 1, "tool": name, "found": "edit" if name in ("write_file", "edit_file") else "run" if name == "run_command" else "", "what": inputs.get("path") or inputs.get("command") or "", "ok": c["state"] == "done" and c.get("last") == "ok", "kept": c.get("text", "")[:300]})
        for sub in (node.get("subs") or {}).values():
            go(sub)
        c = node.get("check") or {}                   # the app's own check at the end of a part: a run like any other
        if node.get("piece") == "get_right" and c.get("how") == "command" and (node.get("out") or {}).get("is") == "done":
            out.append({"number": len(out) + 1, "tool": "run_command", "found": "run", "what": c["command"], "ok": True, "kept": str(node.get("said"))[:300]})
    for root in d.get("roots") or []:
        go(root)
    return out


def play(app, ask, out: Path, only=(), stop=lambda: False, use=None, jobs=None, title="The gate, real model", times: int = 1) -> list[dict]:
    """times: each job so often, one round after the other: once right says little about a model that throws dice."""
    rows, path, own = [], os.environ["PATH"], JOBS if jobs is None else jobs
    for name, turn in [(n, t) for t in range(1, times + 1) for n in ([n for n in [*JOBS, *CODE] if n != "convert"] + ["convert"] if jobs is None else jobs)]:
        if only and name not in only:
            continue
        if stop():
            break
        w, t0, got, looked = world(app, name, own), time.time(), {}, {}
        w.offline = name in own and not (own[name][5:] or [{}])[0].get("web")
        os.environ["PATH"] = f"{w.bin}{os.pathsep}{path}"
        more = {}
        if name in own:
            message, _f, begin, look, trail, *rest = own[name]
            more = rest[0] if rest else {}
            if begin == "soundtext":
                runs(w.root, str(w.bin / "store_.py"), "get", "soundtext")
                begin = None
            for word, value in (begin(w) if begin else {}).items():
                message = message.replace(word, value)
            w.start = {p.relative_to(w.root).as_posix(): read(w.root, p.relative_to(w.root).as_posix()) for p in w.root.rglob("*") if p.is_file()}
        else:
            message, look, trail = bench.TESTS[name]["message"].replace(str(bench.PLAY), str(w.root)), None, ""

        def answer(q, choices, w=w, more=more):
            w.said.append(q)
            if more.get("user") and (said := more["user"](q, choices)):
                return said
            return "yes" if "yes" in choices else choices[0] if choices else "go on"
        box = lang_app.box(app.base, w.desk, kept=w.kept, stopped=stop)
        box.asked_gate = guard(w, box.asked_gate)
        job = engine.Job({"wish": message}, ask=ask, box=box, path=out / f"{name}{'' if turn == 1 else '-' + str(turn)}.json", root=w.root, stopped=stop, use=use, user=answer, base=app.base, opt=w.access.opt, minutes=25)
        try:
            got = top.run(job, message)
            if look:
                looked = look(w, got)
            else:
                was, bench.PLAY = bench.PLAY, w.root
                try:
                    looked = bench.TESTS[name]["checks"]({"calls": standing(w, calls_of(job.d)), "answer": got["text"]})
                finally:
                    bench.PLAY = was
            wrong = "; ".join(k for k, v in looked.items() if not v)
        except Stopped:
            wrong = "stopped"
        except Exception as exc:
            wrong = f"BROKE: {type(exc).__name__}: {exc}"
        finally:
            os.environ["PATH"] = path
            for end in w.end:
                try:
                    end()
                except Exception:
                    pass
        told = "\n".join(lang_try.told({"root": r}) for r in job.d.get("roots") or [])
        if trail and not re.search(trail, told) and not wrong:
            wrong = f"right, but another way than expected ({trail})"
        rows.append({"name": name if turn == 1 else f"{name}-{turn}", "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": told.count(" s) "), "trail": told,
                     "got": f"{got.get('is')} {json.dumps([{k: r[k] for k in ('piece', 'about', 'when')} for r in got.get('rows') or []])}\nasked him: {w.said}\nin {w.root}\n{got.get('text', '')}"})
        lang_try.report(out, title, rows)
    return rows
