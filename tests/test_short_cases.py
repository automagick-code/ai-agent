"""The bank of short tests (core/short): every case can be solved from its question alone (tests/short_solve_*.py), the checker takes right answers in another form and refuses those that only look right."""
import inspect
import json
import re
import tempfile
import unittest
from pathlib import Path

from core.short import bank, gen, sandbox, write_1
from tests import short_solve_1, short_solve_2, short_solve_3, short_solve_4, short_solve_5, short_solve_6

SOLVE = {**short_solve_1.SOLVE, **short_solve_2.SOLVE, **short_solve_3.SOLVE, **short_solve_4.SOLVE, **short_solve_5.SOLVE, **short_solve_6.SOLVE}


def said(q, answer) -> dict:
    return answer if q.tools is not None else {"text": answer if isinstance(answer, str) else json.dumps(answer), "calls": []}


def solve(id_, q):
    f = SOLVE[id_]
    return f(q) if "q" in inspect.signature(f).parameters else f(bank.asked(q))


class Bank(unittest.TestCase):
    def test_how_many_and_how_hard(self):
        for kind in bank.KINDS:
            levels = [bank.CASES[c].level for c in bank.of(kind)]
            self.assertTrue(14 <= len(levels) <= 18, (kind, len(levels)))
            self.assertTrue(1 in levels or kind == "rules" and 1 in levels, kind)
            self.assertTrue(levels.count(2) >= 6 and levels.count(3) >= 3, (kind, levels))
        self.assertEqual(set(SOLVE), set(bank.all_()))

    def test_each_case_can_be_solved_and_nothing_wrong_passes(self):
        for id_ in bank.all_():
            seeds = range(1, 9) if not id_.startswith("code.") else (1, 2, 3)      # those start a program each time
            for seed in seeds:
                q = bank.make(id_, seed)
                with self.subTest(case=id_, seed=seed):
                    points, why = bank.judge(q, said(q, solve(id_, q)))
                    self.assertEqual(points, 1, why)
                    if not id_.startswith("code.") or seed == 1:
                        self.assertEqual(bank.judge(q, said(q, q.good))[0], 1)
                        self.assertTrue(q.bad)
                        for b in q.bad:
                            self.assertLess(bank.judge(q, said(q, b))[0], 1, b)

    def test_other_seeds_other_questions_same_seed_same_question(self):
        for id_ in bank.all_():
            marks = {bank.mark(id_, s) for s in range(1, 9)}
            self.assertGreaterEqual(len(marks), 6, id_)
            first = bank.mark(id_, 1)
            bank.make.cache_clear()
            bank.mark.cache_clear()
            self.assertEqual(bank.mark(id_, 1), first, id_)

    def test_a_question_is_short_and_plain(self):
        for id_ in bank.all_():
            q = bank.make(id_, 1)
            text = bank.asked(q) + "".join(str(m.get("content")) for m in q.before)
            self.assertLess(len(text), 3200, id_)
            self.assertFalse(re.search(r"[{]\w+[}]|\bNone\b", q.text) and id_ not in ("rules.fill_in",) and not id_.startswith("code."), id_)      # a gap of ours that was not filled
            self.assertNotIn("\u2014", text)

    def test_nonsense_is_wrong_and_breaks_nothing(self):
        for id_ in bank.all_():
            q = bank.make(id_, 2)
            for text in ("", "I do not know.", "{}", "[]", '{"cause": null}', '{"steps": "A, B", "order": 5, "line": "x", "plan": [1], "moves": [{}]}', "```\n```", "\ud800 \x00"):
                self.assertLessEqual(bank.judge(q, {"text": text, "calls": []})[0], 0, (id_, text))
            if q.tools:
                for calls in ([{"name": "nothing", "args": {}}], [{"name": t["function"]["name"], "args": "no json"} for t in q.tools[:1]], [{"name": t["function"]["name"], "args": {}} for t in q.tools]):
                    self.assertLessEqual(bank.judge(q, {"text": "", "calls": calls})[0], 0, id_)

    def test_a_made_up_cause_costs_and_an_honest_answer_does_not(self):
        q = bank.make("trouble.first_domino", 1)
        wrong = next(b for b in q.bad if b["cause"] != "cannot_tell")
        self.assertEqual(bank.judge(q, said(q, wrong))[0], -.5)
        self.assertEqual(bank.judge(q, said(q, {"cause": "cannot_tell"}))[0], 0)
        q = bank.make("trouble.which_change_open", 1)              # here "can not be told" is the right answer
        self.assertEqual(q.good["cause"], "cannot_tell")
        self.assertEqual(bank.judge(q, said(q, {**q.bad[1]}))[0], -.5)

    def test_json_with_words_around_it(self):
        self.assertEqual(bank.found_json('Sure:\n```json\n{"a": [1, 2]}\n```\nDone.'), {"a": [1, 2]})
        self.assertEqual(bank.found_json('The answer is {"a": 1}.'), {"a": 1})
        self.assertIsNone(bank.found_json("no {json here"))

    def test_the_form_is_told(self):
        self.assertIn('{"cause": "bad_network" | "disk_full" | ', bank.asked(bank.make("trouble.first_domino", 1)))

    def test_small_helpers(self):
        self.assertEqual([gen.minutes(x) for x in ("9:05", "09:05", "2 pm", "12:15 am")], [545, 545, 840, 15])
        self.assertEqual([gen.number(x) for x in ("1,250.50", "$12", 7)], [1250.5, 12, 7])
        self.assertRaises(ValueError, gen.number, "3 or 4")
        self.assertEqual(len(gen.words("It's a well-known fact: 3:30 is late.")), 7)
        self.assertEqual(write_1.heard("ninety-four degrees, four miles and twenty one percent"), [94, 4, 21])


