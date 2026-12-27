"""No mouse, no keys and no command of the model goes to the user's browser (12-26). It is known by its program, not by its title.

Reading and searching the web are not touched by this (agent_web.py, search_chain.py). Forms and logins go through the extension in it (browse.py), where every step is looked at."""
from __future__ import annotations

import re

NAMES = ("chrome", "msedge", "firefox", "brave", "opera", "opera_gx", "vivaldi", "iexplore", "chromium", "librewolf", "waterfox", "floorp", "thorium", "palemoon", "seamonkey", "duckduckgo")
MORE = ("arc", "zen", "tor", "browser", "launcher")   # programs too, but in a command these are mostly other words
_ANY, _WEB = "|".join(NAMES), r"(?:https?:|www\.|microsoft-edge:|ftp:)"
_FILE = r"[^\n;|]*?\.(?:x?html?|svg|mht(?:ml)?|url)(?=[\"'\s)]|$)"      # Windows gives these to his browser too (12-26: a page it had made itself came up in his Brave)
_AT = r"(?:(?<=[\"'])[^\"'\n]*[\\/]|[^\s\"'\n;|]*[\\/])?"      # its folder; with blanks in it only inside quotes
OPENS = re.compile(rf"\b(?:start|start-process|saps|invoke-item|ii|explorer(?:\.exe)?|xdg-open)\b[^\n;|]*?{_WEB}|url\.dll|FileProtocolHandler|\bprocess\]?::start\([^\n]*{_WEB}|-m\s+[\"']?webbrowser\b|\bwebbrowser\s*\.\s*(?:open|get)|\bstartfile\([^)\n]*{_WEB}"
                   rf"|\bshellexecute\w*\([^\n]*{_WEB}|(?:^|[&;|]\s*)[\"']?{_WEB}//|\bstartfile\({_FILE}|\bprocess\]?::start\({_FILE}", re.I)
# a file opened by itself: the page is the first thing after the word, not an input of another program ("start notepad a.html")
FILE = re.compile(rf"(?:\b(?:start|start-process|saps|invoke-item|ii|explorer(?:\.exe)?|xdg-open|open)\s+(?:[\"']{{2}}\s+|-(?:filepath|path|literalpath|wait|passthru)\s+|/(?!select)\w+\s+)*|(?:^|[&;|]\s*)(?:cmd(?:\.exe)?\s+/[ck]\s+)?)(?!/select)(?:[\"'][^\"'\n]+|[^\s\"'|;&<>]+)\.(?:x?html?|svg|mht(?:ml)?|url)[\"']?\s*(?:$|[;|&)]|-w)", re.I)
RUNS = re.compile(rf"\b(?:start|start-process|saps)\s+(?:[\"']{{2}}\s+|-\w+\s+)*[\"']?{_AT}(?:{_ANY})(?:\.exe)?(?=[\"'\s;|&]|$)|(?:^|[&;|(\[]\s*|(?:Popen|run|call)\(\[?\s*)\s*[\"']?{_AT}(?:{_ANY})(?:\.exe)?(?=[\"'\s]|$)(?![\"']?\s*[=:.)\]])", re.I)
HOW = ("Websites that need clicking, forms or a login go through the tool browser (op open with the address, or op here for the page the user has in front of him). Reading a page is web_fetch, searching is web_search. "
       "A page you made yourself in this job opens there too: op open with its path; a server you started: http://localhost with its port. If the user should see something himself, write its address or path in the chat.")
OFF = ("Working in the browser is switched off now, so say what you need it for and that he can switch it on under Computer use, Browser. Reading a page is web_fetch, searching is web_search; both work as always. "
       "How a page you made yourself comes out: web_fetch with its path. If he should see something himself, write its address or path in the chat.")


def is_browser(program: str) -> bool:
    name = re.split(r"[\\/]", str(program or "").strip().lower())[-1].removesuffix(".exe")
    return name in NAMES or name in MORE


def say(on: bool) -> str:
    return "This is the user's own browser. Commands do not open it, and mouse and keyboard work there only in the tab of your job, when the extension is connected. " + (HOW if on else OFF)


def opened_by(text: str) -> str:
    """The line of a command or script that would open his browser, or ""."""
    for line in str(text).splitlines():
        if OPENS.search(line) or FILE.search(line.strip()) or (RUNS.search(line) and "--headless" not in line and "winget" not in line.lower()):
            return line.strip()[:200]
    return ""


def address(text: str) -> bool:
    """A web address or a page as the whole text: typed into the Run box or the start menu it would open his browser."""
    return bool(re.match(r"\s*(?:(?:https?://|www\.|microsoft-edge:|file:)\S+|.*\.(?:x?html?|svg|url)\"?)\s*$", str(text or ""), re.I))


def around(command: str) -> bool:
    """Does a command reach for the extension's key or its line to the app? (policy.py refuses it.)"""
    return bool(re.search(r"browser_extension_key|browser_line\.json|extension[\\/]+(?:key\.js|pair\.json)|/ext/\w+|\bext_lock\s*(?:\.\s*(?!py\b)\w+|import)|import\s+(?:[\w,\s]*\b)?ext_lock|/api/(?:browser|logins)\b|\blogins\s*\.\s*(?!py\b|json\b)(?:text_of|find|copy|rows)|import\s+(?:[\w,\s]*\b)?logins\b|core[\\/.]+logins\s+import|(?:secret_box)\s*(?:\.\s*(?!py\b)\w+|import)|import\s+(?:[\w,\s]*\b)?secret_box|CryptUnprotectData", command, re.I))
