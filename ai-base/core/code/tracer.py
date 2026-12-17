"""Runs inside the traced program: writes down each project function as it is called. Started by live.py.

Use: python -I tracer.py <job.json>   job = {root, out, file, args, top, tests, only, limit}"""
import json
import os
import runpy
import sys
import threading

job = json.load(open(sys.argv[1], encoding="utf-8"))
root = os.path.normcase(os.path.realpath(job["root"])) + os.sep
skip = tuple(os.sep + s + os.sep for s in ("site-packages", "python3152", "node_modules", ".venv", "venv"))
out = open(job["out"], "a", encoding="utf-8", buffering=1)
names, depth, count, lock = {}, threading.local(), [0], threading.Lock()
main = threading.get_ident()


def ours(code):
    """The short file name when this code belongs to the project, else ""."""
    if code not in names:
        # a name without its folder is Python's own library out of a zip (python315.zip), not the project
        path = os.path.normcase(os.path.realpath(code.co_filename)) if os.path.isabs(code.co_filename) else ""
        inside = path.startswith(root) and not any(s in path[len(root) - 1:] for s in skip)
        names[code] = os.path.realpath(code.co_filename)[len(root):].replace(os.sep, "/") if inside else ""
    return names[code]


def watch(frame, event, arg):
    if event not in ("call", "return"):
        return
    code = frame.f_code
    if not code.co_flags & 1 or code.co_name[:1] == "<" or not ours(code):      # 1: a real function, not a class body
        return
    level = getattr(depth, "n", 0)
    if event == "return":
        depth.n = max(level - 1, 0)
        return
    depth.n = level + 1
    if count[0] >= job["limit"]:
        sys.setprofile(None)
        return
    with lock:
        count[0] += 1
        out.write(json.dumps([level, threading.get_ident() == main, names[code], code.co_firstlineno,
                              getattr(code, "co_qualname", code.co_name).replace("<locals>.", "")]) + "\n")


sys.path[:0] = [p for p in job["top"] if p not in sys.path]
sys.argv = [job["file"]] + job["args"]
threading.setprofile(watch)
if job["tests"]:
    import unittest
    loader = unittest.TestLoader()
    if job["only"]:
        loader.testNamePatterns = [f"*{job['only']}*"]
    place = os.path.dirname(job["file"])
    package = os.path.isfile(os.path.join(place, "__init__.py"))
    suite = loader.discover(place, os.path.basename(job["file"]), job["top"][0] if package else place)
    sys.setprofile(watch)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    sys.setprofile(None)
    sys.exit(not result.wasSuccessful())
sys.setprofile(watch)
try:
    runpy.run_path(job["file"], run_name="__main__")
finally:
    sys.setprofile(None)
