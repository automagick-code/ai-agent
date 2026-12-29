"""Guides linked on a model's page (core/page_guides.py): which are followed, and for which model and file what they say counts. No internet."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import page_guides as pg, pagebook
from core.app import App
from tests.helpers import make_gguf
from tests.test_speed import HELP, SPECS
from web import api

REPO, BASE = "unsloth/Qwen4-35B-A3B-GGUF", "Qwen/Qwen4-35B-A3B"
CARD = """---
base_model: Qwen/Qwen4-35B-A3B
---
Read [our guide for MTP](https://docs.unsloth.ai/models/qwen4-mtp) and [n-gram drafting](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md),
<a href="https://huggingface.co/blog/someone/qwen4-ngram">how to run it</a>, [settings](https://evil.test/docs/settings), [guide](https://unsloth.evil.com/docs/guide),
[a fourth guide](https://huggingface.co/docs/x/guide), [Discord](https://discord.gg/unsloth)"""
MTP = "<html><head><title>x</title></head><body><nav>Buy --temp 9</nav><h1>Qwen4 MTP</h1><h2>Qwen4-35B-A3B</h2><pre>llama-server -m x.gguf --spec-draft-n-max 3 --top-k 20\n</pre><h2>Qwen4-4B</h2><p>For Qwen4-4B:</p><pre>llama-server --top-k 77</pre></body></html>"


class Links(unittest.TestCase):
    def test_at_most_three_and_only_from_known_places(self):
        got = pg.links(CARD, {"unsloth", "Qwen"}, set())
        self.assertEqual(got, ["https://docs.unsloth.ai/models/qwen4-mtp", "https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md", "https://huggingface.co/blog/someone/qwen4-ngram"])
        self.assertNotIn(got[0], pg.links(CARD, {"unsloth"}, {got[0]}))

    def test_where_it_may_go(self):
        ok = lambda u: pg.allowed(u, {"unsloth", "Qwen", "mistralai"})      # noqa: E731
        for u in ("https://unsloth.ai/docs/x", "https://qwen.readthedocs.io/en/run", "https://docs.mistral.ai/models", "https://github.com/ggml-org/llama.cpp/pull/123", "https://huggingface.co/a/b/blob/main/GUIDE.md"):
            self.assertTrue(ok(u), u)
        for u in ("http://unsloth.ai/docs/x", "https://unsloth.evil.com/docs/x", "https://unsloth.ai/pricing", "https://github.com/evil/llama.cpp/blob/master/x.md", "https://127.0.0.1/docs/", "https://huggingface.co/settings/tokens", "https://huggingface.co/a/b/resolve/main/x.gguf", "https://user@huggingface.co/blog/x", "https://unsloth.ai:8080/docs/x"):
            self.assertFalse(ok(u), u)

    def test_a_redirect_elsewhere_too_large_and_no_text(self):
        with self.assertRaises(ValueError):
            pg.fetch("https://evil.test/docs/x", {"unsloth"})

        class R:
            def __init__(self, kind, data):
                self.headers, self.data = mock.Mock(get_content_type=lambda: kind, get=lambda k: "Mon, 28 Dec 2026 10:00:00 GMT"), data

            def read(self, n):
                return self.data[:n]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass
        with mock.patch.object(pg.agent_web, "check_url"), mock.patch.object(pg.urllib.request, "build_opener") as opener:
            go = lambda r: (setattr(opener.return_value, "open", lambda *a, **k: r), pg.fetch("https://unsloth.ai/docs/x", {"unsloth"}))[1]      # noqa: E731
            self.assertEqual(go(R("text/plain", b"hello")), {"text": "hello", "date": "2026-12-28"})
            for bad in (R("application/zip", b"x"), R("text/html", b"x" * (pg.SIZE + 1))):
                with self.assertRaises(ValueError):
                    go(bad)


class Counts(unittest.TestCase):
    def test_for_which_model_and_file(self):
        def one(title, line, page="", url="https://huggingface.co/blog/x", file="Q4_K_M"):
            return pg.counts({"title": title, "settings": [{"line": line}]}, page, url, [REPO, BASE], file, "2026-12-01")
        self.assertTrue(one("Qwen4-35B-A3B", "--top-k 20")["clear"])
        self.assertTrue(one("Run", "--top-k 20", "# How to run Qwen4")["clear"])
        for c, word in ((one("Speculative decoding", "--top-k 20"), "does not say"), (one("Gemma-4-27B", "--top-k 20", "# Qwen4"), "Gemma-4-27B"), (one("Qwen4-35B-A3B", "x-Q8_K_XL.gguf --top-k 20"), "Q8_K_XL"), (one("Run", "--top-k 1", "# How to run Qwen45")
                       , "does not say")):
            self.assertFalse(c["clear"], c)
            self.assertIn(word, c["why"])

    def test_in_the_book(self):
        def get(url, makers):
            if "speculative" in url:
                return {"text": "# Speculative decoding\n```\nllama-server --spec-draft-n-max 16 --temp 0.1\n```", "date": ""}
            if "mtp" in url:
                return {"text": pg.plain(MTP), "date": "2026-12-20"}
            raise ValueError("it did not answer")
        book = pagebook.gather(REPO, SPECS, None, readme=lambda r: CARD if r == REPO else "# Qwen4\nNothing", tags=lambda r: {"base": [], "relation": ""}, guide=get, file="Q4_K_M")
        sets = {(c["settings"][0]["flag"], str(c["settings"][0]["value"])): c["guide"] for c in book.configs if c.get("guide")}
        flat = {str(v): c["guide"]["clear"] for c in book.configs if c.get("guide") for s in c["settings"] for v in [s["value"]]}
        self.assertEqual((flat.get("20"), flat.get("77"), flat.get("0.1")), (True, False, False), sets)
        self.assertNotIn("9", flat)                   # the menu of the page is no guide
        self.assertIn("it did not answer", [m["why"] for m in book.missed])

    def test_off_when_nobody_fetches(self):
        book = pagebook.gather(REPO, SPECS, None, readme=lambda r: CARD, tags=lambda r: {"base": [], "relation": ""})
        self.assertEqual([p["label"] for p in book.pages if p["label"] == "guide"], [])


class OnThePage(unittest.TestCase):
    def test_what_is_not_clearly_about_it_is_shown_and_not_offered(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        make_gguf(root / "Models" / "hub" / "models--unsloth--Qwen4-35B-A3B-GGUF" / "snapshots" / "x" / "Qwen4-35B-A3B-Q4_K_M.gguf")
        with mock.patch.dict(os.environ, {"FAKE_HELP": str(HELP)}):
            app = App(root / "base", launcher=lambda: ([sys.executable, str(Path(__file__).with_name("fake_vision.py"))], None))
            self.addCleanup(app.server.stop)
            app.settings.update(models_dir=str(root / "Models"))
            app.hub_browser = mock.Mock(exe=lambda: "")
            real = pagebook.gather
            page = lambda url, makers: {"text": "# Speculative decoding\n```\nllama-server --top-k 77 --temp 0.1\n```" if "speculative" in url else pg.plain(MTP), "date": "2026-12-20"}      # noqa: E731
            with mock.patch.object(pagebook, "gather", lambda repo, specs, browser, url="", **more: real(repo, specs, None, url, **{**more, "guide": page}, readme=lambda r: CARD if r == REPO else "# Qwen4", tags=lambda r: {"base": [], "relation": ""})):
                got = api.ROUTES["POST", "/api/modelpage"](app, {"query": {}, "body": {"quant": f"{REPO}::Q4_K_M"}})
        by = {c["guide"]["clear"]: c for c in got["configs"] if c["guide"]}
        self.assertTrue(by[True]["proposals"])
        self.assertEqual(by[False]["proposals"], [])
        self.assertTrue(by[False]["others"])
        self.assertTrue(all(not o["tick"] for o in by[False]["others"]))
        self.assertRegex(by[False]["others"][0]["reason"], "which model|about")


if __name__ == "__main__":
    unittest.main()
