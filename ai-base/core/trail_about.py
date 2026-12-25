"""What a lesson is about, whether it is worth proposing, and whether two of them go together. Plain code, no store, no model (core/trail_learn.py brings both)."""
from __future__ import annotations

import re

from . import alike, grounded, keeping

FILE = re.compile(r"(?<![\w.*{])((?:[A-Za-z]:)?(?:[\w.\-]+[\\/])*[\w\-][\w.\-]*\.(?:pyw?|jsx?|tsx?|css|html?|bat|ps1|cmd|sh|json|toml|db|sqlite3?|md|txt|ini|cfg|env|ya?ml|csv|tsv|xlsx?|xml|log|sql|gguf|exe|dll|pdf|docx?))(?![\w(])", re.I)
PROGRAMS = {"py", "python", "python3", "pip", "pip3", "uv", "pytest", "tox", "npm", "npx", "node", "yarn", "pnpm", "git", "docker", "cargo", "go", "dotnet", "powershell", "pwsh", "cmd", "java", "javac", "gradle", "mvn",
            "make", "cmake", "ruff", "mypy", "sqlite3", "ffmpeg", "winget", "choco", "conda", "poetry", "flask", "uvicorn", "tsc", "vite", "jest", "llama-server", "curl", "taskkill", "robocopy", "php", "ruby", "rustc", "gcc", "adb", "gh", "ollama"}
WORDS_TOO = {"make", "go", "node", "cmd", "java", "git", "docker", "python", "flask", "poetry", "powershell", "ruby", "curl"}      # also plain words of a sentence: alone they are no command
SUB = {"test", "run", "install", "build", "start", "add", "commit", "push", "pull", "checkout", "status", "stash", "compose", "up", "exec", "ci", "sync", "init", "restore", "publish", "discover", "list", "show", "log", "diff"}
NEXT = {"-m", "run", "install", "-s", "-t", "-p", "add", "compose", "-k", "-u", "--port"}
AGAINST = re.compile(r"(?:\bnot|\bnever|\bno|n't|\binstead of|\brather than|\bwithout|\bplain|\bavoid|\bbare)\s+(?:(?:use|run|call|with|by|plain|just|start|work with|the)\s+)*[`\"']?$", re.I)
FAILS = re.compile(r"^[`\"']?\s*(?:alone\s+|here\s+|there\s+)?(?:fails?\b|breaks?\b|does(?: not|n't)\b|is not\b|isn't\b|(?:can ?not|can't|won't)\b|finds? (?:no|nothing)\b|crash|hangs?\b|gives an? error|opens? the)", re.I)
APP_TOOLS = re.compile(r"\b(?:run_command|edit_file|write_file|read_file|search_files|find_files|web_fetch|web_search|query_database)\b")
START = re.compile(r"\b(?:from|in|inside|of)\s+(?:only\s+)?(?:the\s+)?((?:project(?:'s|s)?|root|top|main|parent|repo(?:sitory)?(?:'s)?)[\s-]*(?:folder|directory|dir|root)?|[\w\-.\\/]+[\\/]?\s+(?:folder|directory|dir))\b", re.I)
ENV = re.compile(r"\b(?:PATH|PYTHONPATH|PYTHONIOENCODING|PYTHONUTF8|NODE_ENV|[A-Z][A-Z0-9]+_[A-Z0-9_]+)\b")
QUOTES = re.compile(r"\bquot(?:es?|ing)\b|\bescap(?:e|es|ing)\b|\bhere-?(?:string|doc)\b", re.I)
SHELL = re.compile(r"\bpowershell\b|\bcmd\b|\bbash\b|\bconsole\b", re.I)
_SIGNS = {"semicolon": ";", ";": ";", "tab": "tab", "\\t": "tab", "pipe": "|", "|": "|", "comma": ",", ",": ","}


def base_name(path) -> str:
    return re.split(r"[\\/]", str(path).strip().strip("\"'`").rstrip("\\/"))[-1].lower()


def files_in(text) -> set[str]:
    return {base_name(m) for m in FILE.findall(str(text))}


# ---------- commands ----------
def tokens(command) -> list[str]:
    """The words of a command, without quotes and without the folder a program lies in."""
    out = []
    for w in re.findall(r"\"[^\"]*\"|'[^']*'|[^\s\"']+", str(command)):
        w = w.strip("\"'`").rstrip(",;")
        if w:
            program = re.search(r"\.(?:exe|cmd)$", w, re.I)
            out.append(re.sub(r"\.(?:exe|cmd)$", "", base_name(w)) if program or not out and re.search(r"[\\/]", w) else w.lower().replace("\\", "/").removeprefix("./"))
    return out


