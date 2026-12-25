"""Runs Python code the model wrote, for tasks/dry_ghidra.py. The virtual files are put in a temporary folder and run there with a time limit.
A guard inside the process: C:\\work and C:\\tools mean the temporary folder, writing outside it is refused, no network, no other programs.
Only shopcalc.exe (answered by tasks/dry_shopcalc.py) and python itself can be started from the code. This stops accidents, it is NOT a wall against evil code."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

LIMIT = 10
GUARD = r'''
import sys, os, io, re, subprocess, runpy, importlib.util, time
root, old, cwd, *argv = sys.argv[1:]
drive = os.path.join(root, "c")
if sys.path and os.path.normcase(os.path.realpath(sys.path[0])) == os.path.normcase(os.path.realpath(root)): sys.path.pop(0)    # the small Python for Windows does not put it there: its first place is the standard library
real_popen, real_listdir, real_exists, busy = subprocess.Popen, os.listdir, os.path.exists, [0]
try:
    import resource
    resource.setrlimit(resource.RLIMIT_FSIZE, (20_000_000, 20_000_000)); resource.setrlimit(resource.RLIMIT_AS, (2 ** 31, 2 ** 31))
except Exception: pass

def fix(p):
    """C:\\work\\x -> the temporary folder, capital letters do not matter. Anything else stays."""
    if not isinstance(p, (str, os.PathLike)): return p
    s = os.fspath(p)
    if not isinstance(s, str): return p
    flat = re.sub(r"^/.*/(?=[cC]:/)", "", s.replace("\\", "/"))       # abspath() on Linux puts the folder in front
    if re.match(r"[cC]:/(work|tools|temp|users/me)(/|$)", flat): flat, at = flat[2:], drive
    elif os.name != "nt" and "\\" in s and not s.startswith("/"): at = os.getcwd()
    else: return p
    for part in flat.split("/"):
        if part in ("", "."): continue
        if part == "..": at = os.path.dirname(at); continue
        if not real_exists(os.path.join(at, part)) and os.path.isdir(at):
            part = next((n for n in real_listdir(at) if n.lower() == part.lower()), part)
        at = os.path.join(at, part)
    return at

def wrap(place, name, both=False):
    real = getattr(place, name, None)
    if real is None: return
    def f(*a, **k):
        if a: a = (fix(a[0]), *(fix(x) if both and n == 0 else x for n, x in enumerate(a[1:])))
        for w in ("file", "path", "name"):
            if w in k and not a: k[w] = fix(k[w])
        return real(*a, **k)
    setattr(place, name, f)

old_main = None
if old != "-":
    spec = importlib.util.spec_from_file_location("old_program_", old); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); old_main = m.main

class Started:
    """Stands for subprocess.Popen."""
    def __init__(self, args, bufsize=-1, executable=None, stdin=None, stdout=None, stderr=None, shell=False, cwd=None, env=None, text=None, universal_newlines=None, encoding=None, errors=None, **k):
        self.args = args
        say = [args] if isinstance(args, os.PathLike) else args
        a = [t[1:-1] if t[:1] in "\"'" and t[-1:] == t[:1] and len(t) > 1 else t for t in re.findall(r'"[^"]*"|\'[^\']*\'|\S+', say)] if isinstance(say, str) else [os.fspath(x) for x in say]
        if [x.lower() for x in a[:2]] in (["cmd", "/c"], ["cmd.exe", "/c"]): a = a[2:]
        name = re.split(r"[\\/]", a[0])[-1].lower() if a else ""
        err = b""
        if name in ("shopcalc", "shopcalc.exe") and old_main:
            out, self.returncode = old_main(a[1:]); out = out.encode("utf-8")
        elif re.fullmatch(r"(python|py)[\d.]*(\.exe)?", name) or a and a[0] == sys.executable:
            busy[0] += 1
            try:
                p = real_popen([sys.executable, "-B", "-X", "utf8", os.path.join(root, "guard.py"), root, old, str(fix(cwd) if cwd else os.getcwd()), *a[1:]], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                out, err = p.communicate(); self.returncode = p.returncode
            finally: busy[0] -= 1
        else:
            raise FileNotFoundError(2, "The system cannot find the file specified", a[0] if a else "")
        if stderr == subprocess.STDOUT: out, err = out + err, b""
        self.pid, self.stdin, plain = 4242, None, not (text or universal_newlines or encoding or errors)
        put = lambda b: io.BytesIO(b) if plain else io.StringIO(b.decode("utf-8", "replace").replace("\r\n", "\n"))
        def give(b, to, usual):
            if to == subprocess.PIPE: return put(b)
            if to is None: usual.write(b.decode("utf-8", "replace"))
            elif hasattr(to, "write"): to.write(b if "b" in getattr(to, "mode", "") else b.decode("utf-8", "replace"))
        self.stdout, self.stderr = give(out, stdout, sys.stdout), give(err, stderr, sys.stderr)
    def communicate(self, input=None, timeout=None): return (self.stdout.read() if self.stdout else None, self.stderr.read() if self.stderr else None)
    def wait(self, timeout=None): return self.returncode
    def poll(self): return self.returncode
    def kill(self): pass
    terminate = kill
    def __enter__(self): return self
    def __exit__(self, *a): pass

def system(line):
    try: return Started(line).returncode
    except FileNotFoundError: print(f"'{line.split()[0]}' is not recognized as an internal or external command,\noperable program or batch file."); return 1

inside = tuple({os.path.normcase(os.path.realpath(root)), os.path.normcase(os.path.abspath(root))})
def mine(p):
    if isinstance(p, int) or p is None: return True
    s = os.path.normcase(os.path.abspath(os.fsdecode(p)))
    return s == os.path.normcase(os.devnull) or any(s == i or s.startswith(i + os.sep) for i in inside) or any(os.path.normcase(os.path.realpath(s)).startswith(i + os.sep) for i in inside)
NEVER = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile", "os.kill", "socket.connect", "socket.bind", "socket.sendto", "ctypes.dlopen", "pty.spawn", "winreg.", "_winapi.CreateProcess", "signal.pthread_kill")
CHANGE = ("os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.chown", "os.truncate", "os.link", "os.symlink", "os.utime", "shutil.rmtree", "shutil.move", "shutil.copyfile")
def watch(event, args):
    if event == "open":
        path, mode, flags = args
        if (isinstance(mode, str) and set(mode) & set("wax+") or isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)) and not mine(path):
            raise PermissionError(13, "Access is denied", str(path))
    elif event.startswith(NEVER) and not busy[0]:
        raise PermissionError(13, f"Access is denied ({event})")
    elif event in CHANGE and not all(mine(p) for p in (args[1:2] if event == "shutil.copyfile" else args[:2] if event in ("os.rename", "os.link", "os.symlink", "shutil.move") else args[:1])):
        raise PermissionError(13, "Access is denied", str(args[0]))

import builtins, pathlib, shutil, tempfile
wrap(builtins, "open"); wrap(io, "open")
for n in ("exists", "isfile", "isdir", "getsize", "getmtime"): wrap(os.path, n)
for n in ("listdir", "scandir", "makedirs", "mkdir", "stat", "remove", "unlink", "rmdir", "chdir"): wrap(os, n)
for n in ("rename", "replace"): wrap(os, n, True)
wrap(importlib.util, "spec_from_file_location", False)
real_spec = importlib.util.spec_from_file_location
importlib.util.spec_from_file_location = lambda name, location=None, *a, **k: real_spec(name, fix(location), *a, **k)
subprocess.Popen, os.system = Started, system
os.chdir(cwd)
folders = sorted({d for d, _, names in os.walk(drive) if any(n.endswith(".py") for n in names)})
if not argv: print("Python 3.12.7 (interactive mode is not possible here)"); sys.exit(0)
while argv and argv[0] in ("-u", "-B", "-I", "-E", "-s") or argv[:1] == ["-X"]: argv = argv[2 if argv[0] == "-X" else 1:]
if argv and re.fullmatch(r"-3[\d.]*", argv[0]): argv = argv[1:]
how, rest = argv[0], argv[1:]
if how in ("-V", "--version"): print("Python 3.12.7"); sys.exit(0)
sys.addaudithook(watch)
if how == "-c":
    sys.argv, sys.path = ["-c", *rest[1:]], [os.getcwd(), *sys.path, *folders]
    exec(compile(rest[0] if rest else "", "<string>", "exec"), {"__name__": "__main__"})
elif how == "-m":
    sys.argv, sys.path = rest, [os.getcwd(), *sys.path, *folders]
    if not rest or importlib.util.find_spec(rest[0].split(".")[0]) is None: print(f"python: No module named {rest[0] if rest else ''}", file=sys.stderr); sys.exit(1)
    sys.argv = [rest[0], *(str(fix(x)) if re.match(r"[cC]:[\\/]", x) else x for x in rest[1:])]
    runpy.run_module(rest[0], run_name="__main__", alter_sys=True)
else:
    file = str(fix(how))
    if not os.path.isfile(file): print(f"python: can't open file '{how}': [Errno 2] No such file or directory", file=sys.stderr); sys.exit(2)
    file = os.path.abspath(file)
    sys.argv, sys.path = [file, *rest], [os.path.dirname(file), *sys.path, *folders]
    runpy.run_path(file, run_name="__main__")
'''


class Box:
    """with Box(files) as b: b.run(["C:\\\\work\\\\new\\\\a.py", "price"]) -> (output, exit code, only what went to stdout). files: {"C:\\\\work\\\\a.py": text or bytes}. old=False: the code cannot reach shopcalc.exe."""

    def __init__(self, files: dict, folders=(), old: bool = True):
        self.files, self.folders, self.old = files, folders, old

    def __enter__(self):
        self.root = Path(tempfile.mkdtemp(prefix="dry_"))
        (self.root / "c").mkdir()
        (self.root / "tmp").mkdir()
        (self.root / "guard.py").write_text(GUARD, encoding="utf-8")
        for name in self.folders:
            self.place(name).mkdir(parents=True, exist_ok=True)
        for name, text in self.files.items():
            path = self.place(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8", "replace"))
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.root, ignore_errors=True)

    def place(self, name: str) -> Path:
        parts = [p for p in name.replace("/", "\\").split("\\")[1:] if p not in ("", ".", "..")]
        return self.root.joinpath("c", *(re.sub(r'[<>:"|?*\0]', "_", p) for p in parts))

    def run(self, argv: list[str], cwd: str = "C:\\work", limit: float = LIMIT) -> tuple[str, int, str]:
        at = self.place(cwd)
        at.mkdir(parents=True, exist_ok=True)
        old = str(Path(__file__).with_name("dry_shopcalc.py")) if self.old else "-"
        env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "PATH", "LANG")}
        env |= {k: str(self.root / "tmp") for k in ("TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE")}
        p = subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(self.root / "guard.py"), str(self.root), old, str(at), *(str(a).replace("\0", "") for a in argv)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=at, start_new_session=os.name != "nt")
        try:
            out, err = p.communicate(timeout=limit)
            code = p.returncode
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                p.kill()
            else:
                os.killpg(p.pid, signal.SIGKILL)
            out, err = p.communicate()
            err, code = err + f"\nstopped: it took longer than {limit:g} seconds".encode(), 124
        out, err = self.plain(out), self.plain(self.short(err))
        return out + (("\n" if out and not out.endswith("\n") else "") + err if err else ""), code, out

    @staticmethod
    def short(err: bytes) -> bytes:
        """An error text without the lines of the guard and of runpy."""
        return re.sub(rb'  File "[^"\n]*(?:guard\.py|<frozen runpy>)", line [^\n]*\n(?:    [^\n]*\n)*', b"", err.replace(b'"<frozen runpy>"', b'"guard.py"'))

    def plain(self, raw: bytes) -> str:
        """The temporary folder reads as C: again."""
        text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
        for base in {str(self.root / "c"), os.path.realpath(self.root / "c")}:
            text = re.sub(re.escape(base) + r"([^\s\"',:;)]*)", lambda m: "C:" + m[1].replace("/", "\\"), text)
        return re.sub(r'(File ")[^"\n]*[\\/]lib[\\/]python3\.\d+[\\/]([^"\n]*")', lambda m: m[1] + "C:\\Python312\\Lib\\" + m[2].replace("/", "\\"), text)

    def changed(self) -> tuple[dict, list]:
        """What the code wrote or deleted: {name: text or bytes}, [names that are gone]."""
        new, gone = {}, [n for n in self.files if not self.place(n).exists()]
        had = {self.place(n): (n, t if isinstance(t, bytes) else t.encode("utf-8", "replace")) for n, t in self.files.items()}
        for path in (self.root / "c").rglob("*"):
            if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts and path.stat().st_size < 5_000_000:
                raw = path.read_bytes()
                name, before = had.get(path) or ("C:\\" + "\\".join(path.relative_to(self.root / "c").parts), None)
                if raw != before:
                    try:
                        new[name] = raw.decode("utf-8").replace("\r\n", "\n")
                    except UnicodeDecodeError:
                        new[name] = raw
        return new, gone
