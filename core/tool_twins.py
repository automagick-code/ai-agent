"""TOOLS THAT DO THE SAME (his word 12-28 21:49: "there are six tools in here that are made by the agent. All of them revolve around running tests").
Before one is made: does another tool do exactly this already, or does it only run the tests, which the app does by itself (tool run, what "tests")? Then it is not made, the model is told what does it, and the command is kept as the way the tests of this project run (project_tools.py).
Those that are there already: the page Tools names them, and with his click they become one. The others are put away and can be taken back. Plain code, no model."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from . import cards, project_tools, recipes, shell
from .run_forms import Form

RUNS = re.compile(r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test(?=\s|$)|(?:cargo|go|dotnet|mvn|gradle|(?:\./)?gradlew|make)\s+(?:test|check)(?=\s|$)|(?:npx\s+)?(?:jest|vitest|mocha|ctest|rspec|phpunit)(?=\s|$)", re.I)
OWN = re.compile(r"file:(?:run_?)?(?:all_?|unit_?|the_?)*tests?(?:_?(?:run(?:ner)?|all))?|file:(?:test_\w+|\w+_test)")
MORE = re.compile(r"cov(?:erage)?\b|html|junit|report|profil|benchmark|watch|snapshot|update|durations", re.I)      # it does more than run them: a tool of its own
STARTS = re.compile(r"unittest\.(?:main|TextTestRunner|TestLoader|defaultTestLoader)|pytest\.main|-m[\"',\s]+(?:unittest|pytest)|[\"'](?:pytest|npm)[\"']\s*,\s*[\"']|\bnpm (?:run )?test\b")
ACTS = re.compile(r"open\([^)\n]*[\"'][wax]b?\+?[\"']|write_text|write_bytes|requests\.|urlopen|smtplib|socket\.|sqlite3|shutil\.|os\.(?:remove|unlink|rename)|\.unlink\(|\bcsv\.|json\.dump\(")
QUIET = re.compile(r"\s*(?:echo|Write-(?:Host|Output)|chcp|cd|Set-Location)\b", re.I)
TESTS = "tests"


def only_tests(command: str) -> bool:
    """Every part of the line runs tests, and nothing else comes out of it."""
    rows, found = [recipes.BLANK.sub("x", str(command or "")).strip().rstrip(";")], False
    for sign in (";", "\n", "&&", "||"):
        rows = [part for row in rows for part in shell._split(row, sign)]
    for row in filter(str.strip, rows):
        if QUIET.match(row):
            continue
        form = Form(row, Path("."))
        if MORE.search(form.text) or not (form.thing == "tests" or OWN.fullmatch(form.thing) or RUNS.match(form.text)):
            return False
        found = True
    return found


def only_tests_code(code: str) -> bool:
    return len(code.splitlines()) <= 150 and bool(STARTS.search(code)) and not ACTS.search(code) and not MORE.search(code)


def _command(card: dict) -> str:
    """The same line, whatever its blanks are called."""
    text = re.sub(r"[\"'](\{\})[\"']", r"\1", recipes.BLANK.sub("{}", str(card.get("command") or "")))
    return re.sub(r"\bpython3\b", "python", " ".join(text.replace("\\", "/").split())) + f"|{(card.get('with') or {}).get('cwd') or ''}"


def _code(code: str) -> str:
    """The same script, whatever its remarks say."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return code
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and len(body) > 1 and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
            node.body = body[1:]
    return ast.dump(tree)


def key(base: Path, card: dict) -> str:
    """Two tools with the same key do the same. "" = nothing can be said."""
    if card.get("file"):
        try:
            code = (recipes.home(base) / card["file"]).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return TESTS if only_tests_code(code) else "code " + _code(code)
    return "" if not card.get("command") else TESTS if only_tests(card["command"]) else "line " + _command(card)


