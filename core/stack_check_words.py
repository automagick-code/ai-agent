"""For stack_check.py: which files do the words of a job ask for, and which program did an install command bring. Only what is plain; a wrong guess would fail a job that is done."""
from __future__ import annotations

import re

KINDS = "md|txt|csv|tsv|json|jsonl|py|js|mjs|ts|tsx|jsx|html?|css|xlsx|docx|pptx|pdf|ya?ml|toml|ini|xml|sql|sh|bat|cmd|ps1|svg|png|jpe?g|ipynb|c|cpp|h|rs|go|java|db|sqlite"
NAME = rf"(?:[A-Za-z]:[\\/])?[\w\-./\\~]*[\w\-]\.(?:{KINDS})(?![\w\-/\\]|\.\w)"
NO_FILE = re.compile(r"^(?:node|next|vue|react|express|nuxt|three|d3|chart|electron|discord|nest|p5|ember|backbone|angular|svelte|solid|pdf|socket\.io|moment|alpine|require|day)\.(?:js|ts)$", re.I)
FILLER = r"(?:(?:a|an|the|one|new|small|short|simple|empty|blank|text|markdown|python|csv|json|html|file|files|called|named|me|us|and|with|name|eine?|einen|einer|die|der|das|den|bitte|please|noch|auch|also|up|neue[nrs]?|kleine[nrs]?|kurze[nrs]?|leere[nrs]?|datei|dateien|namens|mir|uns|und|mit|dem|namen)[ ,:]+)"
START = r"(?:^|[,;:]\s*|\b(?:please|and|then|now|you|must|should|also|first|finally|bitte|und|dann|jetzt|danach)\s+|^\s*(?:[-*]|\d+[.)])\s*)"
MAKE = r"(?:write|create|make|generate|produce|save|add|build|schreibe?|erstelle?|erzeuge?|mache?|generiere?|speichere?|lege?|baue?)"
SINK = r"(?:write|save|export|store|put|speichere?|schreibe?|exportiere?|lege?)"
LIST = rf"`?\"?'?{NAME}(?:`?\"?'?(?:\s*,\s*(?:and\s+|und\s+)?|\s+(?:and|und)\s+)`?\"?'?{NAME})*"
DIRECT = re.compile(rf"{START}(?P<verb>{MAKE})\s+{FILLER}{{0,6}}(?P<names>{LIST})(?P<rest>[^\n]*)", re.I)
INTO = re.compile(rf"{START}{SINK}\s+(?P<middle>(?:[^\s.;:?!]+\s+){{0,8}}?)(?P<to>to|into|as|in|nach|als|unter)\s+{FILLER}{{0,4}}[`\"']?(?P<names>{NAME})", re.I)
GERMAN = re.compile(rf"(?P<front>(?:[^\s]+\s+)?)(?P<names>{NAME})[`\"']?\s+(?:neu\s+)?(?:erstellen|schreiben|anlegen|erzeugen|generieren|speichern)\b", re.I)
# somewhere in the sentence: it is about something else, or not sure to happen
LOOSE = re.compile(r"\b(?:if|unless|whether|when|maybe|optional(?:ly)?|or|not|don'?t|never|without|instead|avoid|delete|remove|rename|move|undo|example|e\.g|like|falls|wenn|ob|sobald|vielleicht|eventuell|oder|nicht|nie|keine?[nrms]?|ohne|statt|lösch\w*|entfern\w*|umbenenn\w*|verschieb\w*|beispiel|z\.\s?b)\b", re.I)
DOER = re.compile(r"\b(?:that|which|who|to|so|script|program|function|tool|app|code|class|command|test|tests|bot|skript|programm|funktion|werkzeug|klasse|befehl|der|damit|um|soll|sollte|kann|wie|how|why|warum)\b", re.I)
AWAY = re.compile(r"\b(?:from|of|for|link|links|reference|similar|equal|path|pointer|changes?|next|close|answer|reply|response|solution|introduction|according|compared|section|line|row|column|chapter|paragraph|comment|aus|von|vom|für|verweis|abschnitt|zeile|spalte|kapitel|kommentar|änderung(?:en)?)\b", re.I)


