"""Settings from a model's finished pages: tables, sentences, guides, pictures (core/pagetables, pagebook, pagepics; web/api_modelpage, api_modelpics)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import modelpage_ask, pagebook, pagepics, pageread, pagetables
from core.app import App
from tests import page_site
from tests.helpers import make_gguf
from tests.test_speed import HELP, SPECS
from web import api

SITE = Path(__file__).parent / "pages" / "site"
SNAPS = json.loads((SITE / "snapshots.json").read_text(encoding="utf-8"))
REPO = page_site.REPO
GUIDE = "https://docs.unsloth.ai/models/qwen3.5-how-to-run"


def snap(browser, url, repo=""):
    if url not in SNAPS:
        raise ValueError("no such page")
    got = json.loads(json.dumps(SNAPS[url]))
    for p in got["pictures"]:
        p["file"] = str(SITE / p["file"])
    return got


def readme(repo):
    if repo == REPO:
        return page_site.README
    raise ValueError("HTTP 404")


def flags(c):
    return {s["flag"]: s["value"] for s in c["settings"]}


class Tables(unittest.TestCase):
    def one(self, text):
        return pagetables.tables(text, SPECS)[0]

    def test_a_row_is_one_set(self):
        got = self.one("## Best\n| Mode | temperature | top_p | Notes |\n|---|---|---|---|\n| Thinking | 0.6 | 0.95 | x |\n| Chat | 0.7 | - | y |")
        self.assertEqual([flags(c) for c in got], [{"--temp": "0.6", "--top-p": "0.95"}, {"--temp": "0.7"}])
        self.assertIn("Thinking", got[0]["title"])
        self.assertTrue(all(modelpage_ask.stands_in_line(s) for c in got for s in c["settings"]))

    def test_a_column_is_one_set(self):
        got = self.one("## Use\n| Parameter | 12 GB | 24 GB |\n|---|---|---|\n| `--n-cpu-moe` | 34 | 0 |\n| Context length | 32K | 131,072 |\n| KV cache | q8_0 | f16 |")
        self.assertEqual(flags(got[0]), {"--n-cpu-moe": "34", "--ctx-size": "32768", "--cache-type-k": "q8_0", "--cache-type-v": "q8_0"})
        self.assertEqual((got[1]["title"], flags(got[1])["--ctx-size"]), ("Use: 24 GB", "131072"))

    def test_nothing_is_guessed(self):
        got = self.one("## MTP\n| GPU | draft n-max | temperature |\n|---|---|---|\n| a | 2-4 | ~0.7 |\n| b | ? | |\n| c | unreadable | 0.5? |\n| d | 2 to 4 | 1.0 |")
        self.assertEqual([flags(c) for c in got], [{"--temp": "1.0"}])

    def test_a_table_of_scores_is_no_setting(self):
        self.assertEqual(self.one("## Speed\n| Mode | tok/s | Speedup |\n|---|---|---|\n| draft-mtp n_max=1 | 83.8 | 1.26 |"), [])

    def test_old_words_are_translated_and_said(self):
        got = pagetables.find("## MTP\n```\nllama-server --spec-type draft-mtp --draft-max 5 --no-mmap\n```", SPECS)[0]
        self.assertEqual(flags(got), {"--spec-type": "draft-mtp", "--spec-draft-n-max": "5", "--load-mode": "none"})
        self.assertEqual([s.get("was") for s in got["settings"]], [None, "--draft-max", "--no-mmap"])
        self.assertFalse([s for s in got["settings"] if s["problem"]])
        self.assertTrue(all(modelpage_ask.stands_in_line(s) for s in got["settings"]))

    def test_sentences_about_drafting(self):
        self.assertEqual(flags(pagetables.find("## MTP\nWe suggest setting draft n-max to 2 for this model.", SPECS)[0]), {"--spec-draft-n-max": "2"})
        self.assertEqual(pagetables.find("## Prizes\nThe n-max of 3 is unrelated.", SPECS), [])
        kinds = [s["kind"] for s in pagetables.says("## MTP\nMTP is built in. No separate draft model is needed.\n\n## Eagle\nDownload the draft model Qwen3.5-Eagle3.gguf first.\n\nvLLM: num_speculative_tokens: 2")]
        self.assertEqual(kinds, ["none", "needs", "other"]) if len(kinds) == 3 else self.assertEqual(kinds, ["none", "none", "needs"])


class Books(unittest.TestCase):
    def setUp(self):
        self.book = pagebook.gather(REPO, SPECS, object(), readme=readme, read=snap)

    def test_which_pages(self):
        self.assertEqual([(p["repo"], p["label"]) for p in self.book.pages],
                         [(REPO, "community"), ("docs.unsloth.ai/models/qwen3.5-how-to-run", "guide"), ("Qwen/Qwen3.5-35B-A3B", "official")])

    def test_sets_stay_apart_with_their_place(self):
        by = {c["title"]: c for c in self.book.configs}
        self.assertEqual(flags(by["MTP in llama.cpp: 12 GB cards"])["--spec-draft-n-max"], "2")
        self.assertEqual(flags(by["MTP in llama.cpp: 24 GB cards"])["--spec-draft-n-max"], "4")
        self.assertEqual(by["MTP in llama.cpp: 12 GB cards"]["url"], GUIDE)
        self.assertIn("no separate draft model", self.book.says[0]["line"])

    def test_the_picture_is_kept_and_logo_and_badge_are_not(self):
        self.assertEqual([p["alt"] for p in self.book.pictures], ["MTP settings by GPU"])
        self.assertEqual(self.book.pictures[0]["heading"], "Speculative decoding (MTP)")

    def test_a_page_that_does_not_open_falls_back_to_its_text(self):
        def fail(*a):
            raise ValueError("no net")
        book = pagebook.gather(REPO, SPECS, object(), readme=lambda r: "## Use\n`llama-server --temp 0.6 --top-k 20`", read=fail)
        self.assertEqual(flags(book.configs[0]), {"--temp": "0.6", "--top-k": "20"})
        self.assertIn("text file was read instead", book.notes[0])

    def test_the_page_the_user_looks_at_is_read_too(self):
        book = pagebook.gather("Qwen/Qwen3.5-35B-A3B", SPECS, object(), GUIDE, readme=readme, read=snap)
        self.assertIn((GUIDE, "the page you had open"), [(p["url"], p["label"]) for p in book.pages])

    def test_guides_are_about_this_model(self):
        links = [{"url": "https://unsloth.ai/docs/get-started/install", "text": "install"}, {"url": "https://unsloth.ai/docs/models/qwen3.5", "text": "Read our guide"},
                 {"url": "https://unsloth.ai/docs/models/gemma-4", "text": "Gemma"}]
        self.assertEqual(pageread.guides(links, REPO, "https://huggingface.co/" + REPO), ["https://unsloth.ai/docs/models/qwen3.5"])


PIC = {"file": "x.png", "heading": "MTP", "alt": ""}
TABLE = {"kind": "table", "title": "t", "header": ["GPU", "n-cpu-moe", "draft n-max"], "rows": [["12 GB", "34", "2"], ["24 GB", "?", "4"], ["broken", "1"]],
         "settings": [{"name": "min_p", "value": "0.01", "for": ""}, {"name": "colour", "value": "3", "for": ""}]}


class Pictures(unittest.TestCase):
    def read(self, first, second):
        answers = [first, second]
        return pagepics.read(1, PIC, SPECS, lambda port, file, question: json.loads(json.dumps(answers.pop(0))))

    def test_only_what_is_readable(self):
        got = self.read(TABLE, TABLE)
        self.assertEqual([flags(c) for c in got["sets"]], [{"--n-cpu-moe": "34", "--spec-draft-n-max": "2"}, {"--spec-draft-n-max": "4"}, {"--min-p": "0.01"}])
        self.assertTrue(all(s["line"] == "read from a picture: please check" and not s["problem"] for c in got["sets"] for s in c["settings"]))

    def test_a_value_read_differently_is_not_offered(self):
        other = dict(TABLE, rows=[["12 GB", "84", "2"], ["24 GB", "?", "4"]])
        first = self.read(TABLE, other)["sets"][0]["settings"]
        self.assertIn("read differently the second time (84)", first[0]["problem"])
        self.assertEqual(first[1]["problem"], "")

    def test_unreadable_gives_nothing(self):
        got = self.read(dict(TABLE, kind="unreadable"), TABLE)
        self.assertEqual((got["sets"], got["problem"]), ([], "The model could not read this picture."))


KEY, EYES, BLIND = f"{REPO}::Q4_K_M", "a/Ornith-9B-GGUF::Q4_K_M", "a/Blind-GGUF::Q4_K_M"


class Swap(unittest.TestCase):
    """Loading a model that can see and bringing the old one back, with a stand-in that answers like llama-server."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        for org, name, more in (("unsloth", "Qwen3.5-35B-A3B", {"arch": "qwen35moe", "experts": 64}), ("a", "Ornith-9B", {}), ("a", "Blind", {})):
            make_gguf(root / "Models" / "hub" / f"models--{org}--{name}-GGUF" / "snapshots" / "x" / f"{name}-Q4_K_M.gguf", **more)
        make_gguf(root / "Models" / "hub" / "models--a--Ornith-9B-GGUF" / "snapshots" / "x" / "mmproj-F16.gguf", arch="clip", gguf_type="mmproj")
        self.env = mock.patch.dict(os.environ, {"FAKE_HELP": str(HELP)})
        self.env.start()
        self.app = App(root / "base", launcher=lambda: ([sys.executable, str(Path(__file__).with_name("fake_vision.py"))], None))
        self.app.settings.update(models_dir=str(root / "Models"))
        self.app.hub_browser = mock.Mock(exe=lambda: "browser")
        real = pagebook.gather
        crop = root / "base" / "cache" / "page-pictures"
        crop.mkdir(parents=True)
        self.patch = mock.patch.object(pagebook, "gather", lambda repo, specs, browser, url="", **more: real(repo, specs, browser, url, **{**more, "guide": None}, readme=readme, read=snap))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.app.server.stop()
        self.env.stop()
        self.tmp.cleanup()

    def call(self, method, path, **data):
        return api.ROUTES[method, path](self.app, {"query": data, "body": data})

    def loaded(self, key):
        end = time.time() + 20
        while time.time() < end and not (self.app.server.status()["state"] == "ready" and self.app.server.status()["key"] == key):
            time.sleep(0.05)
        return self.app.server.status()["key"]

    def finish(self):
        self.app.page_pics.thread.join(40)
        return self.call("GET", "/api/modelpage/pictures")

    def test_the_old_model_comes_back(self):
        self.call("POST", "/api/load", quant=BLIND)
        self.assertEqual(self.loaded(BLIND), BLIND)
        got = self.call("POST", "/api/modelpage", quant=KEY)
        self.assertEqual((got["readers"]["now"], [o["key"] for o in got["readers"]["others"]]), ("", [EYES]))
        with self.assertRaisesRegex(ValueError, "cannot see"):
            self.call("POST", "/api/modelpage/pictures", quant=KEY)
        self.call("POST", "/api/modelpage/pictures", quant=KEY, reader=EYES)
        with self.assertRaisesRegex(ValueError, "are being read"):
            self.call("POST", "/api/load", quant=KEY)
        st = self.finish()
        self.assertEqual((st["error"], st["done"], st["read"][0]["found"]), ("", 1, 3))
        self.assertEqual(self.loaded(BLIND), BLIND)
        got = self.call("POST", "/api/modelpage", quant=KEY, again=True)
        pics = [c for c in got["configs"] if c["picture"]]
        self.assertEqual([c["title"] for c in pics], [f"Speculative decoding (MTP): RTX {x}" for x in ("3060 12 GB", "4070 Ti 16 GB", "4090 24 GB")])
        self.assertFalse(any(p["tick"] for c in pics for p in c["proposals"]))
        self.assertIn("read differently", next(s["state"] for s in pics[1]["settings"] if s["flag"] == "--n-cpu-moe"))
        self.assertNotIn("--spec-draft-n-max", {s["flag"] for s in pics[2]["settings"]})          # the stand-in could not read that cell

    def test_unloaded_again_when_nothing_was_loaded(self):
        self.call("POST", "/api/modelpage", quant=KEY)
        self.call("POST", "/api/modelpage/pictures", quant=KEY, reader=EYES)
        self.finish()
        self.assertEqual(self.app.server.status()["state"], "idle")

    def test_the_loaded_model_reads_when_it_can_see(self):
        self.call("POST", "/api/load", quant=EYES)
        self.loaded(EYES)
        self.assertIn("Ornith", self.call("POST", "/api/modelpage", quant=KEY)["readers"]["now"])
        self.call("POST", "/api/modelpage/pictures", quant=KEY, reader="")
        self.assertEqual(self.finish()["read"][0]["found"], 3)

    def test_what_the_page_calls_differently_is_said_and_applied(self):
        got = self.call("POST", "/api/modelpage", quant=KEY)
        mtp = next(c for c in got["configs"] if any(s.get("was") == "--draft-max" for s in c["settings"]))
        self.assertIn("draft-mtp", [p["value"] for p in mtp["proposals"]])
        ctx = next(p for c in got["configs"] for p in c["proposals"] if p["key"] == "ctx_size")
        self.assertFalse(ctx["tick"])
        self.call("POST", "/api/configure/apply", quant=KEY, items=[ctx])
        self.assertEqual(str(dict(self.app.model_config.layers(KEY)[-1][1]).get("ctx_size") or [l.get("ctx_size") for _n, l in self.app.model_config.layers(KEY)]), str(ctx["value"]))

    def test_pictures_only_by_their_own_name(self):
        with self.assertRaises(ValueError):
            self.call("GET", "/api/modelpage/picture", name="../../config/settings.json")


if __name__ == "__main__":
    unittest.main()
