"""core/modelpage.py on excerpts of real model cards (tests/pages, see README.txt there)."""
import unittest
from pathlib import Path
from unittest import mock

from core import catalog, configurator, llama_builds, modelpage, modelpage_ask
from tests.test_speed import SPECS

PAGES = Path(__file__).with_name("pages")


def card(repo):
    path = PAGES / (repo.replace("/", "__") + ".md")
    if not path.is_file():
        raise ValueError("Hugging Face: HTTP 404")
    return path.read_text(encoding="utf-8")


def read(repo):
    return modelpage.read(repo, SPECS, card)


def flags(config):
    return {s["flag"]: s["value"] for s in config["settings"]}


class Cards(unittest.TestCase):
    def test_several_sets_stay_apart(self):
        got = [c for c in read("unsloth/Qwen3.5-35B-A3B-GGUF")["configs"] if c["kind"] == "list"]
        self.assertEqual([(flags(c)["--temp"], flags(c)["--top-p"], flags(c)["--presence-penalty"]) for c in got],
                         [("1.0", "0.95", "1.5"), ("0.6", "0.95", "0.0"), ("0.7", "0.8", "1.5"), ("1.0", "1.0", "2.0")])
        self.assertIn("precise coding", got[1]["title"])

    def test_one_value_per_line_is_one_set(self):
        got = read("google/gemma-4-26B-A4B-it")
        self.assertEqual(got["pages"][0]["label"], "official")
        self.assertEqual(flags([c for c in got["configs"] if c["kind"] == "list"][0]), {"--temp": "1.0", "--top-p": "0.95", "--top-k": "64"})

    def test_names_written_together(self):
        got = read("Qwen/Qwen3-30B-A3B-GGUF")["configs"]
        self.assertEqual(flags(got[1]), {"--temp": "0.7", "--top-p": "0.8", "--top-k": "20", "--min-p": "0", "--presence-penalty": "1.5"})

    def test_mtp_command(self):
        got = [c for c in read("wang-yang/Ornith-1.0-35B-MTP-GGUF")["configs"] if c["kind"] == "command"][0]
        self.assertEqual(flags(got), {"--gpu-layers": "99", "--ctx-size": "32768", "--spec-type": "draft-mtp", "--spec-draft-n-max": "1"})
        self.assertEqual(got["label"], "community")

    def test_flags_of_another_build_are_refused_with_the_reason(self):
        got = read("offmonreal/Ornith-1.0-35B-MaxQuality-iMatrix-GGUF")["configs"]
        bad = [s for s in got[0]["settings"] if s["problem"]]
        self.assertEqual({(s["flag"], s["value"]) for s in bad}, {("--cache-type-k", "turbo3"), ("--cache-type-v", "turbo3")})
        self.assertEqual([c["kind"] for c in got if "SWE-Bench" in c["settings"][0]["line"]], ["benchmark"])

    def test_the_weather_is_no_temperature(self):
        self.assertEqual(modelpage.find('```python\nresult = {"temperature": 22, "unit": "celsius"}\n```', SPECS), [])

    def test_the_same_number_written_otherwise_is_not_offered(self):
        idea = [{"flag": "--temp", "value": "0.6", "why": "x"}]
        entries = catalog.settings(catalog.load())
        temp = next(e["id"] for e in entries if e["flag"] == "--temp")
        self.assertEqual(configurator.check(idea, entries, [], {temp: ".6"}, [])[0], [])
        self.assertEqual(len(configurator.check(idea, entries, [], {temp: ".7"}, [])[0]), 1)

    def test_which_program_has_the_flag(self):
        both = [{"used": True, "exe": "a/x", "source": "official", "tag": "b1"}, {"used": False, "exe": "b/x", "source": "unsloth", "tag": "u2"}]
        with mock.patch.object(llama_builds, "installed", return_value=both), mock.patch.object(llama_builds.flagcheck, "known", return_value=({"--ple": {}}, "")):
            self.assertIn("Unsloth u2", llama_builds.who_has(".", "a/x", ["--ple"]))
            self.assertIn("No other build", llama_builds.who_has(".", "a/x", ["--other"]))
            self.assertEqual(llama_builds.who_has(".", "a/x", []), "")

    def test_other_programs_are_left_alone(self):
        got = read("mistralai/Devstral-Small-2-24B-Instruct-2512")["configs"]
        self.assertEqual([flags(c) for c in got if c["kind"] != "info"], [{"--temp": "0.15"}])
        self.assertEqual(read("bartowski/Qwen_Qwen3-30B-A3B-GGUF")["configs"], [])
        cmds = [c for c in read("unsloth/Ornith-1.0-35B-GGUF")["configs"] if c["kind"] == "command"]
        self.assertEqual([flags(c) for c in cmds], [{"--ctx-size": "262144"}])

    def test_the_base_model_page_is_read_too(self):
        pages = {"x/A-GGUF": "---\nbase_model: maker/A\n---\ntext", "maker/A": "---\nbase_model:\n- maker/A-Base\n---\ntemperature=0.6, top_p=0.9"}
        got = modelpage.read("x/A-GGUF", SPECS, pages.__getitem__)
        self.assertEqual([(p["repo"], p["label"]) for p in got["pages"]], [("x/A-GGUF", "community"), ("maker/A", "official")])
        self.assertEqual((got["configs"][0]["page"], got["configs"][0]["label"]), ("maker/A", "official"))

    def test_every_value_stands_in_its_line(self):
        n = 0
        for path in PAGES.glob("*.md"):
            text = path.read_text(encoding="utf-8")
            for c in modelpage.find(text, SPECS):
                for s in c["settings"]:
                    n += 1
                    self.assertTrue(modelpage_ask.stands_in_line(s), s)
                    self.assertEqual(text.split("\n")[s["number"] - 1].strip(), s["line"])
        self.assertGreater(n, 40)

    def test_offered_through_the_same_check_as_other_suggestions(self):
        entries = catalog.settings(catalog.load())
        cfg = [c for c in read("wang-yang/Ornith-1.0-35B-MTP-GGUF")["configs"] if c["kind"] == "command"][0]
        rows, _bad = configurator.check(modelpage.ideas(cfg), entries, [], {}, [])
        self.assertEqual({r["key"]: r["value"] for r in rows}, {"gpu_layers": 99, "spec_type": "draft-mtp", "spec_draft_n_max": 1})
        self.assertIn("line 18", [r for r in rows if r["key"] == "spec_type"][0]["source"])


