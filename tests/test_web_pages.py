"""Pages from the web, and the text for a helper AI."""
import gzip
import unittest
import zlib

from core import agent_web, errors, help_request


class Pages(unittest.TestCase):
    def test_packed_pages_are_unpacked(self):
        page = b"<p>DuckDB is a column store</p>"
        self.assertEqual(agent_web.unpack(gzip.compress(page)), page)             # sent packed without saying so
        self.assertEqual(agent_web.unpack(gzip.compress(page), "gzip"), page)
        self.assertEqual(agent_web.unpack(zlib.compress(page), "deflate"), page)
        self.assertEqual(agent_web.unpack(page), page)
        with self.assertRaises(ValueError):
            agent_web.unpack(b"\x0b\x05", "br")                                   # an error the model can read, not scrambled bytes

    def test_a_page_that_is_gone_is_an_answer(self):
        self.assertTrue(errors.harmless("web_fetch", {"url": "https://x.org/a"}, "ERROR: The site returned HTTP 404"))
        self.assertIn("Don't guess addresses", errors.advise("web_fetch", {"url": "https://x.org/a"}, "ERROR: HTTP 404"))


class HelpPrompt(unittest.TestCase):
    def test_this_apps_lines_only_for_work_on_this_app(self):
        other = help_request.build("Should I use SQLite or DuckDB?", "that step works", "HTTP 404", "web_fetch", "none", about_app=False)
        self.assertNotIn("PROJECT:", other)
        self.assertNotIn("memory system", other)
        self.assertIn("CURRENT STEP: Should I use SQLite or DuckDB?", other)
        mine = help_request.build("fix ai-base/core/x.py", "tests pass", "error", "edit", "none")
        self.assertIn("PROJECT: Symphony", mine)

    def test_the_job_is_named_and_not_this_app(self):
        from types import SimpleNamespace
        from core import agent_tools
        access = SimpleNamespace(project_now=None, his_words=lambda: ["ok", "find me a used RTX 5070 on Reddit and Newegg"])
        text = agent_tools.run(access, "ask_for_help", dict(step="Reddit", done="a list", happened="blocked", tried="rss", code="none"))
        self.assertIn("used RTX 5070", text)
        self.assertNotIn("Symphony", text)


if __name__ == "__main__":
    unittest.main()
