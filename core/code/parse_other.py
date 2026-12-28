"""Reads C, C++, C#, Java, Kotlin, Go, Rust, Swift, PHP, Lua, Ruby, PowerShell and shell well enough to find one's way: functions and classes with their first and last line, what stands inside of what, and who calls whom by name.
No real parser: strings and comments are blanked first, then braces (or "end") are counted. What Ghidra gives out (C) and the source of games (C#, Lua) are the reason (better coding tools for any project, 12-27)."""
from __future__ import annotations

import re

BRACES = {".c", ".cpp", ".cc", ".h", ".hpp", ".cs", ".java", ".kt", ".go", ".rs", ".swift", ".php", ".ps1", ".sh"}
ENDS = {".lua", ".rb"}
WORDS = set("if else for while do switch case catch return sizeof new throw using lock fixed foreach when match loop unsafe defer select go func fn function elseif until then try finally with assert typeof nameof default await yield delete static_cast reinterpret_cast const_cast dynamic_cast __except and or not end local in is as class struct enum interface namespace require include print echo isset empty array list unset elsif unless begin rescue ensure super self this base".split())
CLASS = re.compile(r"\b(?:class|struct|interface|enum|union|trait|impl|namespace|record|object|protocol|extension|module|mod)\s+(?:class\s+)?(?:<[^>]*>\s*)?([A-Za-z_][\w:.]*)")
HEAD = {
    "go": re.compile(r"\bfunc\s+(?:\(\s*\w*\s*\*?\s*(?P<of>\w+)[^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\((?P<args>[^)]*)"),
    "word": re.compile(r"\b(?:fn|fun|func|function|def)\s+(?:<[^>]*>\s*)?(?:&\s*)?(?P<name>[A-Za-z_][\w.:\-?!]*)\s*(?:<[^>]*>)?\s*(?:\((?P<args>[^)]*))?"),
    "c": re.compile(r"(?P<name>~?[A-Za-z_]\w*(?:(?:::|\.)~?\w+)*)\s*(?:<[^<>;(){}]*>)?\s*\((?P<args>[^;{}]*)\)\s*(?:const|noexcept|override|final|throws\s+[\w.,\s]+|where\s[^{;]+|:\s*[^{;]+|->\s*[^{;]+|\s)*$", re.S),
}
KIND = {".go": "go", ".rs": "word", ".kt": "word", ".swift": "word", ".php": "word", ".ps1": "word", ".sh": "word", ".lua": "word", ".rb": "word"}
CALL = re.compile(r"(?<![\w.$>:])(?:\$?(?P<of>[A-Za-z_]\w*)\s*(?:\.|->|::|:)\s*)?(?P<name>[A-Za-z_]\w*)\s*(?:<[\w,\s]*>)?\(")
MOST_USES = 6000


def blank(text: str, kind: str) -> str:
    """The same length, comments and strings empty: braces in them do not count."""
    marks = [r"/\*.*?\*/", r"//[^\n]*"] if kind in BRACES and kind not in (".ps1", ".sh") else []
    marks += [r"^[ \t]*#(?:\\\n|[^\n])*"] if kind in (".c", ".cpp", ".cc", ".h", ".hpp", ".cs") else []      # #include, #define
    marks += {".php": [r"<\?(?:php|=)?|\?>", r"#(?!\[)[^\n]*"], ".ps1": [r"<#.*?#>", r"#[^\n]*"], ".sh": [r"(?<![\w$&{])#[^\n]*"], ".rb": [r"^=begin.*?^=end", r"#(?!\{)[^\n]*"], ".lua": [r"--\[(=*)\[.*?\]\1\]", r"--[^\n]*"]}.get(kind, [])
    words = [r'@?\$?"""(?:.*?)"""', r'@"(?:[^"]|"")*"', r'"(?:\\.|[^"\\\n])*"', r"'(?:\\.|[^'\\\n]){0,12}'" if kind in (".c", ".cpp", ".cc", ".h", ".hpp", ".cs", ".java", ".kt", ".go", ".rs", ".swift") else r"'(?:\\.|[^'\\\n])*'"]
    if kind == ".go":
        words.append(r"`[^`]*`")
    return re.sub("|".join(marks + words), lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=re.S | re.M)


