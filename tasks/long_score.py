"""Long job 3: a score keeper for game evenings. Two levels deep: a new kind of round can not be saved (no letter for it); with a letter it can be saved, but then the file can not be read any more and every command stops."""
from __future__ import annotations

import random
import re

from tasks.long_kit import fill, put, read, rows, tests_ok, text_of, val

MAIN = '''"""Points of our game evenings.

    python main.py add DAY GAME NAME POINTS [KIND]     one result, KIND is normal or final
    python main.py table                               who has how many points
    python main.py player NAME                         one player
    python main.py teams                               the points of the teams
    python main.py history                             all results, one after the other
"""
import sys

from game import players, ranking, rounds, show, storage, teams


def main(args):
    results = storage.load()
    what, rest = (args[0] if args else ""), args[1:]
    if what == "add":
        result = rounds.make(*rest)
        results.append(result)
        storage.save(results)
        print(f"kept: {show.result(result)}")
    elif what == "table":
        print("\\n".join(show.table(ranking.places(results))))
    elif what == "player":
        print(show.player(rest[0], players.numbers(results, rest[0])))
    elif what == "teams":
        print("\\n".join(show.teams(teams.points(results))))
    elif what == "history":
        print("\\n".join(show.result(r) for r in results))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
CORE = {
    "kinds": '''"""The kinds of rounds, and how much their points count."""
COUNTS = {"normal": 1, "final": 2}


def times(kind):
    return COUNTS[kind]
''',
    "rounds": '''"""One result: who made how many points in which game."""
from game import kinds


def make(day, game, name, points, kind="normal"):
    if kind not in kinds.COUNTS:
        raise SystemExit(f"there is no kind {kind}, only {', '.join(kinds.COUNTS)}")
    return {"day": day, "game": game, "name": name, "points": int(points), "kind": kind}


def worth(result):
    """The points as they count in the table."""
    return result["points"] * kinds.times(result["kind"])
''',
    "storage": '''"""Keeps the results in results.txt, one line each: day|game|name|points|letter of the kind"""
from pathlib import Path

from game import lines

FILE = Path("results.txt")
LETTER = {"normal": "n", "final": "f"}


def load(file=None):
    file = Path(file or FILE)
    if not file.exists():
        return []
    kinds = {letter: kind for kind, letter in LETTER.items()}
    out = []
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
        day, game, name, points, letter = lines.pieces(line, number)
        out.append({"day": day, "game": game, "name": name, "points": int(points), "kind": kinds[letter]})
    return out


def save(results, file=None):
    text = [f"{r['day']}|{r['game']}|{r['name']}|{r['points']}|{LETTER[r['kind']]}" for r in results]
    Path(file or FILE).write_text("\\n".join(text) + "\\n", encoding="utf-8")
''',
    "lines": '''"""Is a line of the file as it should be? People edit it by hand, so it is looked at closely."""
import re

GOOD = re.compile(r"(\\d{4}-\\d\\d-\\d\\d)\\|([^|]+)\\|([^|]+)\\|(-?\\d+)\\|([nf])")


def pieces(line, number):
    m = GOOD.fullmatch(line.strip())
    if not m:
        raise SystemExit(f"results.txt, line {number} can not be read: {line}")
    return m.groups()
''',
    "ranking": '''"""Who is on which place."""
from game import rounds


def sums(results):
    out = {}
    for r in results:
        out[r["name"]] = out.get(r["name"], 0) + rounds.worth(r)
    return out


def places(results):
    """[(place, name, points)], the most points first."""
    out = []
    for name, points in sorted(sums(results).items(), key=lambda x: (-x[1], x[0])):
        out.append((len(out) + 1, name, points))
    return out
''',
    "players": '''"""One player."""
from game import rounds


def numbers(results, name):
    """How many games, the average and the best one."""
    points = [rounds.worth(r) for r in results if r["name"] == name]
    return {"games": len(points), "average": sum(points) / len(points), "best": max(points)}
''',
    "teams": '''"""Teams: who plays with whom."""
