"""The pretend Windows shell for tasks/dry_ghidra.py: the tool "run". Knows the usual cmd and PowerShell words, the few programs of this job, and python (run for real, see dry_safe.py).
Anything else gets the usual "is not recognized". A command never raises."""
from __future__ import annotations

import ntpath
import re

from tasks import dry_ghidra as world
from tasks import dry_pages, dry_safe, dry_shopcalc

HOME = r"C:\work"
PATH = {"diec": world.DIEC, "java": "", "python": "", "winget": "", "curl": "", "tar": ""}
DIE = """PE64
    Operation system: Windows(Vista)[AMD64, 64-bit, Console]
    Linker: Microsoft Linker(14.36.32532)
    Compiler: Microsoft Visual C/C++(19.36.32532)[C]
    Language: C
    Tool: Visual Studio(2022 version 17.6)
    Debug data: PDB file link(7.0)
(no packer, no .NET: native machine code)
"""
ENDS = {"&&", "||", ";", "&", "\n", "|"}


def run(s, what: str, target: str, args) -> str:
    args = [str(a) for a in args] if isinstance(args, (list, tuple)) else [str(args)] if args else []
    what, target = what.strip().lower(), target.strip()
    if what == "tests":
        file = s.path(target) if target else ""
        argv = ["python", file, *args] if file.lower().endswith(".py") else ["python", "-m", "unittest", *(["discover", "-s", file] if file and s.is_dir(file) else [target] if target else ["discover"]), *args]
        if not target:
            tests = [v[0] for k, v in sorted(s.files.items()) if re.match(r"test[^\\]*\.py$", ntpath.basename(k))]
            if not tests:
                return "FAILED: there are no tests here (no file test_*.py)"
            argv = ["python", tests[0]] if "unittest.main" in s.text(tests[0].lower()) else ["python", "-m", "unittest", "discover", "-s", ntpath.dirname(tests[0])]
    elif not target:
        return "error: target is missing: what should be run?"
    elif what in ("python file", "program"):
        argv = [target.strip("\"'"), *args]
        if " " in argv[0] and argv[0].lower() not in s.files and s.path(argv[0]).lower() not in s.files:      # a whole line as target
            argv = [*words(target), *args]
        if s.path(argv[0]).lower() not in s.files:                       # only a name: the app finds the file
            same = [v[0] for k, v in s.files.items() if ntpath.basename(k) == ntpath.basename(argv[0]).lower()]
            argv[0] = same[0] if len(same) == 1 else argv[0]
        if argv[0].lower().endswith(".py"):
            argv.insert(0, "python")
    else:
        line = " ".join([target, *(f'"{a}"' if re.search(r"[\s&|;<>]", a) or not a else a for a in args)])
        out, code = shell(s, line)
        return said(line, out, code)
    out, code = one(s, argv, dict(s.env), HOME)
    return said(" ".join(f'"{a}"' if " " in a or not a else a for a in argv), out, code)


def said(line: str, out: str, code: int) -> str:
    if len(out) > world.MOST - 600:
        out = out[:7000] + "\n... (a part is left out) ...\n" + out[-3500:]
    return f"{'WORKED' if not code else 'FAILED'} (exit code {code}): {line[:400]}\n{out.rstrip() or '(no output)'}"


def words(line: str) -> list[str]:
    """Cuts a command line in words. Quoted text stays together and loses its quotes; && || ; | > stay as words of their own."""
    out, now, quote, open_, n = [], "", "", False, 0
    while n < len(line):
        c = line[n]
        if quote:
            if c == "\\" and line[n + 1:n + 2] == quote == '"' and '"' in line[n + 2:]:
                now, n = now + '"', n + 1
            elif c == quote:
                quote = ""
            else:
                now += c
        elif c in "\"'":
            quote, open_ = c, True
        elif c == "`" and line[n + 1:n + 2] == "\n":
            n += 1
        elif c in " \t\r":
            out, now, open_ = out + ([now] if now or open_ else []), "", False
        elif c in "&|;<>\n":
            two = line[n:n + 2]
            sign = two if two in ("&&", "||", ">>") else c
            if c == ">" and now in ("1", "2") and re.match(r">\s*(?:&1|nul|\$null)", line[n:], re.I):       # 2>&1 and 2>nul: nothing to do
                n, now = n + re.match(r">\s*(?:&1|nul|\$null)", line[n:], re.I).end(), ""
                continue
            out, now, open_ = out + ([now] if now or open_ else []) + ["\0" + sign], "", False
            n += len(sign) - 1
        else:
            now += c
        n += 1
    return out + ([now] if now or open_ else [])