class Ask(unittest.TestCase):
    def setUp(self):
        self.configs = read("unsloth/Qwen3.5-35B-A3B-GGUF")["configs"]

    def test_question_is_short_and_numbered(self):
        q = modelpage_ask.question(self.configs, {"vram_gb": 12, "ram_gb": 32, "model_gb": 21, "moe": True})
        self.assertLess(len(q), 2000)
        self.assertIn("precise coding: --temp 0.6", q)

    def test_only_numbers_from_the_list_count(self):
        coding = next(c["id"] for c in self.configs if "precise" in c["title"])
        general = next(c["id"] for c in self.configs if "Thinking, general" in c["title"])
        got = modelpage_ask.check_answer(f'Sure!\n{{"pick": [{coding}, 99, {general}], "why": "code", "temp": 0.1}}', self.configs)
        self.assertEqual([c["id"] for c in got["pick"]], [coding])
        self.assertEqual(len(got["dropped"]), 2)
        self.assertEqual(modelpage_ask.check_answer("I would use temperature 0.3.", self.configs)["pick"], [])

    def test_a_value_that_is_not_on_the_page_is_dropped(self):
        c = next(c for c in self.configs if "precise" in c["title"])
        c = dict(c, settings=[dict(c["settings"][0], value="0.3")])
        got = modelpage_ask.check_answer(json_pick(c["id"]), [c])
        self.assertEqual(got["pick"][0]["settings"], [])


def json_pick(n):
    return '{"pick": [%d], "why": "x"}' % n


if __name__ == "__main__":
    unittest.main()