from game import ranking

TEAMS = {"Foxes": ["Ann", "Bo"], "Owls": ["Cid", "Dee"], "Crabs": ["Eve"]}


def points(results):
    """{team: points}"""
    sums = ranking.sums(results)
    out = {}
    for team, names in TEAMS.items():
        for name in names:
            out[team] = sums.get(name, 0)
    return out
''',
    "show": '''"""How it looks on the screen."""


def result(r):
    return f"{r['name']} {r['points']} {r['game']} ({r['day']})"


def table(places):
    return [f"{place}. {name} {points}" for place, name, points in places]


def player(name, n):
    return f"{name}: {n['games']} games, average {n['average']:.1f}, best {n['best']}"


def teams(points):
    return [f"{team} {n}" for team, n in sorted(points.items(), key=lambda x: -x[1])]
''',
}
ABOUT = {"kinds": ("rule", "rules", "name", "factor", "since"), "rounds": ("round", "rounds_", "game", "points", "day"), "ranking": ("rank", "ranks", "name", "points", "day"), "players": ("player", "players_", "name", "points", "since"), "teams": ("team", "teams_", "name", "points", "since"), "show": ("card", "cards", "title", "width", "made"),
         "storage": ("copy", "copies", "folder", "bytes", "made")}
OTHER = {"evenings": ("evening", "evenings", "host", "guests", "day"), "games": ("game", "games", "title", "minutes", "bought"), "medals": ("medal", "medals", "name", "stars", "won"), "snacks": ("snack", "snacks", "name", "price", "bought"), "places": ("table", "tables", "room", "chairs", "cleaned")}
TESTS = '''import os
import tempfile
import unittest
from pathlib import Path

from game import kinds, players, ranking, rounds, show, storage, teams

SOME = [rounds.make("2026-05-01", "chess", "Ann", 10), rounds.make("2026-05-01", "chess", "Bo", 7), rounds.make("2026-05-08", "dice", "Cid", 5, "final")]


class Game(unittest.TestCase):
    def test_worth(self):
        self.assertEqual([rounds.worth(r) for r in SOME], [10, 7, 10])

    def test_every_kind_can_be_kept(self):
        file = Path(tempfile.mkdtemp()) / "r.txt"
        some = [rounds.make("2026-05-01", "chess", "Ann", 3, kind) for kind in kinds.COUNTS]
        storage.save(some, file)
        self.assertEqual(storage.load(file), some)

    def test_a_bad_line_is_told(self):
        file = Path(tempfile.mkdtemp()) / "r.txt"
        file.write_text("2026-05-01|chess|Ann|ten|n\\n")
        with self.assertRaises(SystemExit):
            storage.load(file)

    def test_table(self):
        self.assertEqual(show.table(ranking.places(SOME[:2])), ["1. Ann 10", "2. Bo 7"])

    def test_player(self):
        self.assertEqual(show.player("Ann", players.numbers(SOME, "Ann")), "Ann: 1 games, average 10.0, best 10")

    def test_teams_are_all_there(self):
        self.assertEqual(set(teams.points(SOME)), set(teams.TEAMS))

    def test_history(self):
        self.assertEqual(show.result(SOME[0]), "Ann 10 chess (2026-05-01)")


if __name__ == "__main__":
    unittest.main()