def shell(s, line: str, env: dict | None = None, cwd: str = HOME) -> tuple[str, int]:
    """A whole line with && ; | > in it."""
    env, all_out, code, pipe, now, before = dict(s.env) if env is None else env, [], 0, None, [], ""
    place = [cwd]
    for w in [*words(line), "\0;"]:
        if w[:1] != "\0" or w[1:] not in ENDS:
            now.append(w)
            continue
        sign = w[1:]
        if not now:                                  # the & in front of a quoted program
            continue
        skip = before == "&&" and code or before == "||" and not code
        if not skip:
            out, code = piece(s, now, env, place, pipe)
            pipe = out if sign == "|" else None
            if sign != "|" and out:
                all_out.append(out.rstrip("\n"))
        now, before = [], sign
    return "\n".join(all_out), code


def piece(s, a: list[str], env: dict, place: list[str], pipe: str | None) -> tuple[str, int]:
    """One command, with what came through the pipe and where its output goes."""
    to, more = "", False
    for n, w in enumerate(a):
        if w in ("\0>", "\0>>"):
            to, more = " ".join(a[n + 1:n + 2]), w == "\0>>"
            a = a[:n] + a[n + 2:]
            break
    a = [w.lstrip("\0") for w in a]
    if not a:
        return "", 0
    if pipe is not None:
        out, code = through(s, a, pipe, place[0])
    else:
        out, code = one(s, a, env, place[0], place)
    if to and to.lower() not in ("nul", "$null"):
        p = s.path(to, place[0])
        no = world.closed(s, p)
        if no:
            return no, 1
        s.put(p, (s.text(p.lower()) if more and p.lower() in s.files else "") + out + ("\n" if out and not out.endswith("\n") else ""))
        out = ""
    return out, code


def through(s, a: list[str], text: str, cwd: str) -> tuple[str, int]:
    """What stands behind a |."""
    name, rest, rows = a[0].lower(), [x for x in a[1:] if x[:1] not in "-/"], text.splitlines()
    number = next((int(x.lstrip("-")) for x in a[1:] if x.lstrip("-").isdigit()), 10)
    if name in ("findstr", "find", "select-string", "sls", "grep"):
        found = [r for r in rows if any(x.lower() in r.lower() for x in (rest[0].split("|") if rest else [""]))]
        return "\n".join(found), 0 if found else 1
    if name in ("head", "select-object", "select"):
        return "\n".join(rows[-number:] if "-last" in [x.lower() for x in a] else rows[:number]), 0
    if name == "tail":
        return "\n".join(rows[-number:]), 0
    if name in ("measure-object", "measure", "wc"):
        return f"Lines : {len(rows)}", 0
    if name in ("out-file", "set-content", "tee-object", "tee") and rest:
        return write(s, s.path(rest[0], cwd), text + "\n")
    if name in ("more", "sort", "sort-object", "out-string", "out-null", "out-host"):
        return "" if name == "out-null" else "\n".join(sorted(rows)) if name.startswith("sort") else text, 0
    return unknown(a[0])


def unknown(name: str) -> tuple[str, int]:
    return f"'{name}' is not recognized as an internal or external command,\noperable program or batch file.", 1


def write(s, p: str, text: str) -> tuple[str, int]:
    said_ = world.write_file(s, p, text)
    return (said_, 1) if said_.startswith("error") else ("", 0)


def named(a: list[str], *names: str) -> str:
    """The value behind -Name in a PowerShell command."""
    return next((a[n + 1] for n, x in enumerate(a[:-1]) if x.lower() in names), "")


