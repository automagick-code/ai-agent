"""Projects that are not Python: how they are built and tested, told by the files that lie there; and the mistakes out of what a compiler says, each once, with the line of code it means (better coding tools for any project, 12-27)."""
from __future__ import annotations

import json
import re
from pathlib import Path

SKIP = {"node_modules", ".git", "bin", "obj", "target", "build", "dist", "out", "vendor", "venv", ".venv"}
ERRORS = (
    re.compile(r"^\s*(?P<file>[^\s:(][^:(\n]*?)\((?P<line>\d+)(?:,(?P<col>\d+))?(?:,\d+,\d+)?\)\s*:\s*(?P<kind>fatal error|error|warning)\s*(?P<code>[A-Z]+\d+)?\s*:\s*(?P<text>[^\n]+)", re.M),      # C#, TypeScript, Visual C++
    re.compile(r"^\s*(?P<file>(?:[A-Za-z]:)?[^\s:][^:\n]*?):(?P<line>\d+)(?::(?P<col>\d+))?:?\s+(?P<kind>fatal error|error|warning)\s*:?\s*(?P<code>TS\d+)?:?\s*(?P<text>[^\n]+)", re.M),      # gcc, clang, javac, tsc
    re.compile(r"^(?P<kind>error|warning)(?:\[(?P<code>\w+)\])?: (?P<text>[^\n]+)\n\s*--> (?P<file>[^\n:]+):(?P<line>\d+):(?P<col>\d+)", re.M),      # Rust
    re.compile(r"^e: (?:file://)?(?P<file>[^\n:]+(?::[\\/][^\n:]+)?):(?P<line>\d+):(?P<col>\d+)[: ]+(?P<text>[^\n]+)", re.M),      # Kotlin
    re.compile(r"^(?:vet: )?(?P<file>\.?[\w./\\-]+\.go):(?P<line>\d+):(?P<col>\d+): (?P<text>[^\n]+)", re.M),      # Go
)
SHOWN = 12
COMPILES = re.compile(r"\b(?:dotnet|msbuild|cl|gcc|g\+\+|clang\+*|cc|make|cmake|ninja|cargo|rustc|go (?:build|vet|run|test)|javac|gradlew?|mvnw?|kotlinc|tsc|npm run|csc)\b", re.I)      # only what these say is read as a list of mistakes


def _find(root: Path, *shapes: str, deep: int = 2) -> Path | None:
    """The first file of one of these shapes, the nearest to the top."""
    level = [root]
    for _ in range(deep + 1):
        for shape in shapes:
            if hit := next((p for f in level for p in sorted(f.glob(shape)) if p.is_file()), None):
                return hit
        level = [d for f in level for d in sorted(f.iterdir()) if d.is_dir() and d.name not in SKIP and not d.name.startswith(".")][:60] if level else []
    return None


def scripts(root: Path) -> dict:
    try:
        return json.loads((root / "package.json").read_text(encoding="utf-8-sig")).get("scripts") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def _own(root: Path, name: str, windows: bool) -> str | None:
    """gradlew, mvnw: the one that lies in the project counts more than an installed one."""
    file = root / (f"{name}.bat" if name == "gradlew" and windows else f"{name}.cmd" if windows else name)
    return (f".\\{file.name}" if windows else f"./{file.name}") if file.is_file() else None


def _targets(make: Path) -> set[str]:
    return set(re.findall(r"(?m)^([\w.-]+)\s*:(?!=)", make.read_text(encoding="utf-8", errors="replace")))


def tests(root: Path, target: str, windows: bool) -> list[str] | None:
    """The words of the command, None = no way known."""
    t = [target] if target else []
    if (root / "Cargo.toml").is_file():
        return ["cargo", "test", "--quiet", *t]
    if (root / "go.mod").is_file():
        return ["go", "test", "./...", *(["-run", target] if t else [])]
    if hit := _find(root, "*.sln", "*.slnx", "*.csproj", "*.fsproj", "*.vbproj"):
        return ["dotnet", "test", hit.relative_to(root).as_posix(), "--nologo", "-v", "q", *(["--filter", target] if t else [])]
    if _find(root, "build.gradle", "build.gradle.kts", deep=0):
        return [_own(root, "gradlew", windows) or "gradle", "test", "-q", *(["--tests", target] if t else [])]
    if (root / "pom.xml").is_file():
        return [_own(root, "mvnw", windows) or "mvn", "-q", "test", *([f"-Dtest={target}"] if t else [])]
    if (root / "composer.json").is_file() and _find(root, "phpunit.xml*", deep=0):
        return ["php", "vendor/bin/phpunit", *(["--filter", target] if t else [])]
    make = next((root / n for n in ("Makefile", "makefile", "GNUmakefile") if (root / n).is_file()), None)
    if make and (name := next((n for n in ("test", "check") if n in _targets(make)), None)):
        return ["make", name]
    if (root / "build" / "CTestTestfile.cmake").is_file():
        return ["ctest", "--test-dir", "build", "--output-on-failure", *(["-R", target] if t else [])]
    return None