def pieces(command) -> list[list[str]]:
    """"cd x && py -m unittest" -> the single commands, without the way there."""
    rows = [tokens(x) for x in re.split(r"&&|\|\||[;|\n]", str(command))]
    rows = [r[1:] if r and r[0] in ("&", "call") else r for r in rows]
    return [r for r in rows if r and r[0] not in ("cd", "pushd", "set", "echo", "set-location")]


def program(word: str) -> str:
    return "python" if re.fullmatch(r"py|python[\d.]*", word) else word


def kin(command) -> set[str]:
    """What sort of command that is: {"tests"}, {"install"}, {"make_db.py"}, {"npm build"}: two commands with the same word are after the same thing."""
    out = set()
    for row in pieces(command):
        head, rest = row[0], row[1:]
        script = next((base_name(w) for w in row if re.search(r"\.(?:pyw?|js|ts|bat|ps1|sh)$", w)), "")
        if re.search(r"\b(?:unittest|pytest|jest|tox|vitest)\b|(?:^|[\s/])(?:run_)?tests?(?:_\w+)?(?:\.py|\.js|/|$|\s)", " ".join(row)):
            out.add("tests")
        elif "install" in rest or head in ("winget", "choco"):
            out.add("install")
        elif script:
            out.add(script)
        elif "-m" in rest and rest.index("-m") + 1 < len(rest):
            out.add(rest[rest.index("-m") + 1])
        elif re.fullmatch(r"[\w\-]{2,}", head):
            sub = next((w for w in rest if w in SUB and w != "run"), "")
            out.add(f"{program(head)} {sub}".strip())
    return out


def _unmarked(text: str, m) -> tuple[str, int]:
    """A command that stands in a sentence without marks: its words and where it ends."""
    word = m[0].strip("\"'(),:;").rstrip(".")
    head = re.sub(r"\.exe$", "", base_name(word))
    end = m.end()
    if not (head in PROGRAMS and (word == word.lower() or re.search(r"[\\/]", word))):
        return "", end
    row = [word]
    for w in re.finditer(r"\S+", text[m.end():]) if not re.search(r"[,.;:)]$", m[0]) else ():
        raw = w[0].strip("\"'()").rstrip(".,;:)")
        sub = raw.lower() in SUB and (row[-1] == row[0] and program(head) != "python" or row[-1] == "unittest")
        if not (raw.startswith("-") and len(raw) > 1 or re.search(r"[\\/=_]|\w\.\w", raw) or row[-1] in NEXT or sub):
            break
        row.append(raw)
        end = m.end() + w.end()
        if re.search(r"[,;:).]$", w[0]):
            break
    if len(row) == 1 and head in WORDS_TOO and not AGAINST.search(text[:m.start()]) and not FAILS.match(text[end:]):
        return "", m.end()
    return " ".join(row), end


def commands(text) -> tuple[list[str], list[str]]:
    """(the commands a lesson says to use, those it warns of)."""
    text, good, bad, at = str(text), [], [], 0
    for m in re.finditer(r"`([^`]+)`|\S+", text):
        if m.start() < at:
            continue
        if m[1] is None:
            said, end = _unmarked(text, m)
            if not said:
                continue
        else:
            said, end, row = m[1], m.end(), tokens(m[1])
            script = row and re.search(r"\.(?:bat|ps1|cmd|sh|exe|pyw?)$", row[0])
            if not row or not (row[0] in PROGRAMS or script and (len(row) > 1 or re.search(r"(?:run|start|use|with|call)\s+$", text[:m.start()], re.I))):
                continue
        at = end
        (bad if AGAINST.search(text[:m.start()]) or FAILS.match(text[end:]) else good).append(said)
    return list(dict.fromkeys(good)), [b for b in dict.fromkeys(bad) if b not in good]


def followed(text: str, command: str):
    """Does this command do what the lesson says? None = the lesson names no command for it, so nobody can tell."""
    good, bad = commands(text)
    have = {w for p in pieces(command) for w in p} | set(tokens(command))
    if any(set(tokens(c)) <= have for c in good):
        return True
    if kin(command) & {k for c in good for k in kin(c)} or any(set(tokens(c)) <= have for c in bad):
        return False
    return None


