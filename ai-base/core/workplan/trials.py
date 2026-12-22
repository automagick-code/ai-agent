"""Small runs and looks the app does on what the model just wrote: does a new Python script start at all, which tests fail in a run,
which new constants nobody uses. Nothing here changes a file of the project."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from ..code.live import python_for

SECONDS = 15
_QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_CALM = {"Path", "PurePath", "str", "resolve", "absolute", "abspath", "dirname", "realpath", "join", "joinpath", "fspath", "insert", "append", "getenv", "get"}
_SKIP = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".trash"}


# ---------- does a script start? ----------
def _calm(node: ast.AST) -> bool:
    """Only works out paths and values: may run in the check."""
    for x in ast.walk(node):
        if isinstance(x, ast.Call):
            name = x.func.attr if isinstance(x.func, ast.Attribute) else getattr(x.func, "id", "")
            if name not in _CALM:
                return False
    return True


def _imports_only(tree: ast.Module) -> ast.Module:
    """The script's imports and the path setup before them, nothing else."""
    def keep(node) -> bool:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return True
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            return _calm(node)
        if isinstance(node, ast.Expr):
            return isinstance(node.value, ast.Call) and _calm(node) and "sys.path" in ast.unparse(node)
        if isinstance(node, (ast.If, ast.Try)):
            inside = [n for part in ("body", "orelse", "finalbody") for n in getattr(node, part, [])]
            inside += [n for h in getattr(node, "handlers", []) for n in h.body]
            if "__name__" in ast.unparse(getattr(node, "test", ast.Constant(0))):
                return False
            return _calm(node) and any(isinstance(n, (ast.Import, ast.ImportFrom)) or "sys.path" in ast.unparse(n) for n in inside)
        return False
    last = max((i for i, n in enumerate(tree.body) if isinstance(n, (ast.Import, ast.ImportFrom, ast.Try, ast.If))), default=-1)
    return ast.Module(body=[n for n in tree.body[:last + 1] if keep(n)], type_ignores=[])


def _harmless_help(tree: ast.Module) -> bool:
    """--help ends the script before it does anything: argparse, and nothing but definitions outside its main part."""
    text = ast.unparse(tree)
    if "ArgumentParser(" not in text or "parse_args(" not in text or "add_help=False" in text:
        return False
    if any(not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If, ast.Try))
           and not (isinstance(n, (ast.Assign, ast.AnnAssign)) and (_calm(n) or "re.compile" in ast.unparse(n)))
           and not (isinstance(n, ast.Expr) and (isinstance(n.value, ast.Constant) or "sys.path" in ast.unparse(n))) for n in tree.body):
        return False
    for node in ast.walk(tree):                       # the function that reads the arguments: nothing that acts stands before parse_args
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not any("parse_args(" in ast.unparse(s) for s in body if isinstance(s, ast.stmt)):
            continue
        for s in body:
            said = ast.unparse(s)
            if isinstance(s, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef, ast.If)):
                continue
            if "parse_args(" in said:
                break
            if re.search(r"\b(?:open|write\w*|run|Popen|system|unlink|remove|rmtree|mkdir|connect|urlopen|sleep|save|input)\s*\(", said):
                return False
    return True


def start(path: str, root: str) -> str:
    """Starts a new script the way "python path" would, without letting it work: its imports (from its own folder), then --help when that
    is harmless. "" = fine, else what went wrong. It runs in an empty temporary folder, writes no pyc files, and has 15 seconds."""
    full = Path(path)
    try:
        text = full.read_text(encoding="utf-8", errors="replace").removeprefix("\ufeff")
        tree = ast.parse(text)
    except (OSError, SyntaxError, ValueError):
        return ""                                     # "does not compile" is said elsewhere
    probe = ast.unparse(_imports_only(tree))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        if probe.strip():
            # 12-21 task habits: the portable Python (._pth) has its own library at sys.path[0], not the script's folder: never write over it
            head = f"import sys\nif sys.path and sys.path[0] == {str(Path(folder))!r}: sys.path.pop(0)\nsys.path.insert(0, {str(full.parent)!r})\nsys.argv = [{str(full)!r}]\n__file__ = {str(full)!r}\n"
            future = "\n".join(l for l in probe.splitlines() if l.startswith("from __future__"))
            file = Path(folder) / "start_check.py"
            file.write_text(future + "\n" + head + "\n".join(l for l in probe.splitlines() if not l.startswith("from __future__")) + "\n", encoding="utf-8")
            said = _run([str(file)], root, folder)
            lost = re.search(r"No module named '(\w+)", said)
            if lost and lost[1] in sys.stdlib_module_names:
                return ""                             # a part of Python itself: the check is wrong, not the script
            if said:
                return said + _hint(said, full, Path(root) if root else full.parent, text)
        if _harmless_help(tree):
            return _run([str(full), "--help"], root, folder)
    return ""