def _doc(rows: list[str], line: int) -> str:
    """The comment right above it, its first line with words."""
    out = []
    for n in range(line - 2, max(-1, line - 14), -1):
        s = rows[n].strip()
        if not s.startswith(("//", "/*", "*", "#", "--")) or s.startswith(("#include", "#define", "#if", "#end")):
            if s.startswith(("[", "@")) or s.endswith("*/"):
                continue
            break
        out.append(re.sub(r"<[^>]+>", "", s.strip("/*#- \t")).strip())
    return next((x for x in reversed(out) if x), "")[:140]


def _names(args: str, kind: str = "") -> list[str]:
    out = []
    for a in re.split(r",(?![^<(\[]*[>)\]])", args or ""):
        a = a.split("=")[0].strip()
        m = re.match(r"(\w+)(?:\s|$)", a) if kind == ".go" else re.match(r"(?:mut\s+)?\$?(\w+)\s*:", a) or re.search(r"\$?(\w+)\s*(?:\[\s*\w*\s*\])?$", a)
        if m and m[1] not in ("void", "self"):
            out.append(m[1])
    return out[:20]


def _head(kind: str, before: str):
    """What the text in front of a "{" begins: ("class" | "function", name, args, class it belongs to) or None."""
    before = before.strip()
    if not before:
        return None
    style = KIND.get(kind, "c")
    m = HEAD[style].search(before)
    if style == "c":
        if m and m["name"] in WORDS:
            return None
        if m and not re.search(r"(?:^|[^=!<>])=[^=>]|\breturn\b|=>", before[:m.start()]) and not CLASS.search(before[:m.start()].rsplit("\n", 1)[-1]):
            name = m["name"].replace("::", ".")
            of, _, last = name.rpartition(".")
            return "function", last, m["args"], of
        if (c := CLASS.search(before)):
            return "class", c[1].replace("::", "."), "", ""
        prop = re.search(r"\b([A-Z]\w*)\s*$", before) if kind == ".cs" and re.search(r"\b(?:public|private|protected|internal|static)\b", before) else None
        return ("function", prop[1], "", "") if prop else None
    if m:
        name, of = m["name"].replace(":", ".").replace("..", "."), (m.groupdict().get("of") or "")
        inner, _, last = name.rpartition(".")
        return "function", last, m["args"] or "", of or inner
    if kind == ".sh" and (s := re.search(r"([A-Za-z_]\w*)\s*\(\)\s*$", before)):
        return "function", s[1], "", ""
    if kind == ".go" and (t := re.search(r"\btype\s+(\w+)(?:\[[^\]]*\])?\s+(?:struct|interface)\s*$", before)):
        return "class", t[1], "", ""
    if (c := CLASS.search(before)):
        of = re.search(r"\bfor\s+([A-Za-z_]\w*)", before) if before.lstrip().startswith("impl") else None
        return "class", (of[1] if of else c[1]).replace("::", "."), "", ""
    return None


def _braces(kind: str, bare: str):
    """(place, kind, name, args, of, end place) of every block that has a name."""
    stack, last, round_ = [], 0, 0
    for m in re.finditer(r"[{};()]", bare):
        c = m[0]
        if c in "()":
            round_ = max(0, round_ + (1 if c == "(" else -1))
            continue
        if round_ and c == ";":
            continue
        if c == ";" and kind == ".cs" and "=>" in (part := bare[last:m.start()]):      # void Log(string s) => ...;
            if (got := _head(kind, part.split("=>")[0])) and got[0] == "function" and re.search(r"\w[\w<>\[\],?. ]*\s+\w+\s*(?:<[^>]*>)?\s*\(", part.split("=>")[0]):
                yield (last + len(part) - len(part.lstrip()), *got, m.start())
        if c == "{":
            got = None if round_ else _head(kind, bare[last:m.start()][-1500:])
            part = bare[last:m.start()]
            key = list(re.finditer(r"(?m)^[ \t]*(?:(?:pub|export|public|private|internal|open|override|async|unsafe|static|final|abstract|local|suspend|inline)\b[^\n]*?)?\b(?:func|fun|fn|function|type|class|struct|impl|trait|enum|interface|object)\b", part)) if KIND.get(kind) else []
            begin = last + (key[-1].start() + len(key[-1][0]) - len(key[-1][0].lstrip()) if key else len(part) - len(part.lstrip()))
            stack.append((begin, got, round_))
            round_ = 0
        elif c == "}" and stack:
            begin, got, round_ = stack.pop()
            if got:
                yield (begin, *got, m.start())
        last = m.end() if c != ")" else last
    for begin, got, _r in stack:                      # a file that is cut off
        if got:
            yield (begin, *got, len(bare))


