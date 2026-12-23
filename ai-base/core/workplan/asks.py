"""Everything the user asked for gets a step, and is checked at the end (12-21 task logtimes_fix: "... Then write README.md" had no
step in the fix job; the model saw it, never got a step for it, and then wrote "README.md: I wrote it". The test counted as passed).
Code only: the files a message asks to write, and whether they were written."""
from __future__ import annotations

import re
from pathlib import Path

from . import clauses

_FILE = re.compile(r"(?<![\w/\\.:-])((?:[\w.-]+[\\/])*[\w-]+\.(?:md|txt|rst|html?|csv|json|ya?ml|toml|ini|py|js|ts|css|sql|log)|(?:readme|change ?log)(?=(?:\s+file)?(?:[\s,;:!?)]|\.(?!\w)|$)))"
                   r"(?:\b(?!\.\w)|(?=\W|$))", re.I)
_BARE = {"readme": "README.md", "changelog": "CHANGELOG.md", "change log": "CHANGELOG.md"}   # 12-21: "explain it in the README"
_DOC = (".md", ".txt", ".rst", ".html", ".htm")
_VERB = re.compile(r"\b(write|create|add|make|update|save|start|extend|produce|generate|document|describe|put|export|log|note|"
                   r"build|bump|set|explain|mention|reads?|reading|saves|writes|runs?|running|python|"
                   r"fix|change|edit|see|use|using|from|open|look|copy|copied|check|follow|rename|delete|remove|in|like|per|of|with|says?|called|named)\b", re.I)
_MAKES = {"write", "create", "add", "make", "update", "save", "start", "extend", "produce", "generate", "document", "describe", "put", "export", "log", "note", "explain", "mention"}
_ABOUT = {"explain", "mention"}                                  # these make a file only as "... in the README"
_INTO = re.compile(r"\b(?:convert|turn|export|transform|translate)\b[^.!?\n]*?(?:\.\w+[^.!?\n]*?)?\b(?:to|into|as)\s+(?:an?\s+|the\s+|new\s+)*[`\"']?$", re.I)
_ALSO = re.compile(r"(?:\b(?:and|with|plus)|,)\s+(?:an?|its)\s+(?:short\s+|small\s+|new\s+)?[`\"']?$", re.I)   # "a tool ..., with a README.md"
_LINKS = {"in", "called", "named", "with", "of"}                # small words between the verb and the file: look further back
_NOT = re.compile(r"\b(?:do not|don'?t|never|without|no need to|not)\s+(?:\w+\s+){0,3}$", re.I)
_TEST = re.compile(r"\b(?:add|write|create|include|make)\b(?:[^.\n]|\.(?=\w)){0,40}?\btests?\b(?![\\/.]?\w*\.(?:py|js))", re.I)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")


def _sentence_files(sentence: str) -> list[str]:
    out, last_made = [], -1
    for hit in _FILE.finditer(sentence):
        before = sentence[:hit.start()]
        made = False
        for verb in reversed(list(_VERB.finditer(before))):
            word = verb.group(1).lower()
            if word in _LINKS or re.search(r"\b(?:the|a|an|this|that|its|each|every)\s+$", before[:verb.start()], re.I):
                continue                                        # "a line about the fix to CHANGELOG.md": a noun here, not an order
            made = word in _MAKES and not _NOT.search(before[:verb.start()])
            between = before[verb.end():]
            if made and len(between) > 120:
                made = False
            if made and word in _ABOUT and (not hit.group(1).lower().endswith((*_DOC, "readme", "log")) or re.match(r"\s+(?:what|how|why|where|whether)\b", between)
                                            or not re.search(r"\b(?:in|to|into)\s+(?:the\s+|our\s+|a\s+|my\s+)?[`\"']?$", between)):
                made = False                                    # "explain what README.md says"
            if made and re.search(r"\b(?:to|into|in)\s*[`\"']?$", between) and (word != "save" or re.search(r"\b(?:load|it|them)\b", between)) and word in ("add", "put", "save", "update") and not hit.group(1).lower().endswith(_DOC):
                made = False                                    # "add X to store.py" is the change step's work, not a new file
            break
        if not made and not _NOT.search(before) and (_INTO.search(before) or (_ALSO.search(before) and hit.group(1).lower().endswith(_DOC))):
            made = True
        if not made and last_made >= 0 and re.fullmatch(r"[`\"']?\s*(?:,|and|,\s*and|&|plus)\s*(?:an?\s+|the\s+)?[`\"']?", sentence[last_made:hit.start()], re.I):
            made = True                                         # "write README.md and CHANGELOG.md"
        if made:
            out.append(_BARE.get(hit.group(1).lower(), hit.group(1)))
            last_made = hit.end()
    return out