# ---------- the settled things in a lesson ----------
def values(text) -> dict:
    """{"separator": {";"}, "decimal": {","}}. Two lessons about the same file that differ in one of them can not both be true."""
    low, out = str(text).lower(), {}
    dec = re.search(r"decimal[\s-]*(comma|point|dot|period)|(comma|point|dot)s?\s+(?:as|for)\s+(?:the\s+)?decimal|decimals?\s+(?:with|use|are written with)\s+(?:a\s+)?(comma|point|dot)", low)
    if dec:
        out["decimal"] = {"," if "comma" in dec[0] else "."}
    rest = low.replace(dec[0], " ") if dec else low
    if re.search(r"separat|delimit|\bsplit|\bcolumns?\b|\bfields?\b|\bcsv\b|\btsv\b|\buses\b", rest):
        rest = re.sub(r"\b(?:not|no|never|instead of)\s+(?:an?\s+|by\s+|with\s+)*(?:(?:semicolon|tab|comma|pipe)s?\b|[`'\"]?[;,|][`'\"]?)", " ", rest)
        found = re.findall(r"\b(semicolon|tab|comma|pipe)s?\b|[`'\"(](;|,|\||\\t)[`'\")]|\s(;|\|)(?=\s|$|,)", rest)
        signs = {_SIGNS[x] for f in found for x in f if x}
        if signs:
            out["separator"] = signs
    code = re.findall(r"utf-?8-sig|utf-?16(?:-?[lb]e)?|utf-?8|cp-?\d{3,4}|windows-\d{4}|latin-?1|iso-8859-\d+|\bansi\b|\bbom\b", low)
    code = {{"bom": "utf-8-sig", "ansi": "cp1252", "windows-1252": "cp1252", "utf8": "utf-8", "utf8-sig": "utf-8-sig"}.get(c, c) for c in code if not re.search(r"(?:not|instead of|no|without)\s+(?:a\s+)?" + re.escape(c), low)}
    if code:
        out["encoding"] = {"utf-8-sig"} if "utf-8-sig" in code else code
    dates = {d.replace("%", "") for d in re.findall(r"\b(?:dd|mm|yyyy|yy)[./-](?:dd|mm)[./-](?:yyyy|yy|dd)\b|%[dmy][./-]%[dmy][./-]%[dmy]", low)} | {w for w in ("day first", "month first") if w in low.replace("-", " ")}
    if dates:
        out["date"] = dates
    for name, find in (("port", r"\bport\s+(\d{2,5})\b|:(\d{4,5})\b"), ("header", r"(\d+|two|three|four|five)\s+(?:header|title|heading)\s*(?:lines?|rows?)\b"), ("version", r"\bpython\s*(3\.\d+)")):
        got = {x for m in re.findall(find, low) for x in (m if isinstance(m, tuple) else (m,)) if x}
        if got:
            out[name] = got
    for good in commands(text)[0]:
        for k in kin(good) if len(tokens(good)) > 1 else ():
            out.setdefault(f"run {k}", set()).add(" ".join(tokens(good)))
    place = START.search(str(text))
    if place and re.search(r"\b(?:run|start|call|work|find)", low):
        out["folder"] = {re.sub(r"[^\w./\\]|folder|directory|dir$", "", place[1].lower()).rstrip("s/\\") or "project"}
    return out


def about(text) -> dict:
    good, bad = commands(text)
    tools = {k for c in good + bad for k in kin(c)}
    if re.search(r"\b(?:tests?|test suite|unittest|pytest)\b", FILE.sub(" ", str(text)), re.I):
        tools.add("tests")
    return {"files": files_in(text), "tools": tools, "good": good, "bad": bad, "values": values(text), "app": set(APP_TOOLS.findall(str(text))), "env": set(ENV.findall(str(text)))}


# ---------- is it worth proposing ----------
PLAIN = re.compile(r"\b(?:be (?:very |more )?careful|careful with|double[- ]?check|pay attention|do(?:n't| not) forget|make sure|(?:always|first|remember to|should|must|better to)\s+(?:always\s+)?(?:check|verify|test|read|review|validate|look|think|plan|confirm)"
                   r"|never assume|best practice|good practice|it is important|important to|keep it simple|read the (?:error|file|code|docs?|message)|small steps|step by step|before (?:editing|changing|writing|running) (?:it|anything|a file|the file|code))\b", re.I)
ONCE = re.compile(r"^\W*(?:i |we )?(?:fixed|added|renamed|removed|deleted|corrected|changed|replaced|updated|repaired|restored|created|wrote|moved)\b|\b(?:is|are|was|were|has been|have been|got) (?:now )?(?:fixed|mended|solved|corrected|repaired|missing|misspelled|mistyped|removed|added|renamed|wrong|broken)\b"
                  r"|\b(?:typo|misspell\w*|mistyp\w*)\b|\bforg[eo]t(?:ten)?\b|\bnow (?:works?|passes|runs)\b", re.I)