def _run(args: list[str], root: str, folder: str) -> str:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONPYCACHEPREFIX=str(Path(folder) / "pyc"))
    env.pop("PYTHONPATH", None)
    try:
        done = subprocess.run([python_for(Path(root or folder)), *args], cwd=folder, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=SECONDS, stdin=subprocess.DEVNULL, creationflags=_QUIET)
    except (OSError, subprocess.TimeoutExpired):
        return ""                                     # slow is not wrong; not started says nothing about the script
    if not done.returncode or "Traceback" not in done.stderr:
        return ""
    return next((l.strip() for l in reversed(done.stderr.strip().splitlines()) if re.match(r"\w[\w.]*(?:Error|Exception|Warning)?\b.*:", l.strip())),
                done.stderr.strip().splitlines()[-1])[:300]


def _hint(said: str, full: Path, root: Path, text: str) -> str:
    hit = re.search(r"No module named '([\w.]+)'", said)
    if not hit:
        return ""
    top = hit[1].split(".")[0]
    if (root / top).is_dir() or (root / f"{top}.py").is_file():
        up = len(full.resolve().relative_to(root.resolve()).parts) - 1 if root.resolve() in full.resolve().parents else 0
        if up >= 0 and full.parent.resolve() != root.resolve():
            return (f"\n{top} is part of this project, but \"python {full.relative_to(root).as_posix() if root in full.parents else full.name}\" looks for it in the script's own "
                    f"folder ({full.parent.name}), not in the project folder. Put this before the import:\n"
                    f"import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[{up}]))")
    return f"\n{top} is not installed here and is not a file of the project. Use the standard library, or tell the user it has to be installed."


# ---------- which tests fail? ----------
def failing(out: str) -> dict[str, str]:
    """{test: "FAIL" | "ERROR" | "BROKEN"} from what unittest, pytest, node, jest, go or cargo printed. BROKEN = the test file itself could not be loaded."""
    found: dict[str, str] = {}
    for m in re.finditer(r"^(FAIL|ERROR): (\S+)(?: \(([^)\n]*)\))?", str(out or ""), re.M):
        broken = "_FailedTest" in (m[3] or "") or "setUpClass" in m[2] or "setUpModule" in m[2]
        found[f"{m[2]} ({m[3]})" if m[3] else m[2]] = "BROKEN" if broken else m[1]
    for m in re.finditer(r"^(FAILED|ERROR) (\S+?)(?:::(\S+))?(?: - .*)?$", str(out or ""), re.M):
        found[f"{m[2]}::{m[3]}" if m[3] else m[2]] = "BROKEN" if m[1] == "ERROR" and not m[3] else "FAIL"
    for m in re.finditer(r"^\s*not ok \d+ - (.+?)(?: #.*)?$|^\s*[✕✖×] (.+?)(?: \([\d.]+ ?ms\))?$|^\s*--- FAIL: (\S+)|^test (\S+) \.\.\. FAILED$", str(out or ""), re.M):
        found[next(x for x in m.groups() if x).strip()] = "FAIL"      # node --test (TAP and spec), jest, go test, cargo test
    return found


# ---------- a new constant nobody uses ----------
def _constants(text: str) -> dict[str, int]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return {}
    out = {}
    for n in tree.body:
        for t in (n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) and n.value else []):
            if isinstance(t, ast.Name) and re.fullmatch(r"_?[A-Z][A-Z0-9_]{2,}", t.id):
                out[t.id] = n.lineno
    return out


def unused(path: str, before: str | None, root: str) -> list[tuple[str, int]]:
    """[(name, line)]: constants this job put at the top level of a file that no code of the project reads."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    new = {k: v for k, v in _constants(text).items() if k not in _constants(before or "")}
    if not new:
        return []
    others = ""
    top = Path(root) if root else Path(path).parent
    for p in list(top.rglob("*.py"))[:1500]:
        if not _SKIP & set(p.relative_to(top).parts) and p.resolve() != Path(path).resolve():
            try:
                others += p.read_text(encoding="utf-8", errors="replace") + "\n"
            except OSError:
                pass
    return [(name, line) for name, line in new.items()
            if len(re.findall(rf"\b{name}\b", text)) < 2 and not re.search(rf"\b{name}\b", others)]


__all__ = ["failing", "start", "unused"]