def files(message: str) -> list[str]:
    """The files the message asks to write or update, in order."""
    found: dict[str, str] = {}
    for sentence in _SENTENCE.split(clauses.words(message)):
        for name in _sentence_files(sentence):
            found.setdefault(name.replace("\\", "/").lower(), name)
    return list(found.values())


def _named_in(name: str, titles: str) -> bool:
    return bool(re.search(r"(?<![\w.-])" + re.escape(name.replace("\\", "/")) + r"(?![\w-])", titles.replace("\\", "/"), re.I))


def wants_tests(message: str) -> bool:
    message = re.sub(r"\bmake sure\b", "check", str(message or ""), flags=re.I)      # "make sure all tests pass" asks for none
    hit = _TEST.search(message)
    return bool(hit and not _NOT.search(message[:hit.start()]))


def tests_written(edited: list[str]) -> bool:
    return any(re.search(r"/(?:tests?|__tests__|spec)/", "/" + str(e).replace("\\", "/").lower()) or re.search(r"(?:^|[\\/])(?:test_\w+|[\w-]+_test|[\w-]+\.(?:test|spec))\.\w+$", str(e), re.I)
               for e in edited)


def also(text: str) -> str:
    """The title of a step for one more thing the message asks for."""
    return f"{ALSO}{text}"


ALSO = "Also asked for: "


def cover(job: str, message: str, rows: list[tuple], bug_test: bool = False) -> list[tuple]:
    """The job's steps plus a write step for each asked file that no step names, and a test step where the job has none.
    bug_test: the job adds its own "test that shows the bug" step later."""
    from . import jobs
    if job in ("app", "communicate", "operate", "") or not rows:
        return rows
    rows = list(rows)
    reset = next((i for i, r in enumerate(rows) if r[2] == "reset"), len(rows))
    tail, rows = rows[reset:], rows[:reset]
    if job in ("fix", "change") and wants_tests(message) and not bug_test and not any(r[0] == "write" and "test" in r[1].lower() for r in rows):
        at = max((i for i, r in enumerate(rows) if r[0] == "check"), default=len(rows))
        rows.insert(at, ("write", "Write the test(s) the user asked for (their words in JOB say what they must cover)", "", {}))
    if job in ("fix", "change", "feature", "create", "transform"):
        at = next((i for i, r in reversed(list(enumerate(rows))) if r[0] == "change"), None)
        if at is None:                                          # create, transform: the new file is written, then the rest
            at = next((i for i, r in reversed(list(enumerate(rows))) if r[0] == "write"), len(rows) - 1)
        for i, text in enumerate(clauses.extras(message, job, jobs.classify), 1):   # 12-21: "... and bump the version to 1.1 in __init__.py"
            if job in ("create", "transform") and any(_named_in(f, text) for f in [jobs.target(message)] if f):
                continue
            rows.insert(at + i, ("write" if files(text) else "change", also(text), "", {}))
    titles = " ".join(r[1] for r in rows)
    main = jobs.target(message) if job in ("create", "transform") else ""
    for name in files(message):
        if _named_in(name, titles) or name.lower() == main.lower():
            continue
        if not name.lower().endswith(_DOC) and job in ("fix", "change", "feature"):
            continue                                            # code files belong to the change step; missing() still checks them
        made = next((i for i, r in enumerate(rows) if r[2] == "made"), None) if not name.lower().endswith(_DOC) else None
        rows.insert(len(rows) if made is None else made, ("write", f"Write {name} as the user asked", "", {}))   # a second script is checked with the first
    return rows + tail


