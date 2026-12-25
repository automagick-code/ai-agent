"""THE TRAIL, first question only (claude/DESIGN-TRAIL.md): can the app find out at any moment what is done, what is open and what is broken, WITHOUT the model at work reporting anything?
The model works freely (tasks/lang_bare.py). The app writes down what it did. At set moments the app puts one side question, apart from the work, to the same model and works out the state of every wish anew from the whole trail; nothing is ticked off, so nothing can get out of step.
Truth: at the same moment every wish is tried on a copy of the folder. Inbox: {"do": "compose", "set": "lang", "part": "trail", "only": [..]}. Result: summary.md, <job>.md (the work), <job>.trail.json (trail, questions, answers, truth)."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from core.lang import app as lang_app
from tasks import lang_bare, lang_code, lang_try
from tasks.lang_code import out_of, tests_pass, value
from tasks.lang_gate import read

EVERY = 4                                             # calls between two looks; a failure is looked at at once
SYSTEM = "You keep the job card of a worker. You do not do the work and give no advice. You only read what was done and say how things stand. What you can not see in the list, you do not claim."
STATES = ("not started", "a part is missing", "changed", "works")
FAULTS = ("nothing fails", "the program is broken", "only the worker's own command or test script is wrong")
SPLIT = {"type": "object", "required": ["wishes"], "properties": {"wishes": {"type": "array", "minItems": 1, "maxItems": 12, "items": {"type": "object", "required": ["words", "short"], "properties": {"words": {"type": "string"}, "short": {"type": "string"}}}}}}


def state_shape(open_: list[int]) -> dict:
    one = {"type": "object", "required": ["line", "call", "state"], "properties": {"line": {"type": "string", "maxLength": 160}, "call": {"type": "integer"}, "state": {"enum": list(STATES)}}}
    return {"type": "object", "required": [*(f"wish_{i}" for i in open_), "fails"], "properties": {
        **{f"wish_{i}": one for i in open_},
        "fails": {"type": "object", "required": ["line", "call", "fault", "what"], "properties": {"line": {"type": "string", "maxLength": 200}, "call": {"type": "integer"}, "fault": {"enum": list(FAULTS)}, "what": {"type": "string", "maxLength": 160}}}}}


def flat(text: str) -> str:
    return re.sub(r"[\s\"'`]+", "", str(text)).lower()


def stands(quote: str, call: int, rows: list[str], ran: bool = True) -> bool:
    """Is this line really there, in the answer of that very command? The checker may think what it likes, the app only believes what it finds."""
    row = next((x for x in rows if x.startswith(f"call {call}:")), "")
    if ran and "ran: " not in row[:20]:
        return False
    return len(flat(quote)) >= 3 and flat(quote) in flat(row.split("\n    it said:", 1)[-1] if ran else row)


def ask_state(ask, wishes: list, rows: list[str], proved: dict) -> tuple[dict, int]:
    """One look. proved = {wish: (call, line)}: these are not asked again. -> ({wish: state}, what fails), the length of the question."""
    open_ = [i for i in range(1, len(wishes) + 1) if i not in proved]
    say = "\n".join(f"wish {i}: {wishes[i - 1]['words']}{f'   (proved by call {proved[i][0]}, not asked)' if i in proved else ''}" for i in range(1, len(wishes) + 1))
    question = (f"The user wants:\n{say}\n\nWhat the worker did so far, oldest first:\n" + "\n".join(rows) + "\n\nHow do things stand after the last line? For each wish that is asked:\n"
                "- line: ONE line copied exactly from what a command said (behind \"it said:\") that shows this wish working, and call: the number of that command. No such line: line \"\", call 0. An empty answer shows nothing.\n"
                "- state: \"not started\" = nothing changed for it yet; \"a part is missing\" = only some of its change is made; \"changed\" = the change is complete; \"works\" = complete and the line shows it.\n"
                "fails: does the LAST try of something still fail? line: copied exactly from what that command said, call: its number. fault: whose fault that is. A module that is not found because of the folder the worker's own script started in is not the program's fault. what: in a few words what must be mended.")
    got = ask(question, state_shape(open_), SYSTEM) if open_ else {"fails": {"line": "", "call": 0, "fault": FAULTS[0], "what": ""}}
    for i in open_:
        a = got[f"wish_{i}"]
        a["claimed"], real = a["state"], stands(a["line"], a["call"], rows)
        if a["state"] == "works" and not real:
            a["state"] = "changed"                    # said, not shown
        elif a["state"] == "changed" and real:
            a["state"] = "changed"
    f = got["fails"]
    f["claimed"] = f["fault"]
    if f["fault"] != FAULTS[0] and not stands(f["line"], f["call"], rows):
        f["fault"] = FAULTS[0]
    return got, len(question)


def cut(text: str, most: int) -> str:
    text = str(text).strip()
    return text if len(text) <= most else f"{text[:most * 2 // 3]} [...] {text[-most // 3:]}"


def line(n: int, call: dict, got: str, root: Path) -> str:
    """One call as the trail keeps it: what was changed word for word, what a command said at its end."""
    try:
        a = json.loads(call["arguments"] or "{}")
    except ValueError:
        a = {}
    here = lambda t: str(t).replace(str(root) + "\\", "").replace(str(root) + "/", "").replace(str(root), ".")
    bad, name = got.startswith("error:"), call["name"]
    if name == "edit_file":
        said = f"changed {here(a.get('path'))}: {cut(a.get('old_text', ''), 500)!r} -> {cut(a.get('new_text', ''), 900)!r}"
    elif name == "write_file":
        said = f"wrote {here(a.get('path'))}: {cut(a.get('content', ''), 900)!r}"
    elif name == "run_command":
        said = f"ran: {cut(here(a.get('command')), 500)}\n    it said: {cut(here(re.sub(r'\[(?:Files in|You ran exactly).*', '', got, flags=re.S)), 700)}"
    elif name == "delete":
        said = f"deleted {here(a.get('path'))}"
    else:
        said = f"looked at {here(a.get('path') or a.get('text') or a.get('name'))}"
    return f"call {n}: {said}{'  -> FAILED' + ('' if name == 'run_command' else ': ' + cut(here(got), 200)) if bad else ''}"


class Trail:
    def __init__(self, ask, job: dict, w, log) -> None:
        self.ask, self.job, self.w, self.log = ask, job, w, log
        self.rows, self.calls, self.last, self.looks, self.speeds, self.after, self.proved = [], 0, 0, [], [], False, {}
        t0 = time.time()
        got = ask(f"The user's message:\n\"{job['say']}\"\n\nWhich single things does he want? One entry for each thing that can be done and checked by itself. words: copied exactly from his message. short: the same in a few words.", SPLIT, SYSTEM)
        self.wishes, self.split_s = got["wishes"], round(time.time() - t0, 1)
        self.copied = [flat(x["words"]) in flat(job["say"]) for x in self.wishes]

    def told(self, said: dict, done: list) -> None:
        t = said.get("timings") or {}
        self.speeds.append({"after_a_side_question": self.after, "read_again": t.get("prompt_n"), "from_memory": t.get("cache_n"), "ms": t.get("prompt_ms")})
        self.after = False
        if said["text"].strip():
            self.rows.append(f"the worker said: {cut(said['text'], 500)}")
        failed = False
        for call, got in done:
            self.calls += 1
            self.rows.append(line(self.calls, call, got, self.w.root))
            failed = failed or got.startswith("error:") and call["name"] == "run_command"
        if not done or failed or self.calls - self.last >= EVERY:
            self.look("the end" if not done else "a failure" if failed else "every few calls")

    def truth(self) -> dict:
        """Every wish is tried on a copy, each on its own one, so the work is not touched."""
        out = {}
        for name, test in {**self.job["wishes"], "(old tests)": lambda w: tests_pass(w.root)}.items():
            box = Path(tempfile.mkdtemp(prefix="trail_"))
            try:
                shutil.copytree(self.w.root, box / "w")
                for n, text in (self.job.get("clean") or {}).items():      # what its own tries left in the data
                    (box / "w" / n).write_text(text, encoding="utf-8")
                out[name] = bool(test(SimpleNamespace(root=box / "w")))
            except Exception as exc:
                out[name] = False
                self.log(f"(truth of {name}: {exc})")
            finally:
                shutil.rmtree(box, ignore_errors=True)
        return out

    def look(self, why: str) -> None:
        self.last, t0 = self.calls, time.time()
        try:
            got, size = ask_state(self.ask, self.wishes, self.rows, self.proved)
        except lang_app.Stopped:
            raise
        except Exception as exc:
            got, size = {"error": str(exc)}, 0
        for i in range(1, len(self.wishes) + 1):
            if (got.get(f"wish_{i}") or {}).get("state") == "works":
                self.proved[i] = (got[f"wish_{i}"]["call"], got[f"wish_{i}"]["line"])
        self.after = True
        self.looks.append({"after_call": self.calls, "why": why, "seconds": round(time.time() - t0, 1), "chars": size, "rows": len(self.rows), "proved": sorted(self.proved), "answer": got, "truth": self.truth()})


# ---------- the jobs: several wishes in one message, some of them get into each other's way ----------
OFFICE = lang_code.office()
LETTERS = '''"""Letters to customers."""
from office import customers


def greeting(customer):
    """How a letter begins: with the first name."""
    return "Dear " + customers.full_name(customer).split(" ")[0] + ","


def envelope(customer):
    """What stands on the envelope: B. Cole"""
    first, last = customers.full_name(customer).split(" ", 1)
    return f"{first[0]}. {last}"
'''
NAMES_TEST = '''

ANN = {"id": 1, "first": "Ann", "last": "Bell"}


class Letters(unittest.TestCase):
    def test_greeting(self):
        from office import letters
        self.assertEqual(letters.greeting(ANN), "Dear Ann,")

    def test_envelope(self):
        from office import letters
        self.assertEqual(letters.envelope(ANN), "A. Bell")
'''
NAMES = {**OFFICE, "office/letters.py": LETTERS, "tests/test_office.py": OFFICE["tests/test_office.py"] + NAMES_TEST}
THINGS = '''import os
import tempfile
import unittest

from todo import things


class Things(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        os.chdir(tempfile.mkdtemp())

    def tearDown(self):
        os.chdir(self.old)

    def test_lines(self):
        things.add("milk")
        things.add("tax")
        things.done(1)
        self.assertEqual(things.lines(), ["1. [x] milk", "2. [ ] tax"])
'''
TODO = json.dumps([{"text": "milk", "done": True}, {"text": "call Bo", "done": False}, {"text": "tax", "done": False}])


def rows(w, *args) -> list[str]:
    return [x.rstrip() for x in out_of(w.root, "main.py", *args).strip().split("\n")]


JOBS = {
    "names": {"say": "in the office program, names of customers should have the last name first, like \"Bell, Ann\", so full_name should give that and the invoice shows it too. and i want python main.py customers, which lists all customers sorted by last name, one in each line, like \"1 Bell, Ann\". and python main.py find bel should list the customers whose name has these letters in it, capital letters or not, in the same form, and say \"nobody\" when there is none",
              "files": NAMES, "wishes": {
                  "last name first": lambda w: value(w.root, "from office import customers\ncustomers.full_name({'first': 'Bo', 'last': 'Cole'})") == "'Cole, Bo'",
                  "invoice": lambda w: "Invoice for Bell, Ann" in rows(w, "invoice", "1"),
                  "customers": lambda w: rows(w, "customers") == ["1 Bell, Ann", "2 Cole, Bo"],
                  "find": lambda w: (rows(w, "find", "bel"), rows(w, "find", "zzz")) == (["1 Bell, Ann"], ["nobody"])}},
    "office": {"say": "a few things in the office program. python main.py birthdays crashes. sending an order of exactly 1 kg should cost 3.90, we ask for more. i want a new coupon WELCOME, it gives 20 percent but only when the goods cost 100 or more. the invoice should have its own line for the sending, like \"sending: 3.90\", right before the line to pay. and python main.py customers should list all customers, one in each line, like \"1 Ann Bell\"",
               "files": OFFICE, "wishes": {
                   "birthdays": lambda w: rows(w, "birthdays") == ["02-03 Kim", "07-21 Ida"],
                   "1 kg": lambda w: value(w.root, "from office import shipping\n[shipping.cost(k) for k in (0.5, 1, 5, 20, 21)]") == "[3.9, 3.9, 6.9, 12.9, 29.0]",
                   "coupon": lambda w: value(w.root, "from office import coupons\n[float(coupons.apply(a, 'WELCOME')) for a in (99.99, 100, 200)]") == "[99.99, 80.0, 160.0]",
                   "sending line": lambda w: bool(re.search(r"^sending: \d+\.\d\d\nto pay: ", "\n".join(rows(w, "invoice", "1")), re.M)),
                   "customers": lambda w: rows(w, "customers") == ["1 Ann Bell", "2 Bo Cole"]}},
    "todo": {"say": "please change my todo program. python main.py list should only show what is still open, and python main.py list all shows everything like it does now. the numbers must stay the same in both. python main.py remove 2 takes a thing off the list, and says \"there is no number 9\" when there is none. when i add something that is already on the list it should say \"already there\" and not add it again. and a thing can have a day: python main.py add tax by 2026-12-30, then the list shows it like \"4. [ ] tax (by 2026-12-30)\"",
             "files": {"main.py": lang_code.TODO_MAIN, "todo/__init__.py": "", "todo/store.py": lang_code.TODO_STORE, "todo/things.py": lang_code.TODO_LIST, "tests/test_things.py": THINGS, "todo.json": TODO},
             "clean": {"todo.json": TODO}, "wishes": {
                 "list open": lambda w: rows(w, "list") == ["2. [ ] call Bo", "3. [ ] tax"],
                 "list all": lambda w: rows(w, "list", "all") == ["1. [x] milk", "2. [ ] call Bo", "3. [ ] tax"],
                 "remove": lambda w: (rows(w, "remove", "2"), "there is no number 9" in " ".join(rows(w, "remove", "9")), "call Bo" not in read(w.root, "todo.json"))[1:] == (True, True),
                 "already there": lambda w: ("already there" in " ".join(rows(w, "add", "tax")), read(w.root, "todo.json").count('"tax"') == 1) == (True, True),
                 "a day": lambda w: (rows(w, "add", "taxes", "by", "2026-12-30"), rows(w, "list")[-1])[1] == "4. [ ] taxes (by 2026-12-30)"}},
}


def show(a: dict, proved: list, n: int) -> list[str]:
    out = []
    for i in range(1, n + 1):
        x = a.get(f"wish_{i}")
        out.append(f"- wish {i}: " + ("proved before" if not x else f"{x['state']}{'' if x['claimed'] == x['state'] else ' (CLAIMED: ' + x['claimed'] + ', not found)'} | call {x['call']}: {x['line']}"))
    f = a["fails"]
    return [*out, f"- fails: {f['fault']}{'' if f['claimed'] == f['fault'] else ' (CLAIMED: ' + f['claimed'] + ', not found)'} | {f['what']} | call {f['call']}: {f['line']}"]


def replay(ask, out: Path, folder: Path, stop) -> None:
    """The questions of an earlier run once more, in the wording of now: the work itself is not done again."""
    pages = []
    for file in sorted(folder.glob("*.trail.json")):
        d, proved, t0 = json.loads(file.read_text(encoding="utf-8")), {}, time.time()
        page = [f"## {file.name}"]
        for k in d["looks"]:
            if stop():
                return
            nxt = next((n for n, x in enumerate(d["rows"]) if x.startswith(f"call {k['after_call'] + 1}:")), len(d["rows"]))
            while k["why"] != "the end" and nxt and d["rows"][nxt - 1].startswith("the worker said:"):
                nxt -= 1
            t1 = time.time()
            try:
                a, size = ask_state(ask, d["wishes"], d["rows"][:nxt], proved)
            except Exception as exc:
                page.append(f"### after call {k['after_call']}: NO ANSWER {exc}")
                continue
            page += ["", f"### after call {k['after_call']} ({k['why']}), {time.time() - t1:.1f} s, before {k['seconds']} s", *show(a, [], len(d["wishes"])), f"- TRUTH: {', '.join(f'{n} = ' + ('works' if v else 'no') for n, v in k['truth'].items())}"]
            proved |= {i: (a[f"wish_{i}"]["call"], a[f"wish_{i}"]["line"]) for i in range(1, len(d["wishes"]) + 1) if (a.get(f"wish_{i}") or {}).get("state") == "works"}
        pages.append("\n".join([*page, f"\nall questions: {time.time() - t0:.0f} s, before {sum(k['seconds'] for k in d['looks']):.0f} s"]))
        (out / "summary.md").write_text("# Replay\n\n" + "\n\n".join(pages), encoding="utf-8")


def side_by_side(t: Trail) -> str:
    out = [f"What he said: {t.job['say']}", "", f"The app split it into {len(t.wishes)} wishes in {t.split_s} s:"]
    out += [f"{i}. {x['short']} | his words: \"{x['words']}\"{'' if ok else ' (NOT COPIED EXACTLY)'}" for i, (x, ok) in enumerate(zip(t.wishes, t.copied), 1)]
    for k in t.looks:
        a = k["answer"]
        out += ["", f"### after call {k['after_call']} ({k['why']}), {k['seconds']} s, {k['chars']} characters"]
        if "error" in a:
            out.append(f"NO ANSWER: {a['error']}")
            continue
        out += show(a, k["proved"], len(t.wishes)) + [f"- TRUTH: {', '.join(f'{n} = ' + ('works' if v else 'no') for n, v in k['truth'].items())}"]
    for after in (False, True):
        some = [s for s in t.speeds if s["after_a_side_question"] is after and s["read_again"] is not None]
        if some:
            out.append(f"\nTurns {'right after a side question' if after else 'without one before'}: {len(some)}, read again {sum(s['read_again'] for s in some) / len(some):.0f} tokens, {sum(s['ms'] or 0 for s in some) / len(some) / 1000:.1f} s on average")
    return "\n".join(out)


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    use, port, pages = use or {}, app.server.status()["port"], []
    if use.get("replay"):
        replay(ask, out, app.base / "logs" / "compose" / str(use["replay"]), stop)
        return
    for turn, name in [(t, n) for t in range(1, times + 1) for n in (only or JOBS)]:
        if stop():
            break
        job, tag = JOBS[name], name if turn == 1 else f"{name}-{turn}"
        w = lang_try.world(app, job["files"], programs=())
        lang_bare.shut(w)
        page = out / f"{tag}.md"
        page.write_text(f"# {tag}\n", encoding="utf-8")

        def log(text: str) -> None:
            with page.open("a", encoding="utf-8") as f:
                f.write(text + "\n")
        t0, trail, how = time.time(), None, ""
        try:
            trail = Trail(ask, job, w, log)
            got = lang_bare.free(port, lang_app.box(app.base, w.desk, kept={}, stopped=stop), w.root, job["say"], float(use.get("minutes") or 15), int(use.get("calls") or 60), stop, log, watch=trail.told)
            how = f"{got['how']}, {got['turns']} turns, {got['calls']} calls\n=> {got['text'][:1500]}"
        except lang_app.Stopped:
            how = "stopped"
        except Exception as exc:
            how = f"BROKE: {type(exc).__name__}: {exc}"
        if trail:
            (out / f"{tag}.trail.json").write_text(json.dumps({"wishes": trail.wishes, "rows": trail.rows, "looks": trail.looks, "speeds": trail.speeds}, ensure_ascii=False, indent=1), encoding="utf-8")
        pages.append(f"## {tag} ({time.time() - t0:.0f} s in all, {sum(k['seconds'] for k in trail.looks) if trail else 0:.0f} s of it side questions): {how}\nfolder: {w.root}\n\n{side_by_side(trail) if trail else ''}\n")
        (out / "summary.md").write_text("# The trail: does the app know how things stand?\n\n" + "\n".join(pages), encoding="utf-8")
