"""Who is tried next in the model race: benchmark numbers from the makers' pages (core/race_marks.py) and the order made of them (core/race_chance.py). No internet."""
import tempfile
import time
import unittest
from unittest import mock

from core import hf, race_chance, race_marks

NEW = """# Qwen5-35B-A3B
| Benchmark | Qwen4-35B-A3B | **Qwen5-35B-A3B** | Qwen5-35B-A3B (no tools) | GPT-X | Qwen5-35B-A3B-Base |
|---|---|---|---|---|---|
| SWE-bench Verified | 62.0 | **69.0** | - | 80.1 | 12 |
| SWE-bench Pro | 40 | 44 | | 50 | 3 |
| Terminal-Bench 2.0 | 41.5 | 0.52 | 50.0 | 1400 | 9 |
| Our favourite color | 1 | 99 | 99 | 99 | 9 |
"""
OLD = """<table><tr><th>Benchmark</th><th>Qwen4 35B A3B</th></tr><tr><td colspan="2">Coding</td></tr>
<tr><td>SWE-bench Verified</td><td><b>62.0</b></td></tr><tr><td>GPQA Diamond</td><td>80</td></tr></table>"""


class Marks(unittest.TestCase):
    def by(self, text, model, data=None):
        return {(m["name"], m["setting"]): m["value"] for m in race_marks.of_page(text, model, data)}

    def test_only_its_own_column(self):
        self.assertEqual(self.by(NEW, "unsloth/Qwen5-35B-A3B-GGUF"), {("SWE-bench Verified", ""): 69.0, ("SWE-bench Pro", ""): 44.0, ("Terminal-Bench 2.0", "no tools"): 50.0})
        self.assertEqual(self.by(OLD, "Qwen/Qwen4-35B-A3B"), {("SWE-bench Verified", ""): 62.0, ("GPQA Diamond", ""): 80.0})
        self.assertEqual(self.by(NEW, "x/Muse-9B"), {})

    def test_a_line_for_each_model_and_two_columns(self):
        self.assertEqual(self.by("| Model | HumanEval | IFEval |\n|---|---|---|\n| Muse-9B | 88.1% | 90 |\n| Other-9B | 1 | 2 |", "x/Muse-9B"), {("HumanEval", ""): 88.1, ("IFEval", ""): 90.0})
        self.assertEqual(self.by("| Benchmark | Score |\n|---|---|\n| MBPP | 71 |", "x/Muse-9B"), {("MBPP", ""): 71.0})
        self.assertEqual(self.by("| Benchmark | Old one |\n|---|---|\n| MBPP | 71 |", "x/Muse-9B"), {})

    def test_two_numbers_for_one_name_do_not_count(self):
        t = "| Benchmark | Score |\n|---|---|\n| MBPP | 71 |\n"
        self.assertEqual(self.by(t + "\ntext\n" + t.replace("71", "75"), "x/Muse-9B"), {})

    def test_model_index(self):
        data = {"model-index": [{"name": "x", "results": [{"dataset": {"name": "MMLU-Pro", "config": "5-shot"}, "metrics": [{"type": "accuracy", "value": 61.2}, {"type": "loss", "value": 3}]}, None, {"dataset": "odd"}]}]}
        self.assertEqual(self.by("", "x/y", data), {("MMLU-Pro", "5-shot"): 61.2})

    def test_the_same_name_and_the_same_setting(self):
        k = race_marks.key
        self.assertEqual(k("SWE-Bench Verified (%)"), k("swe bench verified"))
        for other in ("SWE-bench Pro", "SWE-bench", "SWE-bench Verified v2"):
            self.assertNotEqual(k("SWE-bench Verified"), k(other))
        self.assertNotEqual(k("AIME", "no tools"), k("AIME"))
        self.assertEqual([race_marks.kind(x) for x in ("Terminal-Bench 2.0", "SWE-bench Pro", "IFEval", "GPQA", "Color")], ["tools and long jobs", "coding", "writing and following instructions", "thinking", ""])

    def test_no_answer_is_not_kept(self):
        with tempfile.TemporaryDirectory() as base:
            with mock.patch.object(hf, "_open", side_effect=ValueError("Hugging Face did not answer: x")):
                self.assertEqual(race_marks.of(base, "a/b")["marks"], [])
            self.assertEqual(race_marks._store(base).load(), {})


class Chance(unittest.TestCase):
    now = time.mktime(time.strptime("2026-12-28", "%Y-%m-%d"))

    def rate(self, repo, text="", made="2026-09-01", **more):
        return race_chance.rate({"repo": repo, "made": made, **more}, {"marks": race_marks.of_page(text, repo)}, {"Qwen4-35B-A3B": race_marks.of_page(OLD, "Qwen/Qwen4-35B-A3B")}, self.now)

    def test_newer_and_higher(self):
        points, why = self.rate("unsloth/Qwen5-35B-A3B-GGUF", NEW, "2026-12-20")
        self.assertEqual(why, "A newer generation of your Qwen4-35B-A3B, and 7 points higher on SWE-bench Verified than your Qwen4-35B-A3B (coding)")
        low, said = self.rate("x/Muse-9B-GGUF", "| Benchmark | Score |\n|--|--|\n| SWE-bench Verified | 30 |")
        self.assertIn("lower", said)
        none, honest = self.rate("x/Muse-9B-GGUF")
        self.assertIn("no benchmark numbers", honest)
        self.assertGreater(points, none)
        self.assertGreater(none, low)
        self.assertGreater(self.rate("x/Muse-9B-GGUF", made="2026-12-20")[0], none)      # newer ones first

    def test_other_benchmarks_are_not_compared(self):
        self.assertIn("can be compared", self.rate("x/Muse-9B-GGUF", "| Benchmark | Score |\n|--|--|\n| SWE-bench Pro | 99 |")[1])

    def test_generation(self):
        g = race_chance.generation
        self.assertEqual([g(x) for x in ("Qwen4-35B-A3B", "Gemma-4-12B-it", "gpt-oss-20b", "Nemotron-Labs-Cascade-3-30B-A3B", "Qwen3.6-27B")], [("qwen", 4), ("gemma", 4), None, ("nemotron-labs-cascade", 3), ("qwen", 3.6)])


if __name__ == "__main__":
    unittest.main()