def already(base: Path, args: dict, project_id, folder: str = "") -> str:
    """For a tool that is about to be made: why it is not needed, "" = it is something new."""
    try:
        name = recipes.check_name(args.get("name"), ())
    except ValueError:
        return ""
    rows, command, code = recipes.listing(project_id), str(args.get("command") or "").strip(), str(args.get("code") or "")
    if any(r["name"] == name for r in rows) or not (command or code):
        return ""                                     # a better version of a tool that is there
    tests = only_tests_code(code) if code else only_tests(command)
    if tests:
        kept = ""
        if command and not recipes.blanks(command) and project_id is not None:
            value = args.get("value") if isinstance(args.get("value"), dict) else {}
            project_tools.put_tests(base, project_id, command, str(value.get("cwd") or ""))
            kept = " Your command is kept as the way the tests of this project run; it is used where the app does not find them by itself."
        return f"No tool was made and none is needed: {name} would only run tests, and the tool run does that already: what \"tests\", target left out for all of them, or a test file, or the name of one test.{kept} Go on with that."
    mine = "code " + _code(code) if code else "line " + _command({"command": command, "with": args.get("value") if isinstance(args.get("value"), dict) else {}})
    same = next((r["name"] for r in rows if key(base, r["card"]) == mine), "")
    return f"No tool was made and none is needed: {same} does exactly this already. Use it with op use, name {same}." if same else ""


# ---------- those that are there ----------
def groups(base: Path, opt, rows: list[dict], rates: dict, where: dict) -> list[dict]:
    """[{"tests", "names", "ids", "keep"}]: tools of the agent that do the same, the one that stays named."""
    out: dict[str, list] = {}
    for row in rows:
        if row["kind"] in ("recipe", "script") and (k := key(base, row["card"])):
            out.setdefault(k, []).append(row)

    def good(row: dict) -> tuple:
        count, failed = rates.get(row["name"], (0, 0.0))
        return opt(f"tool.{row['name']}") != "off", count > 0 and failed < 0.5, round(1 - failed, 2) if count else 0, count, row["id"]
    found = [(k, sorted(g, key=good, reverse=True)) for k, g in out.items() if len(g) > 1]
    return [{"tests": k == TESTS, "ids": [r["id"] for r in g], "names": [r["name"] + (f" ({where.get(r['project_id'], 'every project')})" if len({x["name"] for x in g}) < len(g) else "") for r in g], "keep": g[0]["name"]} for k, g in found]


def join(base: Path, ids: list) -> str:
    """His click. ids: a group as the page showed it, the one that stays first."""
    rows, now = [cards.get(int(i)) for i in ids], {}
    for r in cards.every():
        now[r["id"]] = r
    if len(rows) < 2 or any(not r or r["id"] not in now for r in rows) or len({key(base, r["card"]) for r in rows}) != 1:
        raise ValueError("These tools have changed in the meantime. Look again.")
    keep, gone = rows[0], rows[1:]
    for r in gone:
        cards.remove(r["id"])
    old = keep["card"].get("joined") or {}
    wide = key(base, keep["card"]) != TESTS and keep["project_id"] is not None and any(r["project_id"] != keep["project_id"] for r in gone)
    if wide:                                          # the others counted elsewhere: so does the one that stays
        cards.move(keep["id"], None)
    cards.quiet(keep["id"], {**keep["card"], "joined": {"gone": [*(old.get("gone") or []), *({"id": r["id"], "name": r["name"]} for r in gone)], **({"from": keep["project_id"]} if wide else {k: v for k, v in old.items() if k == "from"})}})
    return f"{keep['name']} stays. Put away: {', '.join(r['name'] for r in gone)}. \"Take back\" brings them back."


def joined(rows: list[dict]) -> list[dict]:
    return [{"id": r["id"], "name": r["name"], "gone": [g["name"] for g in r["card"]["joined"]["gone"]]} for r in rows if (r["card"].get("joined") or {}).get("gone")]


def apart(card_id: int) -> str:
    """Every tool that was put away for this one is back, as it was."""
    row = cards.get(card_id)
    was = (row or {}).get("card", {}).get("joined") or {}
    if not was.get("gone"):
        raise ValueError("Nothing was joined into this tool.")
    if "from" in was:
        cards.move(card_id, was["from"])
    left, back = [], []
    for g in was["gone"]:
        try:
            cards.restore(g["id"])
            back.append(g["name"])
        except ValueError:                            # a new tool has that name by now
            left.append(g)
    card = {k: v for k, v in row["card"].items() if k != "joined"}
    cards.quiet(card_id, {**card, "joined": {"gone": left}} if left else card)
    return (f"Back: {', '.join(back)}." if back else "") + (f" Not back, because there is a new tool of that name: {', '.join(g['name'] for g in left)}." if left else "")
