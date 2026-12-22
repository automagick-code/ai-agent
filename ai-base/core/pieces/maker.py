"""Make a tool, make a workflow (12-21, user: without Claude). The model describes it in fixed lines; the app builds the card, tries the tool with
a real example, shows it, and saves it after the user's yes. The pieces make_tool, make_tool_from_script and make_workflow use this."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import cards, chain, compose, twelve, ways

LINES = ("name: short_name_with_underscores\nabout: one line, what it does\ncommand: the whole command line, with {blanks} for what differs each time\n"
         "input NAME: what goes into the blank {NAME} (one such line per blank)\nexample NAME: a real value to try it with now (one such line per blank)\n"
         "works when: a word or two its output contains, exactly as printed (like Words:), or: file <blank> (a file it must have made)\ngives: output, file, text or changed\nseconds: how long it may take")
_LINE = re.compile(r"^\W*(name|about|command|script|works when|gives|seconds|fails when|input\s+\{?\w+\}?|example\s+\{?\w+\}?)[*_`\s]*:[*_`\s]*(.+?)\s*$", re.I | re.M)


_KEYS = r"(?:name|about|command|script|works when|gives|seconds|fails when|input\s+[\w<{][\w<>{}-]*|example\s+[\w<{][\w<>{}-]*)"


def _plain(text: str) -> str:
    """One line per entry, blanks and their names written one way: 12-21 the real model put everything in one line with | between, named a blank
    {path-to-text-file}, and wrote "input BLANK: path-to-text-file: the file"."""
    text = re.sub(rf"\s*\|\s*(?=[*_`]*{_KEYS}[*_`]*\s*:)", "\n", str(text or ""), flags=re.I)
    text = re.sub(r"\{([A-Za-z][\w -]*)\}", lambda m: "{" + re.sub(r"\W+", "_", m[1].strip()) + "}", text)

    def one(m):
        kind, name, rest = m[1], m[2].strip("<>{}"), m[3]
        inner = re.match(r"^\W*([A-Za-z][\w-]*)\W*:\s*(.+)$", rest)
        if name.lower() in ("blank", "name") and inner and not re.match(r"^[A-Za-z]:[\\/]", rest.strip()):
            name, rest = inner[1], inner[2]
        return f"{kind} {re.sub(r'[^A-Za-z0-9_]+', '_', name)}: {rest}"
    return re.sub(r"(?im)^\W*(input|example)\s+([\w<{][\w<>{}-]*)[*_`]*\s*:\s*(.+)$", one, text)


def parse(text: str) -> dict:
    out, text = {"inputs": {}, "examples": {}}, _plain(text)
    blanks = list(dict.fromkeys(ways.BLANK.findall(next((v for k, v in _LINE.findall(text) if k.lower() == "command"), ""))))
    for key, value in _LINE.findall(str(text or "")):
        key, value = " ".join(key.lower().split()), value.strip().strip("`")
        if key.startswith("input "):
            out["inputs"][key[6:].strip("{} ")] = value
        elif key.startswith("example "):
            out["examples"][key[8:].strip("{} ")] = value.strip("\"'")
        else:
            out[key] = value
    for part in ("inputs", "examples"):               # one blank and one line that names it otherwise ("example BLANK: C:/x.txt"): meant for it
        if len(blanks) == 1 and blanks[0] not in out[part] and len(out[part]) == 1:
            out[part] = {blanks[0]: next(iter(out[part].values()))}
    return out


def every_word(when: str) -> str:
    """The pattern for "works when": the words in quotes when there are some (output contains "lines:" and "words:" = both), else the line itself."""
    quoted = [q for q in re.findall(r"[\"'`\u201c]([^\"'`\u201c\u201d]{2,60})[\"'`\u201d]", when) if q.strip()]
    plain = re.sub(r"^\W*(?:the |its )?(?:output|answer|it)?\s*(?:contains?|shows?|has|prints?|says?)\s+", "", when.strip("\"'` "), flags=re.I)
    words = quoted or [plain]
    return re.escape(words[0].strip()) if len(words) == 1 else "(?s)" + "".join(f"(?=.*{re.escape(w.strip())})" for w in words)


def tool_card(said: dict, base=None) -> tuple[dict, list[str]]:
    """(the card, what is wrong with the description)."""
    bad = [f"the line \"{k}:\" is missing" for k in ("name", "about", "command", "works when") if not said.get(k)]
    if bad:
        return {}, bad
    name = re.sub(r"[^a-z0-9_]+", "_", said["name"].lower()).strip("_")
    command = said["command"]
    if len(command) > 1 and command[0] == command[-1] == '"' and command.count('"') == 2:
        command = command[1:-1]
    slots = {}
    for blank in dict.fromkeys(ways.BLANK.findall(command)):
        about = said["inputs"].get(blank, "")
        if not about:
            bad.append(f"the line \"input {blank}:\" is missing (what goes in {{{blank}}})")
        if not said["examples"].get(blank):
            bad.append(f"the line \"example {blank}:\" is missing (a real value to try it with)")
        kind = "folder" if re.search(r"\bfolder|directory\b", about, re.I) else "file" if re.search(r"\bfile|path\b", about + " " + blank, re.I) and not re.search(r"\b(?:new|output|result)\b", about, re.I) else "text"
        slots[blank] = {"type": kind, "about": about or blank}
    when, ok = said["works when"], {}
    made = re.match(r"^\W*file\s+\{?(\w+)\}?\W*$", when, re.I)
    if made and made[1] in slots:
        ok["file"] = "{" + made[1] + "}"
    else:
        ok["has"] = every_word(when)
    if said.get("fails when"):
        ok["not"] = re.escape(said["fails when"].strip("\"'` "))
    try:
        seconds = max(5, min(int(re.search(r"\d+", said.get("seconds", "60"))[0]), 7200))
    except (TypeError, ValueError):
        seconds = 60
    gives = said.get("gives", "output").lower().split()[0].strip(".,")
    card = {"name": name, "about": said["about"], "in": {"what": dict(cards.WHAT, optional=True), **slots}, "out": gives if gives in ("output", "file", "text", "changed", "folder", "table") else "output",
            "do": {"tool": [{"tool": "run_command", "args": {"command": command, "seconds": seconds}, "ok": ok,
                             "fixes": [{"when": r"timed? ?out|time limit|stopped after", "set": {"seconds": min(seconds * 6, 7200)}, "say": "give it more time"}]}]}}
    if not bad:
        bad = cards.problems(card, cards.all_cards(base))
    return card, bad


def whole_paths(card: dict, folder: str) -> dict:
    """A script named without its folder gets its whole path: the tool must work from anywhere."""
    args = card["do"]["tool"][0]["args"]
    hit = re.search(r"\"([^\"{}]+\.py)\"|(?<![\w\"{}])([^\s\"{}]+\.py)\b", args["command"])
    if hit and folder and not Path(hit[1] or hit[2]).is_absolute() and (Path(folder) / (hit[1] or hit[2])).is_file():
        args["command"] = args["command"].replace(hit[0], f"\"{Path(folder) / (hit[1] or hit[2])}\"", 1)
    return card


def samples(card: dict, examples: dict, base, folder: str) -> tuple[dict, list[str]]:
    """(the examples to try with, what is wrong). An example text file that is not there is made by the app; other files must exist."""
    out, bad = dict(examples), []
    for slot, spec in card["in"].items():
        if spec["type"] != "file" or slot not in out:
            continue
        path = Path(out[slot]) if Path(out[slot]).is_absolute() else Path(folder or ".") / out[slot]
        if path.is_file():
            out[slot] = str(path)
        elif path.suffix.lower() in (".txt", ".md", ".csv", ".log", ".json"):
            made = Path(base) / "config" / "pieces" / "samples" / ("sample" + path.suffix.lower())
            made.parent.mkdir(parents=True, exist_ok=True)
            made.write_text({".csv": "name,number\none,1\ntwo,2\n", ".json": "{\"one\": 1, \"two\": 2}\n"}.get(made.suffix, "The first line has six words.\nThe second line.\n"), encoding="utf-8")
            out[slot] = str(made)
        else:
            near = [p.name for p in sorted(path.parent.glob("*" + path.suffix))[:5]] if path.parent.is_dir() else []
            bad.append(f"example {slot}: {path} is not there. Give a file that exists" + (f", like {', '.join(near)}" if near else ""))
    return out, bad


def own_script(card: dict, base, root: str = "") -> dict:
    """The script a tool runs is copied next to the pieces, so the tool still works when the project moves or is cleaned up."""
    args = card["do"]["tool"][0]["args"]
    hit = re.search(r"\"([^\"]+\.py)\"|(\S+\.py)\b", args["command"])
    path = Path(hit[1] or hit[2]) if hit else None
    path = path if not path or path.is_absolute() else Path(root or ".") / path
    if not path or not path.is_file() or "{" in str(path):
        return card
    folder = Path(base) / "config" / "pieces" / "scripts"
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while (folder / f"{card['name']}_{n}.py").exists():
        n += 1
    shutil.copyfile(path, folder / f"{card['name']}_{n}.py")
    args["command"] = args["command"].replace(hit[0], subprocess.list2cmdline([str(folder / f"{card['name']}_{n}.py")]) if " " not in str(folder) else f"\"{folder / (card['name'] + '_' + str(n) + '.py')}\"", 1)
    return card


def shown(card: dict) -> str:
    """The card in plain words, for the user."""
    rows = [f"{card['name'].replace('_', ' ')}: {card['about']}"]
    slots = [f"{k} ({v.get('about') or v['type']})" for k, v in card["in"].items() if k != "what"]
    rows.append("Needs: " + (", ".join(slots) or "nothing") + f". Gives: {card['out']}.")
    if "chain" in card["do"]:
        rows += [f"{i}. {_row(r)}" for i, r in enumerate(card["do"]["chain"], 1)]
    for way in card["do"].get("tool") or []:
        rows += [f"Runs: {way['args'].get('command') or way['tool']}", "It worked when: " + "; ".join(f"{k} {v}" for k, v in way["ok"].items()).replace("\\", "")]
    return "\n".join(rows)


def _row(row: dict) -> str:
    if chain.body(row):
        return ("again until it passes: " if "loop" in row else "for each: ") + ", then ".join(_row(r) for r in chain.body(row)) + (
            "; if that fails: " + ", then ".join(_row(r) for r in row["detour"]) if row.get("detour") else "")
    return f"{row['use'].replace('_', ' ')}: {row.get('what') or ''}".rstrip(": ")


def workflow(ask, wish: str, base, old: dict | None = None, reply: str = "", usable=None, short: bool = False, extra: dict | None = None) -> tuple[dict, list[str]]:
    """The model lays the pieces for a new workflow (or changes *old* the way the user said). (card, what is wrong)."""
    every = {n: c for n, c in {**cards.all_cards(base), **(extra or {})}.items() if (usable is None or usable(c)) and not (old and n == old.get("name")) and n not in ("make_workflow", "make_tool", "make_tool_from_script")}
    every = compose.near(wish, every)
    offered = twelve.shortlist(every) if short else every
    shape = {"type": "object", "required": ["name", "about", "pieces"], "properties": {"name": {"type": "string"}, "about": {"type": "string"},
             "words": {"type": "array", "items": {"type": "string"}, "maxItems": 4}, "pieces": compose.shape(offered)["properties"]["pieces"]}}
    wrong: list[str] = []
    card: dict = {}
    for _ in range(3):
        rows = ["The user wants a WORKFLOW saved, to use again and again with a different subject each time. What they said:", "<<<", wish[:4000], ">>>", "",
                "The pieces (? = not required):", compose.listing(offered), ""]
        if old:
            rows += ["The workflow as it is now:", json.dumps({k: old[k] for k in ("name", "about", "pieces" if short and "pieces" in old else "do")}, ensure_ascii=False), ""]
        if reply:
            rows += ["The user looked at it and said:", reply[:1500], "Change only what they asked.", ""]
        rows += ["Give: name (short, like price_watch), about (one line: what it does), words (other names the user may call it by), pieces in order (use = the piece, what = what it does here).",
                 "- Write {what} where the subject goes that differs each time (\"search the web for {what}\"). Keep the user's fixed names and files as they are.",
                 "- Use the user's order and leave out nothing they named. Bigger pieces ("
                 + ("build_code, fix_broken" if short else "build_and_test, research_and_decide") + ") already repeat until it works."]
        if wrong:
            rows += ["", "Your last answer was not right:", *(f"- {w}" for w in wrong), "Give it again, put right."]
        try:
            said = ask("\n".join(rows), shape, compose.SYSTEM) or {}
        except Exception as exc:
            return {}, [f"the model gave no answer: {exc}"]
        laid = [r for r in said.get("pieces") or [] if isinstance(r, dict)]
        mended, _added = chain.mend(twelve.resolve(laid) if short else laid, every)
        name = re.sub(r"[^a-z0-9_]+", "_", str(said.get("name") or "").lower()).strip("_")
        last = chain.out_card(mended[-1], every).get("out", "text") if mended else "text"
        card = {"name": old["name"] if old else name, "about": str(said.get("about") or "").strip(), "in": {"what": cards.WHAT}, "out": last,
                "do": {"chain": mended}, "words": [str(w) for w in said.get("words") or [] if len(str(w)) > 3][:4]}
        wrong = cards.problems(card, every) or ([] if old or name not in cards.all_cards(base) else [f"the name {name} is taken"])
        if not wrong:
            return card, []
    return card, wrong
