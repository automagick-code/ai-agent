"""What a text on the screen means, read by the app itself: what is in the way, and what can be done about it. No model. New signs are added here, one line each."""
from __future__ import annotations

import re

# (pattern, kind, what is in the way; {0} {1} = the groups). First hit counts, so the exact ones stand first.
SIGNS = [
    (r"ModuleNotFoundError: No module named ['\"]([\w.]+)", "missing", "the Python package {0}"),
    (r"ImportError: .*?No module named ['\"]?([\w.]+)", "missing", "the Python package {0}"),
    (r"Cannot find module ['\"]([^'\"./][^'\"]*)", "missing", "the Node package {0}"),
    (r"['\"]?([\w.\-]{1,80})['\"]? is not recognized as (?:an internal|the name of)", "missing", "the program {0}"),
    (r"The term ['\"]([\w.\-]{1,80})['\"] is not recognized", "missing", "the program {0}"),
    (r"(?:^|\n|: )([\w.\-]{1,80}): (?:command )?not found", "missing", "the program {0}"),
    (r"(?:requires?|needs?|please install|install) (Java|JDK|JRE|Node(?:\.js)?|Python|\.NET(?: Runtime| Framework| Desktop Runtime)?|Visual C\+\+[\w ]*|Docker|Git|ffmpeg)\b(?: ?(?:version )?(\d[\d.]*))?", "missing", "{0} {1}"),
    (r"\b(Java|JDK|Node(?:\.js)?|Python|\.NET(?: Runtime| Framework)?) ?(\d[\d.]*)?\+? (?:or (?:newer|later|higher) )?(?:is )?(?:required|needed|not found)", "missing", "{0} {1}"),
    (r"Unable to (?:locate|find) (?:a )?(Java|JDK|JRE)", "missing", "{0}"),
    (r"(\w+\.dll) (?:was not found|is missing)", "missing", "the file {0} (it belongs to a program part that must be installed)"),
    (r"(?:administrator|admin(?:istrative)?) (?:rights|privileges|password)|run as administrator|requires elevation|requested operation requires elevation", "user", "it needs your administrator rights"),
    (r"Permission denied \(publickey|Authentication failed|Invalid (?:user ?name|password|credentials)|401 Unauthorized|not logged in|login required|please (?:log|sign) in|sign in to (?:continue|your)", "user", "you must sign in"),
    (r"enter (?:your |the )?(?:password|passphrase|pin|verification code|one-time)|two-factor|captcha", "user", "only you can enter this (a password or a code)"),
    (r"No space left on device|not enough (?:disk )?space|disk (?:is )?full|There is not enough space on the disk", "broken", "the disk is full"),
    (r"(?:EADDRINUSE|address already in use|port \d+ is (?:already )?(?:in use|used|allocated)|Only one usage of each socket address|WinError 10013|EACCES[^\n]{0,40}\b(?:listen|bind))[^\n]{0,60}", "broken", "the port is taken by another program"),
    (r"being used by another process|(?:file|database|resource) is (?:locked|busy)|EBUSY|cannot access the file", "broken", "another program holds the file"),
    (r"Another (?:installation|instance|copy|setup)[^\n]{0,40}(?:in progress|running)", "broken", "another installation or copy is still running"),
    (r"HTTP(?: Error)? 404|404 Not Found|404 Client Error|moved permanently without", "know", "the address leads nowhere (404)"),
    (r"(?:No such file or directory|cannot find the (?:file|path)|FileNotFoundError|does not exist|Cannot find path)[^\n]*", "know", "{all}"),
]
BUSY = re.compile(r"\b429\b|Too Many Requests|rate.?limit|try (?:it )?again (?:later|in)|temporarily unavailable|\b50[234]\b (?:Bad|Service|Gateway)|Service Unavailable|timed? ?out|ETIMEDOUT|ECONNRESET|connection (?:was )?reset|"
                  r"Connection aborted|Temporary failure|could not resolve host|EAI_AGAIN|Resource temporarily", re.I)
USAGE = re.compile(r"^usage:|\nusage:|unrecognized (?:arguments?|option)|unknown (?:option|argument|flag|command|switch)|invalid (?:option|argument|choice|switch|value|parameter)|(?:missing|required) (?:argument|option|parameter|operand)|"
                   r"following arguments are required|expected (?:one|an?|at least one) argument|A parameter cannot be found|Missing (?:an )?argument|must be (?:a |an |one of)|bad (?:option|argument)|illegal option|too (?:few|many) arguments|try .{0,40}--help", re.I)
QUESTION = re.compile(r"(?:\?|:|\]|\)|>)\s*$|\[y/n\]|\(y/n\)|press (?:any key|enter)", re.I)
SIGN_IN = re.compile(r"password|passphrase|\bpin\b|sign.?in|log.?in|verification code|user ?name", re.I)


CODE = set("def for while if elif else import from class print with try except finally return in not and or as lambda pass break continue raise yield assert do done then fi esac case function const let var del global async await "
           "write_file read_file edit_file delete_file list_folder search_files find_files run_command web_fetch web_search".split())


def read(text: str) -> dict | None:
    """{"kind", "what", "line"} or None when the app does not know this one."""
    text = str(text or "")
    text = text if len(text) < 9000 else text[:3000] + "\n" + text[-6000:]
    for pattern, kind, what in SIGNS:
        m = re.search(pattern, text, re.I)
        if m:
            words = [g or "" for g in m.groups()]
            said = what.replace("{all}", " ".join(m[0].split())[:200])
            for i, w in enumerate(words):
                said = said.replace("{%d}" % i, w)
            if said.startswith("the program ") and (said[12:].lower() in CODE or len(said) == 13):      # 12-23: a line of a broken command, read as a program called def; the app's own tools are no programs either
                continue
            return {"kind": kind, "what": " ".join(said.split()), "line": line_of(text, m.start())}
    return None


def line_of(text: str, at: int) -> str:
    start, stop = text.rfind("\n", 0, at) + 1, text.find("\n", at)
    return text[start:stop if stop > 0 else len(text)].strip()[:300]


def busy(text: str) -> bool:
    return bool(BUSY.search(str(text or "")))


def usage(text: str) -> bool:
    """It complains about how it was called."""
    return bool(USAGE.search(str(text or "")))


def last_words(text: str, most: int = 1500) -> str:
    """Errors stand at the end; the start says what ran."""
    text = str(text or "").strip()
    return text if len(text) <= most else text[:most // 5] + "\n[...]\n" + text[-most * 4 // 5:]