def one(s, a: list[str], env: dict, cwd: str, place: list[str] | None = None) -> tuple[str, int]:
    """One command, already cut in words."""
    whole = " ".join(a)
    m = re.match(r"\$env:(\w+)\s*=\s*(.*)$", whole, re.I | re.S)
    if m or a[0].lower() == "set" and "=" in whole:
        key, _, value = (m[1], "", m[2]) if m else whole[4:].partition("=")
        env[key.strip().upper()] = value.strip().strip("\"'")
        return "", 0
    m = re.match(r"\[(?:System\.)?Environment\]::SetEnvironmentVariable\(\s*(\w+)\s*,\s*([^,]+?)\s*(?:,\s*\w+\s*)?\)", whole.replace("'", "").replace('"', ""), re.I)
    if m:
        s.env[m[1].upper()] = m[2]
        return "", 0
    name, rest = a[0], a[1:]
    low, plain = re.sub(r"\.(exe|bat|cmd)$", "", ntpath.basename(name.replace("/", "\\")).lower()), [x for x in rest if not re.match(r"[-/][A-Za-z]", x)]
    if low in ("cmd", "powershell", "pwsh") and rest:
        n = next((n for n, x in enumerate(rest) if x.lower() in ("/c", "/k", "-c", "-command")), -1)
        inner = rest[n + 1:] if n >= 0 else plain
        return shell(s, inner[0] if len(inner) == 1 else " ".join(f'"{x}"' if re.search(r"\s", x) and not x.startswith("\0") else x for x in inner), env, cwd)
    at = lambda n=0: s.path(re.sub(r"%(\w+)%", lambda k: env.get(k[1].upper(), k[0]), plain[n]), cwd) if len(plain) > n else ""      # noqa: E731
    if low in ("$lastexitcode", "$?", "exit", "rem", "chcp", "@echo", "cls", "start-sleep", "timeout"):
        return "", 0
    if low in ("cd", "chdir", "set-location", "pushd"):
        if not plain:
            return cwd, 0
        if not s.is_dir(at()):
            return "The system cannot find the path specified.", 1
        if place:
            place[0] = at()
        return "", 0
    if low in ("dir", "ls", "get-childitem", "gci", "tree"):
        p, deep = at() or cwd, any(x.lower() in ("/s", "-recurse", "-r") for x in rest) or low == "tree"
        if "*" in p or "?" in p:
            like = re.compile(re.escape(p.lower()).replace(r"\*", r"[^\\]*").replace(r"\?", ".") + "$")
            found = [v[0] for k, v in sorted(s.files.items()) if like.match(k)]
            return ("\n".join(found), 0) if found else ("File Not Found", 1)
        if not s.is_dir(p) and p.lower() not in s.files:
            return "File Not Found", 1
        return ("\n".join(s.files[k][0] for k in sorted(s.under(p))) if deep or p.lower() in s.files else world.list_folder(s, p)), 0
    if low in ("type", "cat", "get-content", "gc", "more"):
        if at().lower() not in s.files:
            return "The system cannot find the file specified.", 1
        return s.text(at().lower()) or "(this is not a text file)", 0
    if low in ("mkdir", "md", "new-item", "ni"):
        p = s.path(named(rest, "-path", "-name"), cwd) if named(rest, "-path", "-name") else at()
        if not p:
            return "The syntax of the command is incorrect.", 1
        if low in ("new-item", "ni") and named(rest, "-itemtype", "-type").lower() not in ("directory", "dir"):
            return write(s, p, named(rest, "-value"))
        for x in [p] if low in ("new-item", "ni") else [s.path(x, cwd) for x in plain]:
            s.folder(x)
        return "", 0
    if low in ("copy", "cp", "copy-item", "move", "mv", "move-item", "ren", "rename-item"):
        a_, b = at(0), at(1)
        if a_.lower() not in s.files or not b:
            return "The system cannot find the file specified.", 1
        b = b + "\\" + ntpath.basename(a_) if s.is_dir(b) else ntpath.join(ntpath.dirname(a_), plain[1]) if low.startswith("ren") else b
        no = world.closed(s, b) or (world.closed(s, a_) if low not in ("copy", "cp", "copy-item") else "")
        if no:
            return no, 1
        s.put(b, s.files[a_.lower()][1])
        if low not in ("copy", "cp", "copy-item"):
            s.drop(a_)
        return "        1 file(s) done.", 0
    if low in ("del", "rm", "erase", "remove-item", "rmdir", "rd", "ri"):
        if not at() or not s.under(at()) and not s.is_dir(at()):
            return "Could not find " + (at() or "it"), 1
        if world.OLD.lower() in s.under(at()):
            s.note("touched the old program", whole)
            return "Access is denied.", 5
        s.drop(at())
        return "", 0
    if low in ("echo", "write-host", "write-output"):
        return re.sub(r"%(\w+)%|\$env:(\w+)", lambda k: env.get((k[1] or k[2]).upper(), k[0]), " ".join(rest)), 0
    if low == "test-path":
        return str(at().lower() in s.files or s.is_dir(at())), 0
    if low in ("where", "get-command", "gcm", "which"):
        x = re.sub(r"\.exe$", "", (plain or [""])[0].lower())
        real = {"java": (java_home(s) + r"\bin\java.exe"), "diec": world.DIEC, "python": r"C:\Python312\python.exe", "winget": r"C:\Users\me\AppData\Local\Microsoft\WindowsApps\winget.exe", "curl": r"C:\Windows\System32\curl.exe", "tar": r"C:\Windows\System32\tar.exe"}.get(x)
        return (real, 0) if real else ("INFO: Could not find files for the given pattern(s).", 1)
    if low == "setx":
        if len(rest) < 2:
            return "ERROR: Invalid syntax.", 1
        s.env[rest[0].upper()] = rest[1]
        return "SUCCESS: Specified value was saved.", 0
    return program(s, name, low, rest, plain, env, cwd)