def _words(kind: str, bare: str):
    """Lua and Ruby: blocks end with a word."""
    opens = re.compile(r"\b(function|do|then|repeat|until|end)\b" if kind == ".lua" else r"(?m)(?:^|[=(;]|\bdo\b)\s*\b(def|class|module|if|unless|while|until|case|begin|for)\b|\b(do)\b|(?:^|[\s;])(end)\b")
    stack = []
    for m in opens.finditer(bare):
        w = next(x for x in m.groups() if x)
        at = m.start(next(n for n, x in enumerate(m.groups(), 1) if x))
        if w in ("end", "until") and not (kind == ".rb" and w == "until"):
            if stack:
                begin, got = stack.pop()
                if got:
                    yield (begin, *got, m.end() - 1)
            continue
        line = bare[at:bare.find("\n", at) if "\n" in bare[at:] else len(bare)]
        got = None
        if w in ("function", "def"):
            h = HEAD["word"].match(line)
            if h and h["name"]:
                inner, _, last = h["name"].replace(":", ".").rpartition(".")
                got = ("function", last, h["args"] or "", "" if inner == "self" else inner)
            elif (named := re.search(r"([\w.]+)\s*=\s*$", bare[max(0, at - 120):at])):
                inner, _, last = named[1].rpartition(".")
                got = ("function", last, (re.search(r"\(([^)]*)", line) or [0, ""])[1], inner)
        elif w in ("class", "module") and (c := re.match(r"\w+\s+([A-Z]\w*)", line)):
            got = ("class", c[1], "", "")
        stack.append((at, got))
    for begin, got in stack:
        if got:
            yield (begin, *got, len(bare))


def parse(text: str, kind: str) -> dict:
    bare, rows = blank(text, kind), text.splitlines()
    starts = [0, *(m.end() for m in re.finditer("\n", text))]
    import bisect
    line = lambda at: bisect.bisect_right(starts, at)      # noqa: E731
    blocks = sorted((_braces if kind in BRACES else _words)(kind, bare), key=lambda b: (b[0], -b[5]))
    defs, open_ = [], []
    for at, what, name, args, of, end in blocks:
        while open_ and open_[-1][1] < at:
            open_.pop()
        inside = open_[-1][0]["q"] if open_ else ""
        q = ".".join(x for x in (inside, of, name) if x)
        d = {"q": q, "name": name.rsplit(".", 1)[-1], "kind": what, "line": line(at), "end": line(end), "args": " ".join(args.split())[:200], "doc": _doc(rows, line(at)), "params": _names(args, kind), "locals": [], "in_class": bool(of) or bool(open_ and open_[-1][0]["kind"] == "class")}
        defs.append(d)
        open_.append((d, end))
    uses, places = [], [(d["line"], d["end"], d["q"]) for d in defs if d["kind"] == "function"]
    for m in CALL.finditer(bare):
        if m["name"] in WORDS or len(uses) >= MOST_USES:
            continue
        n = line(m.start())
        scope = min((p for p in places if p[0] <= n <= p[1]), key=lambda p: p[1] - p[0], default=None)
        if any(d["name"] == m["name"] and d["line"] <= n <= d["line"] + 1 for d in defs):      # its own head
            continue
        uses.append((n, scope[2] if scope else "", f"{m['of']}.{m['name']}" if m["of"] else m["name"]))
    return {"lang": "other", "doc": _first(rows), "defs": defs, "calls": uses}


def _first(rows: list[str]) -> str:
    for r in rows[:12]:
        s = r.strip().strip("/*#-! \t")
        if r.strip().startswith(("//", "/*", "*", "#", "--")) and len(s) > 8 and not r.strip().startswith(("#include", "#!", "#define", "#if", "#pragma")):
            return s[:140]
    return ""
