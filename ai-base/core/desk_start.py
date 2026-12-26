"""Starts Python the way every normal Python does, for the portable Python of the app, which looks for imports neither in the current folder nor beside the script nor in PYTHONPATH.
desk_start.py FILE args.. | desk_start.py -m MODULE args.. | desk_start.py --args BASE64 (a list as JSON: started exactly like that, for words PowerShell 5 would break: quotes, empty ones).
Its own lines do not stand in an error. Runs alone: imports nothing of the app."""
import base64
import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import traceback


def exact(code):
    words = json.loads(base64.b64decode(code).decode("utf-8"))
    first = sys.executable if words[0].lower() in ("python", "python3", "py") else shutil.which(words[0]) or words[0]
    text = typed()
    return subprocess.run([first, *words[1:]], **({"input": text} if text else {"stdin": subprocess.DEVNULL})).returncode


def typed():
    """What the model types into a program that asks (the tool run, "typed")."""
    return base64.b64decode(os.environ.pop("AGENT_TYPED", ""))


def main():
    if sys.argv[1] == "--args":
        return exact(sys.argv[2])
    text = typed()
    if text:
        sys.stdin = io.TextIOWrapper(io.BytesIO(text), encoding="utf-8")
    more = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    if sys.argv[1] == "-c":                       # code in the command: every normal Python finds the files of the folder it stands in
        code, sys.argv = sys.argv[2], ["-c", *sys.argv[3:]]
        sys.path[:0] = [os.getcwd(), *map(os.path.abspath, more)]
        try:
            exec(compile(code, "<string>", "exec"), {"__name__": "__main__", "__builtins__": __builtins__})
        except Exception as exc:
            return told(exc)
        return 0
    module = sys.argv[1] == "-m"
    target = sys.argv[2 if module else 1]
    sys.argv = sys.argv[2:] if module else sys.argv[1:]
    sys.path[:0] = [os.getcwd() if module else os.path.dirname(os.path.abspath(target)), *map(os.path.abspath, more)]
    try:
        if module:
            runpy.run_module(target, run_name="__main__", alter_sys=True)
        else:
            if not os.path.exists(target):
                print(f"python: can't open file '{os.path.abspath(target)}': [Errno 2] No such file or directory", file=sys.stderr)
                return 2
            runpy.run_path(target, run_name="__main__")
    except ImportError as exc:
        if module and re.match(r"No module named [^'\"]", str(exc)) or module and exc.name is None and not os.path.exists(target) and "runpy" in str(exc.__traceback__.tb_next.tb_frame.f_code.co_filename) and exc.__traceback__.tb_next.tb_next.tb_next is None:
            print(f"python: {exc}", file=sys.stderr)      # the module itself is not there
            return 1
        return told(exc)
    except Exception as exc:
        return told(exc)
    return 0


def told(exc):
    tb = exc.__traceback__
    while tb and (tb.tb_frame.f_code.co_filename == __file__ or "runpy" in tb.tb_frame.f_code.co_filename):
        tb = tb.tb_next
    traceback.print_exception(type(exc), exc, tb)
    return 1


if __name__ == "__main__":
    sys.exit(main())
