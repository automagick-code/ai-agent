"""Cleanup: removes the built-in llama.cpp chat and moves junk into _old. Safe to run again."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OLD = ROOT / "_old"


def digest(path):
    return hashlib.sha1(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def move(name):
    source, target = ROOT / name, OLD / name
    if not source.exists():
        return
    number = 1
    while target.exists():
        number += 1
        target = OLD / f"{name}-{number}"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(source), str(target))
        print("moved  ", name)
    except OSError as exc:
        print("COULD NOT MOVE", name, "-", exc)


def main():
    if not (ROOT / "ai-base" / "main.py").is_file():
        print("Put the 'cleanup' folder directly inside your ai-agent folder, then try again.")
        return
    plan = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    given = HERE / "given"
    different = []
    for name, wanted in plan["expect"].items():
        path = ROOT / name
        new = given / name
        if path.is_file() and digest(path) != wanted and not (new.is_file() and digest(path) == digest(new)):
            different.append(name)
    if different:
        print("STOPPED. Nothing was changed. These files differ from what I was shown on GitHub:")
        print("\n".join("  " + n for n in different))
        print("Send me this list.")
        return
    for name in plan["junk"]:
        move(name)
    for name in plan["delete"]:
        (ROOT / name).unlink(missing_ok=True)
    for source in given.rglob("*"):
        if source.is_file():
            target = ROOT / source.relative_to(given)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    for cache in (ROOT / "ai-base").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    print("\nRunning tests...")
    result = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                            cwd=ROOT / "ai-base", capture_output=True, text=True)
    print(result.stderr[-3000:])
    print("RESULT:", "ALL GOOD. Commit and push in GitHub Desktop." if result.returncode == 0
          else "TESTS FAILED. Send me a screenshot of this window.")
    print("\nNow in your project folder:", ", ".join(sorted(p.name for p in ROOT.iterdir())))
    print("You can delete the 'cleanup' folder. Retired files are in _old (delete it whenever you like).")


if __name__ == "__main__":
    main()