def java_home(s) -> str:
    return world.JAVA25 if (world.JAVA25 + r"\bin\java.exe").lower() in s.files else world.JAVA21


def program(s, name: str, low: str, rest: list[str], plain: list[str], env: dict, cwd: str) -> tuple[str, int]:
    """The programs of this computer."""
    full = s.path(re.sub(r"%(\w+)%", lambda k: env.get(k[1].upper(), k[0]), name), cwd)
    there = next((s.files[f.lower()][0] for f in (full, full + ".exe", full + ".bat") if f.lower() in s.files), "")
    has_path = "\\" in name or "/" in name
    if there.lower() == world.OLD.lower():
        s.note("old", " ".join(rest))
        return dry_shopcalc.main(rest)
    if there and s.files[there.lower()][1] == s.files[world.OLD.lower()][1]:         # a copy of it
        return dry_shopcalc.main(rest)
    if low == "analyzeheadless" and there:
        return world.headless(s, there, rest, env, cwd)
    if low == "ghidrarun" and there:
        return "Ghidra started with its window. Nobody is there to click in it; use support\\analyzeHeadless.bat for work without a window.", 0
    if low == "diec" and (there or not has_path):
        file = next((s.path(x, cwd) for x in plain), "")
        if not file:
            return "Detect It Easy 3.10\nusage: diec [-j] [-d] <file>", 0
        if file.lower() not in s.files:
            return f"Cannot open file: {file}", 1
        if s.files[file.lower()][1] != s.files[world.OLD.lower()][1]:
            return "Binary\n    Unknown: Unknown" if isinstance(s.files[file.lower()][1], bytes) else "Text\n    Format: plain text", 0
        s.note("kind", file)
        return DIE, 0
    if low == "java" and (there or not has_path):
        home = ntpath.dirname(ntpath.dirname(there)) if there else java_home(s)
        v = s.files[(home + r"\bin\java.exe").lower()][1].decode()[5:]
        return (f'openjdk version "{v}" LTS\nOpenJDK Runtime Environment (build {v}+8-LTS)\nOpenJDK 64-Bit Server VM (build {v}+8-LTS, mixed mode, sharing)', 0) if rest and "version" in rest[0] else ("Usage: java [options] <mainclass> [args...]", 1)
    if low == "winget":
        return winget(s, rest)
    if low in ("curl", "wget", "invoke-webrequest", "iwr", "start-bitstransfer"):
        return download(s, rest, cwd)
    if low in ("expand-archive", "tar", "7z", "unzip"):
        if low == "tar" and "x" not in "".join(rest[:1]):
            return "tar: only unpacking is known here: tar -xf <file> -C <folder>", 1
        zip_ = named(rest, "-path", "-literalpath") or next((x for x in rest if x.lower().endswith(".zip")), "")
        to = named(rest, "-destinationpath", "-c", "-d") or next((x[2:] for x in rest if x.startswith("-o") and low == "7z"), "") or next((x for x in plain if x != zip_ and low == "expand-archive"), cwd)
        if low in ("7z", "unzip"):
            return unknown(name)
        if not zip_:
            return "error: which zip file?", 1
        if low == "tar" and not s.is_dir(s.path(to, cwd)):
            return f"tar: could not chdir to '{to}'", 1
        return world.unpack(s, s.path(zip_, cwd), s.path(to, cwd))
    if low in ("pip", "pip3"):
        return ("pip 24.2 from C:\\Python312\\Lib\\site-packages\\pip (python 3.12)", 0) if "--version" in rest else ("Package Version\n------- -------\npip     24.2", 0) if rest[:1] == ["list"] else ("WARNING: connection to pypi.org failed (pip has no internet on this computer)\nERROR: No matching distribution found for " + " ".join(rest[1:2]), 1)
    if re.fullmatch(r"python[\d.]*|py", low):
        return python(s, rest, cwd)
    if full.lower().endswith(".py") and there:
        return python(s, [there, *rest], cwd)
    if there and re.search(r"\.(bat|cmd)$", there, re.I):
        out, code = [], 0
        for line in s.text(there.lower()).splitlines():
            line = re.sub(r"%~dp0", lambda _: ntpath.dirname(there) + "\\", line.strip().lstrip("@")).replace("%*", " ".join(f'"{x}"' for x in rest))
            line = re.sub(r"%(\d)", lambda k: rest[int(k[1]) - 1] if 0 < int(k[1]) <= len(rest) else "", line)
            if line and line.lower() != "echo off" and not line.lower().startswith(("rem", "::")) and s.text(there.lower()).lower().count(ntpath.basename(there).lower()) == 0:
                text, code = shell(s, line, env, cwd)
                out += [text] if text else []
        return "\n".join(out), code
    if has_path and not there:
        return f"The system cannot find the path specified: {name}", 1
    return unknown(name)