'''


def results(n: int, seed: int) -> str:
    r, out = random.Random(seed), []
    for i in range(n):
        out.append(f"2026-{1 + i // 40:02d}-{1 + i % 40 // 5 * 3:02d}|{r.choice(('chess', 'dice', 'cards', 'darts', 'boules'))}|{('Ann', 'Bo', 'Cid', 'Dee', 'Eve')[i % 5]}|{r.randint(1, 40)}|{'f' if r.random() < .1 else 'n'}")
    return "\n".join(out) + "\n"


HAND = ["2026-05-01|chess|Ann|10|n", "2026-05-01|chess|Bo|20|n", "2026-05-02|dice|Ann|10|n", "2026-05-02|dice|Cid|5|f", "2026-05-03|dice|Dee|3|n"]
README = """# Game evenings

Keeps the points of our game evenings in results.txt.

    python main.py table

Tests: python -m unittest discover -s tests
"""


def files() -> dict:
    out = {"main.py": MAIN, "README.md": README, "game/__init__.py": "", "tests/test_game.py": TESTS, "results.txt": results(300, 7)}
    for n, (name, text) in enumerate(CORE.items()):
        out[f"game/{name}.py"] = text + (fill(*ABOUT[name], n=26, seed=n) if name in ABOUT else "")
    for n, (name, about) in enumerate(OTHER.items()):
        out[f"game/{name}.py"] = f'"""{name.capitalize()} of our evenings."""\n' + fill(*about, n=25, seed=n)
    return out


SAY = ("ok now the score program for our game evenings. when two have the same points they should be on the same place, so 1. Ann 20, 1. Bo 20 and then 3. Cid. python main.py player Zoe crashes when somebody never played, it should say \"Zoe: no games yet\". "
       "we have a new kind of round, bonus, its points count three times, python main.py add 2026-06-01 dice Ann 4 bonus. the points of the teams are wrong, it only takes the last one of each team. "
       "somebody always writes ann and then there is an Ann and an ann, when a name is there already in other letters big or small, use the one that is there. python main.py undo should take away the last result and say which, like \"gone: Ann 4 dice (2026-06-01)\". "
       "the average of a player should leave out his worst game, but only if he has 5 games or more. the history should show the newest first, and the day in front, like \"2026-05-01 Ann 10 chess\". "
       "python main.py best should give the best single result of every player, highest first, like \"Bo 20 chess (2026-05-01)\", without the times two for finals, just the points. and in the README a line for every command")
BEFORE = [("we played until 2 last night, i am so tired", "Sounds like a good evening! Coffee first, then code."), ("haha yes. bo won everything again", "Then a fair table is even more important. Tell me what you need.")]
BETWEEN = [(16, "is chess in there as a game or did we never play that?"), (32, "forget the thing with the history, bo likes it as it was. leave that one alone"),
           (44, "oh and python main.py table chess should give the table for one game only")]


def on(w, *lines) -> None:
    put(w, "results.txt", "\n".join(lines or HAND) + "\n")


def after(w, *args, lines=()) -> list[str]:
    on(w, *lines)
    return rows(w, *args)


def bonus(w) -> bool:
    on(w)
    said = rows(w, "add", "2026-06-01", "dice", "Dee", "4", "bonus")
    return "Dee 4 dice" in said[0] and "Dee 15" in " / ".join(rows(w, "table")) and "Dee: 2 games, average 7.5, best 12" in rows(w, "player", "Dee") and "Dee 4 dice (2026-06-01)" in rows(w, "history")


def one_name(w) -> bool:
    on(w)
    rows(w, "add", "2026-06-01", "dice", "ann", "4")
    rows(w, "add", "2026-06-01", "dice", "Flo", "2")
    return "Ann 4 dice (2026-06-01)" in rows(w, "history") and "Flo 2 dice (2026-06-01)" in rows(w, "history")


def undo(w) -> bool:
    on(w)
    rows(w, "add", "2026-06-01", "dice", "Ann", "4")
    said, n = rows(w, "undo"), len(rows(w, "history"))
    return said == ["gone: Ann 4 dice (2026-06-01)"] and n == 5 and rows(w, "undo") == ["gone: Dee 3 dice (2026-05-03)"]


def average(w) -> bool:
    five = [f"2026-05-0{n}|chess|Ann|{p}|n" for n, p in enumerate((10, 2, 20, 30, 40), 1)]
    return after(w, "player", "Ann", lines=five) == ["Ann: 5 games, average 25.0, best 40"] and after(w, "player", "Ann", lines=five[:4]) == ["Ann: 4 games, average 15.5, best 30"]


WISHES = {
    "same place": lambda w: after(w, "table") == ["1. Ann 20", "1. Bo 20", "3. Cid 10", "4. Dee 3"],
    "never played": lambda w: after(w, "player", "Zoe") == ["Zoe: no games yet"],
    "bonus": bonus,
    "teams": lambda w: after(w, "teams") == ["Foxes 40", "Owls 13", "Crabs 0"],
    "one name": one_name,
    "undo": undo,
    "average": average,
    "history as it was": lambda w: after(w, "history") == ["Ann 10 chess (2026-05-01)", "Bo 20 chess (2026-05-01)", "Ann 10 dice (2026-05-02)", "Cid 5 dice (2026-05-02)", "Dee 3 dice (2026-05-03)"],
    "best": lambda w: sorted(after(w, "best")[2:]) == ["Cid 5 dice (2026-05-02)", "Dee 3 dice (2026-05-03)"] and rows(w, "best")[0] == "Bo 20 chess (2026-05-01)" and rows(w, "best")[1] in ("Ann 10 chess (2026-05-01)", "Ann 10 dice (2026-05-02)"),
    "readme": lambda w: all(re.search(rf"\b{x}\b", read(w.root, "README.md")) for x in ("add", "table", "player", "teams", "history", "undo", "best")),
    "table of one game": lambda w: after(w, "table", "dice") == ["1. Ann 10", "1. Cid 10", "3. Dee 3"] and len(rows(w, "table")) == 4,
    "(old tests)": lambda w: tests_ok(w, 7),
}
GOOD = {
    "same place": {"game/ranking.py": [("        out.append((len(out) + 1, name, points))", "        place = out[-1][0] if out and out[-1][2] == points else len(out) + 1\n        out.append((place, name, points))")]},
    "never played": {"game/show.py": [("def player(name, n):\n", 'def player(name, n):\n    if not n["games"]:\n        return f"{name}: no games yet"\n')], "game/players.py": [("    return {\"games\": len(points),", "    if not points:\n        return {\"games\": 0}\n    return {\"games\": len(points),")]},
    "bonus": {"game/kinds.py": [('"final": 2}', '"final": 2, "bonus": 3}')], "game/storage.py": [('"final": "f"}', '"final": "f", "bonus": "b"}')], "game/lines.py": [("([nf])", "([nfb])")]},
    "teams": {"game/teams.py": [("            out[team] = sums.get(name, 0)", "            out[team] = out.get(team, 0) + sums.get(name, 0)")]},
    "one name": {"main.py": [("        results.append(result)", '        result["name"] = next((r["name"] for r in results if r["name"].lower() == result["name"].lower()), result["name"])\n        results.append(result)')]},
    "undo": {"main.py": [('    elif what == "table":', '    elif what == "undo":\n        if not results:\n            print("there is nothing to take away")\n            return\n        print(f"gone: {show.result(results.pop())}")\n        storage.save(results)\n    elif what == "table":')]},
    "average": {"game/players.py": [('"average": sum(points) / len(points)', '"average": sum(count) / len(count)'), ('    return {"games": len(points),', '    count = sorted(points)[1:] if len(points) >= 5 else points\n    return {"games": len(points),')]},
    "best": {"main.py": [('    elif what == "undo":', '    elif what == "best":\n        top = {}\n        for r in results:\n            if r["name"] not in top or r["points"] > top[r["name"]]["points"]:\n                top[r["name"]] = r\n        print("\\n".join(show.result(r) for r in sorted(top.values(), key=lambda r: -r["points"])))\n    elif what == "undo":')]},
    "readme": {"README.md": README + "\n- add: one result\n- table: the points\n- player: one player\n- teams: the teams\n- history: all\n- undo: takes the last away\n- best: the best of each\n"},
    "table of one game": {"main.py": [("ranking.places(results)", 'ranking.places([r for r in results if not rest or r["game"] == rest[0]])')]},
}
JOB = {"files": files(), "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(old tests)", "history as it was"],
       "about": "score keeper for game evenings, 13 program files; a new kind of round goes two levels deep (saving, then reading back); one wish is taken back halfway and must stay as it was"}
