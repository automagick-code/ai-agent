"""Does the tool "computer" (core/hands.py, core/desktop.py) work on this PC? Without the model: every way of it once, on a window of its own (tasks/practice_window.ps1).
Inbox: {"do":"compose","set":"lang","part":"input"}. Result: logs/compose/<time>/summary.md and the pictures it took."""
from __future__ import annotations

import json
import subprocess
import time
import traceback
from pathlib import Path

from core import hands

WINDOW = Path(__file__).with_name("practice_window.ps1")


def start(file: Path):
    return subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(WINDOW), "-Out", str(file)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def saved(file: Path) -> dict:
    try:
        return json.loads(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    from core.desktop import Desktop
    if (use or {}).get("watch"):                      # touches nothing: does it notice him, also through a remote control?
        d, seen = Desktop(), []
        for _ in range(int(use["watch"])):
            seen.append(f"{time.strftime('%H:%M:%S')} last input of somebody else {min(d.idle(), 9999):.1f} s ago, mouse at {d.cursor()}")
            (out / "summary.md").write_text("\n".join(seen), encoding="utf-8")
            time.sleep(1)
            if stop():
                break
        return
    file, rows, d = out / "saved.json", [], Desktop()
    hands.port_of[0] = app.server.status().get("port")
    h, program = hands.Hands(d, "input-try", way=(use or {}).get("way", "hands")), start(file)

    def step(name: str, args, good) -> None:
        if stop():
            return
        t = time.time()
        try:
            got = args() if callable(args) else h.do(args)
            ok = good(got)
        except Exception as exc:
            got, ok = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-200:]}", False
        rows.append((ok, f"## {'ok' if ok else 'NOT RIGHT'}: {name} ({time.time() - t:.1f} s)\n{str(args)[:200] if not callable(args) else ''}\n```\n{str(got)[:2500]}\n```"))
        (out / "summary.md").write_text(f"# Mouse and keyboard on this PC ({h.way}): {sum(r[0] for r in rows)} of {len(rows)} right\n\n" + "\n\n".join(r[1] for r in rows), encoding="utf-8")

    def picture():
        w = h.window("practice")
        data = d.shot(d.rect(w["id"]))
        (out / "window.png").write_bytes(data)
        (out / "screen.png").write_bytes(d.shot(d.whole()))
        return f"{len(data)} bytes, window {d.rect(w['id'])}, screen {d.whole()}"

    def red():
        said = h.do({"op": "see", "window": "practice", "question": "Where is the red square?"})
        place = [int(x) for x in __import__("re").findall(r"\(at x (-?\d+), y (-?\d+)\)", said)[0]]
        return said + "\n" + h.do({"op": "click", "window": "practice", "x": place[0], "y": place[1]})
    try:
        step("wait for the window", {"op": "wait", "text": "practice window", "seconds": 40}, lambda g: "It is there" in g)
        if not any("practice window" in w["title"].lower() for w in d.windows()):
            return
        step("list the windows", {"op": "windows"}, lambda g: "Practice window" in g)
        step("a picture", picture, lambda g: int(g.split()[0]) > 1000)
        step("look at the controls", lambda: h.do({"op": "look", "window": "practice"}) + ("\n" + d.trouble if d.trouble else ""), lambda g: "Save" in g and "Brings a dog" in g)
        step("type into a field", {"op": "type", "on": "Guest name", "text": "Änne O'Hara, 3 + 4"}, lambda g: "Typed" in g or "Filled" in g)
        step("choose from a list", {"op": "click", "on": "Tower"}, lambda g: "Click" in g or "Pressed" in g)
        step("tick a box", {"op": "click", "on": "Brings a dog"}, lambda g: "Click" in g or "Pressed" in g)
        step("two lines, like a person", {"op": "type", "on": "Remarks", "text": "late\nabout 9", "slow": True}, lambda g: "Typed" in g or "Filled" in g)
        step("tab and shift+tab", {"op": "key", "keys": "tab shift+tab"}, lambda g: "Pressed" in g)
        step("see the red square and click it", red, lambda g: "Click" in g or "Pressed" in g)
        step("save", {"op": "click", "on": "Save"}, lambda g: "saved" in g)
        step("what the window wrote", lambda: json.dumps(saved(file), ensure_ascii=False), lambda g: saved(file) == {"name": "Änne O'Hara, 3 + 4", "room": "Tower", "dog": True, "remarks": "late\r\nabout 9", "red": 1})
        step("the menu", lambda: h.do({"op": "click", "on": "File"}) + h.do({"op": "key", "keys": "down enter"}) + h.do({"op": "look"}), lambda g: "Hara" not in g and "'on'" not in g)
    finally:
        program.terminate()