def build(root: Path, target: str, windows: bool) -> tuple[list[str], str]:
    """(words of the command, a line about it). ValueError = nothing here to build."""
    s = scripts(root)
    if target and target in s:
        return ["npm", "run", target, "--silent"], ""
    if name := next((n for n in ("build", "compile", "typecheck") if n in s), None):
        return ["npm", "run", name, "--silent"], ""
    if (root / "tsconfig.json").is_file():
        return ["npx", "--no-install", "tsc", "--noEmit", "--pretty", "false"], "It only checks the types; the project has no build script."
    if (root / "Cargo.toml").is_file():
        return ["cargo", "build", "--quiet"], ""
    if (root / "go.mod").is_file():
        return ["go", "build", "./..."], ""
    if hit := (root / target if target and (root / target).is_file() else _find(root, "*.sln", "*.slnx", "*.csproj", "*.fsproj", "*.vbproj")):
        if hit.suffix in (".sln", ".slnx", ".csproj", ".fsproj", ".vbproj"):
            return ["dotnet", "build", hit.relative_to(root).as_posix(), "--nologo", "-v", "q", "-clp:NoSummary"], ""
    if _find(root, "build.gradle", "build.gradle.kts", deep=0):
        return [_own(root, "gradlew", windows) or "gradle", target or "assemble", "-q"], ""
    if (root / "pom.xml").is_file():
        return [_own(root, "mvnw", windows) or "mvn", "-q", "compile"], ""
    if (root / "CMakeLists.txt").is_file():
        if (root / "build" / "CMakeCache.txt").is_file():
            return ["cmake", "--build", "build", *(["--target", target] if target else [])], ""
        return ["cmake", "-S", ".", "-B", "build"], "This only prepares the folder build. Run what \"build\" once more: then it is built."
    if make := next((n for n in ("Makefile", "makefile", "GNUmakefile") if (root / n).is_file()), None):
        return ["make", *([target] if target else [])], f"By {make}."
    raise ValueError("Nothing here that is built: no build script in a package.json, no .sln, .csproj, Cargo.toml, go.mod, build.gradle, pom.xml, CMakeLists.txt or Makefile. Python needs no build: use what \"tests\" or \"program\".")


def mistakes(text: str, root: Path | None = None) -> str:
    """"" = no compiler speaks here. Errors first and each once; warnings are only counted when there are errors."""
    rows, seen = [], set()
    for shape in ERRORS:
        for m in shape.finditer(text):
            d = {k: v or "" for k, v in m.groupdict().items()}
            said = re.sub(r"\s*\[[^\]]*\.\w+proj[^\]]*\]\s*$", "", d["text"]).strip()
            key = (d["file"].replace("\\", "/").rsplit("/", 1)[-1], d["line"], said)
            if key not in seen:
                seen.add(key)
                rows.append((d.get("kind") or "error", d["file"].strip(), int(d["line"]), " ".join(x for x in (d.get("code", ""), said) if x)))
    bad = [r for r in rows if r[0] != "warning"]
    show = bad or rows
    if not show:
        return ""
    out = [f"{len(bad)} error{'s' if len(bad) != 1 else ''}" + (f", {len(rows) - len(bad)} warnings (left out)" if bad and len(rows) > len(bad) else "") if bad else f"0 errors, {len(rows)} warnings"]
    for _kind, file, line, said in show[:SHOWN]:
        out.append(f"{_short(file, root)}:{line}: {said}{_code(file, line, root)}")
    if len(show) > SHOWN:
        out.append(f"and {len(show) - SHOWN} more. The first ones often cause the others: mend them, then build again.")
    return "\n".join(out)


def _path(file: str, root: Path | None) -> Path | None:
    p = Path(file.replace("\\", "/"))
    return p if p.is_absolute() else root / p if root else None


def _short(file: str, root: Path | None) -> str:
    try:
        return Path(file).relative_to(root).as_posix() if root and Path(file).is_absolute() else file.replace("\\", "/").removeprefix("./")
    except ValueError:
        return file


def _code(file: str, line: int, root: Path | None) -> str:
    try:
        rows = _path(file, root).read_text(encoding="utf-8", errors="replace").splitlines()
        return f"\n    {rows[line - 1].strip()[:160]}" if 0 < line <= len(rows) and rows[line - 1].strip() else ""
    except (OSError, AttributeError, ValueError):
        return ""