SLIP = re.compile(r"\b(?:typo|misspell\w*|mistyp\w*|slip|wrong (?:file )?name|wrong (?:variable|function|argument|indent\w*|line)|forg[eo]t(?:ten)?|missing (?:a |the |closing |opening )*(?:paren\w*|bracket|brace|colon|comma|quote|import|quotation|return|argument|self)"
                  r"|unclosed|unterminated|indentation|syntax error|was not (?:defined|imported)|extra (?:comma|bracket|paren\w*|quote))\b", re.I)
SLIP_FAULT = re.compile(r"SyntaxError|IndentationError|TabError|NameError|UnboundLocalError")
LASTING = ("separator", "decimal", "encoding", "date", "port", "folder", "version")


def worth(text: str, what: str = "", why: str = "", fault: str = "", seen: str = "", root: str = "") -> tuple[str, str]:
    """("yes" | "no" | "ask", the reason). By code alone; "ask" goes to one narrow question."""
    text = " ".join(str(text).split())
    if len(text) < 12:
        return "no", "says nothing"
    a = about(text)
    firm = bool(a["values"] or a["bad"] or a["env"]) or any(len(tokens(c)) > 1 for c in a["good"])
    lasting = bool(a["bad"] or a["env"] or QUOTES.search(text)) or any(k in a["values"] for k in LASTING)
    if not (a["files"] or a["tools"] or firm or a["app"] or QUOTES.search(text) or SHELL.search(text) and "`" in text):
        return "no", "names no file, command, tool or format"
    if keeping.result(text):
        return "no", "says how one job went"
    if ONCE.search(text) and not any(k.startswith("run ") for k in a["values"]) and not (lasting and a["values"]):
        return "no", "one fault that is mended now"
    if (SLIP.search(f"{what} {why}") or SLIP_FAULT.search(fault)) and not lasting:
        return "no", "a slip of the worker"
    if a["app"] and not (a["files"] or a["tools"] or firm):
        return ("no", "about the app's own tools") if keeping.own_tools(text) or PLAIN.search(text) else ("ask", "only a tool of the app")
    if PLAIN.search(text) and not firm:
        return "no", "only good advice"
    made_up = grounded.invented(text, root or None)
    if made_up:
        return "no", "names what does not exist: " + ", ".join(made_up[:3])
    if seen:
        have = seen.lower().replace("\\\\", "/").replace("\\", "/")
        never = [w for c in a["good"] for w in tokens(c) if len(w) > 2 and w not in have] + [f for f in a["files"] if f not in have]
        if never:
            return "no", "names what never came up in the work: " + ", ".join(never[:3])
    if PLAIN.search(text):
        return "ask", "advice, but with something firm in it"
    if firm and (a["files"] or a["tools"] or a["env"]):
        return "yes", "something firm about " + ", ".join(sorted(a["files"] | a["tools"] | a["env"])[:3])
    return "ask", "names something, but nothing firm"


# ---------- two lessons ----------
def _subject(a: dict) -> set[str]:
    return a["files"] | {f"run {t}" for t in a["tools"]} | {f"env {e}" for e in a["env"]}


def _apart(kind: str, x: set, y: set) -> bool:
    if x <= y or y <= x:
        return False
    return not (kind.startswith("run ") and any(set(p.split()) <= set(q.split()) or set(q.split()) <= set(p.split()) for p in x for q in y))


def against(new: str, old: str) -> str:
    """"" = both can stand; "same" = nothing new; "other" = about the same thing, and only one of them can stay."""
    x, y = alike.parts(new), alike.parts(old)
    if " ".join(new.lower().split()) == " ".join(old.lower().split()) or alike.covers(y, x):
        return "same"
    a, b = about(new), about(old)
    if not _subject(a) & _subject(b) or a["files"] and b["files"] and not a["files"] & b["files"]:
        return ""
    v, w = a["values"], b["values"]
    both = v.keys() & w.keys()
    if any(_apart(k, v[k], w[k]) for k in both):
        return "other"
    names = lambda rows: {" ".join(tokens(c)) for c in rows}
    if names(a["good"]) & names(b["bad"]) or names(b["good"]) & names(a["bad"]):
        return "other"                                # what the one says to use, the other warns of
    near = alike.close(x, y)
    if near >= 0.5 and ("not" in x[1]) != ("not" in y[1]) and not (a["bad"] or b["bad"]):
        return "other"
    if v and v == w and near:
        return "same" if len(x[0]) <= len(y[0]) else "other"      # the same said again: the fuller text stays
    return "other" if near >= 0.75 else ""