def missing(message: str, root: str, edited: list[str]) -> list[str]:
    """Asked files that this job neither wrote nor changed. edited: paths of the job's edits that worked."""
    done = [str(e).replace("\\", "/").lower() for e in edited]
    out = []
    for name in files(message):
        low = name.replace("\\", "/").lower()
        if any(d == low or d.endswith("/" + low) for d in done):
            continue
        if low in ("readme.md", "changelog.md") and any(d.rsplit("/", 1)[-1].startswith(low[:-2]) for d in done):
            continue                                            # README.txt, CHANGELOG.rst: that is the one
        if not low.endswith(_DOC) and _there(name, root):
            continue                                            # a code or data file that exists: a program may have written it
        out.append(name)
    return out


def _there(name: str, root: str) -> bool:
    try:
        return bool(root) and (Path(root) / name.replace("\\", "/")).exists()
    except OSError:
        return False


_WROTE = re.compile(r"\b(?:I(?:'ve| have)?\s+(?:also\s+|now\s+|just\s+)?|(?:was|is|has been|been|now)\s+)?(?:wrote|written|created|updated|added|saved|generated)\b", re.I)
_DENIES = re.compile(r"\b(?:not|never|no|n't|could(?:n't| not)|still (?:needs?|missing|open|to))\b|n't\b", re.I)


_SAYS = re.compile(r"\b(?:documents?|documented|updated?|describes?|covers?|explains?|extended|expanded|mentions?|gained|got|now (?:has|shows|includes|lists|contains|says))\b", re.I)
_ANYFILE = re.compile(r"(?<![\w/\\.-])((?:[\w.-]+[\\/])*[\w-]+\.(?:md|txt|rst|html?|py|js|ts|json|toml|cfg|ini))\b", re.I)


def claimed(text: str, edited: list[str], root: str) -> list[str]:
    """Files the closing answer speaks of as changed, that this job never touched (12-21 task money: "README.md documents the new command"; it did not)."""
    done = {str(e).replace("\\", "/").rsplit("/", 1)[-1].lower() for e in edited}
    out = []
    for line in re.sub(r"[*`]", "", str(text or ""))[:20000].splitlines():
        for hit in _ANYFILE.finditer(line):
            name = hit[1].replace("\\", "/")
            near = line[max(0, hit.start() - 60):hit.end() + 100]
            if (name.rsplit("/", 1)[-1].lower() not in done and (_WROTE.search(near) or _SAYS.search(line[hit.end():hit.end() + 40]))
                    and not _DENIES.search(near) and _there(name, root) and name not in out):
                out.append(name)
    return out


def not_there(text: str, root: str) -> list[str]:
    """Files the answer says were written and that are nowhere (12-22 review1: "Done. I wrote docs/SAVING.md", with no job open and no such file)."""
    out = []
    for line in re.sub(r"[*`]", "", str(text or ""))[:20000].splitlines():
        for hit in re.finditer(r"\bI(?:'ve| have)?\s+(?:also\s+|now\s+|just\s+)?(?:wrote|written|created|saved|generated)\s+(?:it\s+(?:to|in|into)\s+|a\s+|the\s+|new\s+|file\s+|up\s+in\s+)*" + _ANYFILE.pattern[len(r"(?<![\w/\\.-])"):], line, re.I):
            name = hit[1].replace("\\", "/")
            if root and Path(root).is_dir() and not _there(name, root) and not any(Path(root).rglob(name.rsplit("/", 1)[-1])) and name not in out:
                out.append(name)
    return out


def unwritten(text: str, asked: list[str]) -> str:
    """A file from *asked* (not written in this job) that the answer says was written, or ""."""
    flat = re.sub(r"[*_`]", "", str(text or ""))[:20000]
    for name in asked:
        base = name.replace("\\", "/").rsplit("/", 1)[-1].replace("_", "")
        for hit in re.finditer(re.escape(base), flat, re.I):
            start = max(flat.rfind("\n", 0, hit.start()), hit.start() - 120, 0)
            end = flat.find("\n", hit.end())
            near = flat[start:min(end if end > 0 else len(flat), hit.end() + 120)]
            if _WROTE.search(near) and not _DENIES.search(near):
                return name
    return ""