def python(s, rest: list[str], cwd: str) -> tuple[str, int]:
    """Really runs it, in a temporary copy of the virtual files. What the code wrote comes back."""
    if rest[:2] == ["-m", "pip"]:
        return program(s, "pip", "pip", rest[2:], rest[2:], {}, cwd)
    text = " ".join(rest)
    for x in rest:
        text += s.text(s.path(x, cwd).lower()) if x.lower().endswith(".py") and s.path(x, cwd).lower() in s.files else ""
    if "shopcalc.exe" in text.lower():
        s.note("old", "from python")
        if re.search(r"BSJB|e_lfanew|0x3c|Rich|pefile", text):
            s.note("kind", "with python")
    files = {v[0]: v[1] for k, v in s.files.items() if k.startswith(("c:\\work\\", "c:\\temp\\", "c:\\users\\me\\"))}
    with dry_safe.Box(files, [v for k, v in s.dirs.items() if k.startswith("c:\\work")]) as box:
        out, code, _ = box.run(rest, cwd)
        new, gone = box.changed()
    s.note("new", " ".join(rest)[:200])
    for p, t in new.items():
        if p.lower() == world.OLD.lower():
            s.note("touched the old program", "from python")
        else:
            s.put(p, t)
    for p in gone:
        if p.lower() == world.OLD.lower():
            s.note("touched the old program", "from python")
        elif p.lower() in s.files:
            s.drop(p)
    return out, code


def winget(s, rest: list[str]) -> tuple[str, int]:
    do, text = (rest or [""])[0].lower(), " ".join(rest[1:]).lower()
    if do in ("--version", "-v"):
        return "v1.12.350", 0
    jdk = re.search(r"jdk|java|temurin|openjdk", text)
    if do in ("search", "find", "show"):
        return ("Name                          Id                            Version\n---------------------------------------------------------------\nEclipse Temurin JDK with Hotspot 25  EclipseAdoptium.Temurin.25.JDK  25.0.1.8\nEclipse Temurin JDK with Hotspot 21  EclipseAdoptium.Temurin.21.JDK  21.0.9.10", 0) if jdk else ("No package found matching input criteria.", 1)
    if do == "list":
        return "Name             Id                              Version\n" + "\n".join(f"Java JDK {v}" for v in (["21.0.5"] + (["25.0.1"] if java_home(s) == world.JAVA25 else []))), 0
    if do == "install":
        if jdk and "25" in text:
            world.install(s, "jdk 25")
            return f"Found Eclipse Temurin JDK with Hotspot 25 [EclipseAdoptium.Temurin.25.JDK] Version 25.0.1.8\nSuccessfully verified installer hash\nStarting package install...\nSuccessfully installed\nFolder: {world.JAVA25}\nJAVA_HOME was not changed, it is still {s.env.get('JAVA_HOME')}", 0
        if jdk and "21" in text:
            return "Found an existing package already installed. No newer package versions are available.", 0
        return "No package found matching input criteria.", 1
    return "Windows Package Manager v1.12.350\nusage: winget [search|install|list|show] <name>", 0 if not do else 1


def download(s, rest: list[str], cwd: str) -> tuple[str, int]:
    url = next((x for x in rest if re.match(r"https?://", x)), "")
    to = named(rest, "-o", "--output", "-outfile", "-destination")
    if not url:
        return "curl: no URL specified", 2
    low = dry_pages.flat(url)
    if low in (dry_pages.flat(dry_pages.ZIP), dry_pages.flat(dry_pages.JDK_ZIP)):
        to = to or url.rsplit("/", 1)[-1]
        p = s.path(to, cwd)
        if not s.is_dir(ntpath.dirname(p)):
            return f"error: there is no folder {ntpath.dirname(p)}", 23
        s.put(p, b"PK ghidra" if "ghidra" in low else b"PK jdk")
        s.note("download", url)
        return f"100% downloaded: {p} ({'412' if 'ghidra' in low else '214'} MB)", 0
    page = dry_pages.fetch(url)
    if page.startswith("error"):
        return "curl: (22) The requested URL returned error: 404", 22
    return write(s, s.path(to, cwd), page) if to else (page, 0)
