"""Reads one JavaScript or TypeScript file with simple patterns: good for finding your way, not a full parser."""
from __future__ import annotations

import re

_WORDS = {"if", "for", "while", "switch", "catch", "function", "return", "typeof", "await", "new", "super", "import",
          "constructor", "async", "of", "in", "do", "else", "throw", "delete", "void", "yield", "case"}
_DEFS = [(re.compile(r"\bfunction\s*\*?\s*([A-Za-z_$][\w$]*)\s*(?:<[^>(]*>)?\("), "function"),
         (re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=;\n]+)?=\s*(?:async\s+)?function\b[^(]*\("), "function"),
         (re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=;\n]+)?=\s*(?:async\s*)?(?=(?:\([^()]*(?:\([^()]*\)[^()]*)*\)"
                     r"\s*(?::[^=;\n{]+)?|[A-Za-z_$][\w$]*)\s*=>)"), "arrow"),
         (re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)"), "class")]
_METHOD = re.compile(r"^[ \t]+(?:(?:async|static|get|set|public|private|protected)\s+)*\*?([A-Za-z_$#][\w$]*)\s*\(", re.M)
_CALL = re.compile(r"(?<![\w$.])([A-Za-z_$][\w$]*(?:\s*\??\.\s*[A-Za-z_$#][\w$]*)*)\s*\(")
_NAME = re.compile(r"(?<![\w$.])([A-Za-z_$][\w$]*)(?!\s*[(\w$:=])")
_IMPORT = re.compile(r"\bimport\s+(?:type\s+)?(?:([\w$]+)\s*,?\s*)?(?:\{([^}]*)\}|\*\s*as\s+([\w$]+))?\s*from\s*[\"']([^\"']+)")


def blank(text: str) -> tuple[str, list]:
    """The same text with comments and quoted text emptied (same length), and the quoted texts with their places."""
    out, strings, i, n, holes = list(text), [], 0, len(text), []

    def wipe(a: int, b: int) -> None:
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    def template(start: int) -> int:
        j = start
        while j < n and text[j] != "`":
            if text[j] == "\\":
                j += 1
            elif text.startswith("${", j):
                wipe(start, j)
                strings.append([text[start:j], start])
                holes.append(0)
                return j + 2
            j += 1
        wipe(start, j)
        strings.append([text[start:j], start])
        return j + 1

    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            wipe(i, j)
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            wipe(i, j)
            i = j
        elif ch in "\"'":
            j = i + 1
            while j < n and text[j] not in (ch, "\n"):
                j += 2 if text[j] == "\\" else 1
            strings.append([text[i + 1:j], i + 1])
            wipe(i + 1, j)
            i = j + 1
        elif ch == "`":
            i = template(i + 1)
        elif ch == "/" and re.search(r"(?:^|[(,=:\[!&|?{};\n]|\breturn)\s*$", text[max(0, i - 20):i]):
            j, group = i + 1, False                       # a /pattern/
            while j < n and text[j] != "\n" and (group or text[j] != "/"):
                group = text[j] == "[" or (group and text[j] != "]")
                j += 2 if text[j] == "\\" else 1
            wipe(i + 1, j)
            i = j + 1
        elif holes and ch in "{}":
            if ch == "{":
                holes[-1] += 1
                i += 1
            elif holes[-1]:
                holes[-1] -= 1
                i += 1
            else:
                holes.pop()
                i = template(i + 1)
        else:
            i += 1
    return "".join(out), strings


def _close(code: str, at: int, pair: str = "{}") -> int:
    """Where the bracket opened at *at* closes."""
    depth = 0
    for k in range(at, len(code)):
        if code[k] == pair[0]:
            depth += 1
        elif code[k] == pair[1]:
            depth -= 1
            if not depth:
                return k
    return len(code) - 1


def _body(code: str, at: int, kind: str) -> tuple[int, str]:
    """(where the function ends, its arguments). *at* is just past the name or opening bracket."""
    args = ""
    if kind == "arrow":
        arrow = code.find("=>", at)
        args, at = code[at:arrow].strip().strip("()"), arrow + 2
        k = at
        while k < len(code) and code[k] in " \t\r\n":
            k += 1
        if code[k:k + 1] != "{":                # a one-expression arrow: up to ; or a line end outside brackets
            depth = 0
            while k < len(code):
                depth += (code[k] in "([{") - (code[k] in ")]}")
                if depth < 0 or (depth == 0 and code[k] == ";"):
                    break
                k += 1
            return k, args
        return _close(code, k), args
    if kind == "function":
        stop = _close(code, at - 1, "()")
        args, at = code[at:stop], stop + 1
    brace = code.find("{", at)
    return (_close(code, brace) if brace >= 0 else at), args


def parse(text: str) -> dict:
    code, strings = blank(text)
    starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(pos: int) -> int:
        lo, hi = 0, len(starts)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if starts[mid] <= pos else (lo, mid)
        return lo + 1

    found = {}
    for pattern, kind in _DEFS:
        for m in pattern.finditer(code):
            end, args = _body(code, m.end(), kind)
            found.setdefault(m.start(1), [m[1], "class" if kind == "class" else "function", end, args])
    classes = [(a, f[2]) for a, f in found.items() if f[1] == "class"]
    for m in _METHOD.finditer(code):
        stop = _close(code, m.end() - 1, "()")
        if m[1] not in _WORDS - {"constructor"} and re.match(r"\s*(?::[^{;=]+)?\{", code[stop + 1:stop + 80]) \
                and any(a < m.start() < b for a, b in classes) and m.start(1) not in found:
            end, args = _body(code, m.end(), "function")
            found[m.start(1)] = [m[1], "function", end, args]
    defs, spans = [], []
    for at in sorted(found):
        name, kind, end, args = found[at]
        parent = next((s for s in reversed(spans) if s[0] < at < s[1]), None)
        q = f"{parent[2]}.{name}" if parent else name
        args = " ".join(args.split())
        before = text[:at].rstrip().rsplit("\n", 2)
        note = before[-2].strip() if len(before) > 1 else ""
        defs.append({"q": q, "name": name, "kind": kind, "line": line(at), "end": line(end), "args": args[:120],
                     "doc": note[2:].strip()[:140] if note.startswith("//") else "",
                     "params": re.findall(r"[A-Za-z_$][\w$]*", args), "locals": [],
                     "in_class": bool(parent) and parent[3] == "class"})
        spans.append((at, end, q, kind))

    def inside(pos: int) -> str:
        return next((s[2] for s in reversed(spans) if s[0] < pos <= s[1] and s[3] != "class"), "")

    imports = {}
    for m in _IMPORT.finditer(text):
        if m[1]:
            imports[m[1]] = [m[4], "default"]
        if m[3]:
            imports[m[3]] = [m[4], ""]
        for part in (m[2] or "").split(","):
            bits = part.split()
            if bits and bits[0] != "type":
                imports[bits[-1]] = [m[4], bits[0]]
    names = {d["name"] for d in defs} | set(imports)
    uses = [[inside(m.start()), "call", re.sub(r"[\s?]", "", m[1]), line(m.start()), []] for m in _CALL.finditer(code)
            if m[1] not in _WORDS and m.start(1) not in found]
    skip = [m.span() for m in re.finditer(r"\bimport\b[^;\n]*(?:\{[^}]*\})?[^;\n]*", code)]
    uses += [[inside(m.start()), "ref", m[1], line(m.start()), []] for m in _NAME.finditer(code)
             if m[1] in names and m.start(1) not in found and not any(a <= m.start() < b for a, b in skip)]
    urls = [[s.split("?")[0], inside(at), line(at)] for s, at in strings if re.match(r"/[a-zA-Z][\w\-/.]*(\?|$)", s)]
    words = []
    for s, at in strings:
        if re.fullmatch(r"[A-Za-z_][\w-]{2,38}", s):
            before, after = code[max(0, at - 12):at - 1].rstrip(), code[at + len(s) + 1:at + len(s) + 8].lstrip()
            words.append([s, inside(at), line(at), before.endswith(("==", "!=", "case")) or after.startswith(("==", "!="))])
    first = text.lstrip().split("\n", 1)[0]
    return {"lang": "js", "doc": first[2:].strip()[:160] if first.startswith("//") else "", "defs": defs, "uses": uses,
            "imports": imports, "types": {}, "routes": [], "urls": urls, "gets": {}, "words": words}