def made_files(what) -> list[str]:
    """The files these words plainly ask to be made: "write report.md", "save it to out/car.csv", "leg eine Datei x.txt an". A file that is only mentioned is none."""
    text = re.sub(r"```.*?(?:```|\Z)", " ", str(what or ""), flags=re.S)
    if len(text) > 6000:                              # something long was pasted: whose words are these?
        return []
    out = []
    for row in re.split(r"\n+|(?<=[.!?;])\s+", text):
        row = row.strip()
        if not row or "://" in row and not re.search(NAME, re.sub(r"\S+://\S+", "", row)) or LOOSE.search(row):
            continue
        row = re.sub(r"\S+://\S+", "<link>", row)
        if row.endswith("?"):
            asked = re.sub(r"^(?:hey |hi |ok(?:ay)? |so |please |bitte )*(?:can|could|would|will|kannst|könntest|würdest|magst)\s+(?:you|du)\s+(?:please |bitte |mir |mal )*", "", row, flags=re.I)
            if asked == row:
                continue
            row = asked
        for m in DIRECT.finditer(row):
            rest = m["rest"].strip(" `\"'")
            if DOER.search(row[:m.start("verb")]) or re.match(r"mak|mach", m["verb"], re.I) and rest and not re.match(r"[.,;:!?()]|(?:and|with|from|in|for|und|mit|aus|für)\b", rest):
                continue                              # "make main.py faster" makes no main.py
            if re.match(r"leg", m["verb"], re.I) and not re.search(r"\ban\b", rest, re.I) or re.match(r"add", m["verb"], re.I) and re.match(r"(?:to|in|into|as)\b", rest, re.I):
                continue
            out += re.findall(NAME, m["names"], re.I)
        for m in INTO.finditer(row):
            german = re.search(r"\b(?:speicher|schreib|exportier|leg)", m[0], re.I)
            if m["to"].lower() == "in" and not german or m["to"].lower() == "to" and re.match(r"an?\b", m["middle"], re.I) or re.search(r"\b(?:was|what|you|du|alles)\b", m["middle"], re.I) or re.match(r"[`\"']?\s+(?:steht|ist|is|are|has|hat)\b", row[m.end():]):
                continue                              # "write down what is in a.csv", "a reply to a.txt"
            if not (DOER.search(row[:m.start("names")].rsplit(None, 1)[0] if m["middle"] else row[:m.start()]) or AWAY.search(m["middle"].split()[-1] if m["middle"].split() else "")) and not re.search(NAME, m["middle"], re.I) and not re.search(r"\b(?:function|funktion|method|methode|test|tests)\b", m["middle"], re.I):
                out.append(m["names"])
        for m in GERMAN.finditer(row):
            if not DOER.search(row[:m.start("names")]) and not AWAY.search(m["front"]) and not re.search(r"\b(?:mit|zu|nach|anhand|über|und|laut|gemäß)\b|,", m["front"], re.I):
                out.append(m["names"])
    return [n for n in dict.fromkeys(n.strip("`\"'") for n in out) if not NO_FILE.match(n)][:12]


# ---------- installs ----------
TOOLS = {n: f"{n} --version" for n in "git node npm pnpm yarn uv ruff black pytest mypy flake8 pylint isort yt-dlp poetry pandoc cmake cargo rustc deno bun gh rg fd jq tsc eslint prettier vite http-server typescript-language-server pyright cookiecutter pre-commit httpie".split()}
TOOLS.update({"ffmpeg": "ffmpeg -version", "go": "go version", "typescript": "tsc --version", "httpie": "http --version", "python": "python --version"})
WINGET = {"git.git": "git", "openjs.nodejs": "node", "openjs.nodejs.lts": "node", "gyan.ffmpeg": "ffmpeg", "astral-sh.uv": "uv", "github.cli": "gh", "johnmacfarlane.pandoc": "pandoc", "kitware.cmake": "cmake", "burntsushi.ripgrep.msvc": "rg", "jqlang.jq": "jq", "yt-dlp.yt-dlp": "yt-dlp", "denoland.deno": "deno", "golang.go": "go"}
INSTALL = re.compile(r"(?:^|[;&|]\s*)(?:sudo\s+)?(?:(?P<winget>winget\s+install)|(?P<npm>npm\s+(?:install|i)(?=\s)[^;&|]*?(?:\s-g|\s--global)\b|npm\s+(?:-g|--global)\s+(?:install|i)|pnpm\s+add\s+-g)|(?P<other>(?:(?:python3?|py)\s+-m\s+)?pip3?\s+install|uv\s+tool\s+install|uv\s+pip\s+install|pipx\s+install|choco\s+install|scoop\s+install|brew\s+install|apt(?:-get)?\s+install))(?P<rest>[^;&|\n]*)", re.I)


def installed(command) -> list[str]:
    """The commands that ask the freshly installed programs for their version; [] = not plain which program it is."""
    out = []
    for m in INSTALL.finditer(str(command or "")):
        rest = (m["npm"] or "") + m["rest"]
        for word in re.findall(r"[^\s\"']+", rest):
            bare = re.sub(r"(?<=\w)(?:\[[^\]]*\])?(?:[=<>~!]=.*|[<>].*|@[\w.^~-]*)$", "", word).lower()
            name = WINGET.get(bare, bare)
            if not word.startswith("-") and name in TOOLS and not (m["npm"] and name == "npm" and re.match(r"npm$", word)):
                out.append(TOOLS[name])
    return list(dict.fromkeys(out))