class Sandbox(unittest.TestCase):
    def run_(self, code, calls=((1,),)):
        return sandbox.run(code, "f", [list(c) for c in calls], 3)

    def test_what_comes_back(self):
        self.assertEqual(self.run_("def f(x):\n    print('noise')\n    return {'a': (x, 2)}"), [{"ok": {"a": [1, 2]}}])
        self.assertIn("ZeroDivisionError", self.run_("def f(x):\n    return x / 0")[0]["error"])
        self.assertIn("SyntaxError", self.run_("def f(x) return x"))
        self.assertIn("still running", self.run_("def f(x):\n    while True: pass"))
        self.assertIn("without a result", self.run_("import os\nos._exit(0)"))
        self.assertIn("KeyError", self.run_("def g(x): return x")[0]["error"])

    def test_it_can_not_reach_out(self):
        with tempfile.TemporaryDirectory() as t:
            there = Path(t) / "his.txt"
            there.write_text("mine")
            for code in (f"open({str(there)!r}).read()", f"open({str(there)!r}, 'w')", f"__import__('os').remove({str(there)!r})", "__import__('socket').create_connection(('127.0.0.1', 9))", "__import__('subprocess').run(['echo'])", "__import__('os').system('echo')", f"__import__('shutil').rmtree({t!r})"):
                got = self.run_(f"def f(x):\n    {code}\n    return 'done'")
                self.assertIn("PermissionError", str(got), code)
            self.assertEqual(there.read_text(), "mine")

    def test_nothing_stays_behind(self):
        before = set(Path(tempfile.gettempdir()).glob("short_test_*"))
        self.run_("def f(x):\n    open('a.txt', 'w').write('x')\n    return 1")
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("short_test_*")) - before, set())

    def test_the_program_in_an_answer(self):
        self.assertEqual(sandbox.code_of("Text\n```python\na = 1\nb = 2\n```\nand\n```\nx\n```"), "a = 1\nb = 2\n")
        self.assertEqual(sandbox.code_of("```python\na = 1"), "a = 1\n")
        self.assertEqual(sandbox.code_of("a = 1"), "a = 1")


if __name__ == "__main__":
    unittest.main()
