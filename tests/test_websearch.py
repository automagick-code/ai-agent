"""Web search from many sources: order, resting after a failure, pacing, the same search not sent twice, reading result pages."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import core  # noqa: F401
from core import agent_web, headless, search_chain, search_sources as src

BRAVE_PAGE = """<html><head><script>var x="https://evil.example/script"</script></head><body>
<header><a href="https://brave.com/download">Download Brave</a></header>
<div class="snippet"><a href="https://huggingface.co/BAAI/bge-small-en-v1.5"><div class="title">BAAI/bge-small-en-v1.5 · Hugging Face</div></a>
<div class="snippet-description">A small English embedding model, 33M parameters.</div></div>
<div class="snippet ad"><a href="https://search.brave.com/a/redirect?click_url=https://ads.example/aclk?x=1">Buy embeddings now</a></div>
<div><a href="https://www.bing.com/aclk?ld=e8&u=x">Sponsored thing</a> Ad text</div>
<div class="snippet"><a href="https://github.com/ggml-org/llama.cpp">ggml-org/llama.cpp: LLM inference in C/C++</a><p>Runs GGUF models, also embeddings.</p></div>
<a href="https://huggingface.co/BAAI/bge-small-en-v1.5">BAAI/bge-small-en-v1.5 again</a>
<a href="/search?q=next&offset=1">Next</a><footer><a href="https://brave.com/privacy">Privacy policy</a></footer></body></html>"""


class Pages(unittest.TestCase):
    def test_a_result_page_gives_the_real_links_without_ads(self):
        found = src.read_page(BRAVE_PAGE, src.ENGINES["Brave Search"][1])
        self.assertEqual([x["url"] for x in found], ["https://huggingface.co/BAAI/bge-small-en-v1.5", "https://github.com/ggml-org/llama.cpp"])
        self.assertIn("33M parameters", found[0]["text"])
        self.assertNotIn("Buy", json.dumps(found))

    def test_redirect_links_are_unwrapped(self):
        self.assertEqual(src.unwrap("//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.com%2Fx&rut=1"), "https://a.com/x")
        self.assertEqual(src.unwrap("https://www.bing.com/ck/a?!&&p=1&u=a1aHR0cHM6Ly9leGFtcGxlLmNvbS9wYWdl&ntb=1"), "https://example.com/page")
        page = '<a href="https://www.bing.com/ck/a?u=a1aHR0cHM6Ly9leGFtcGxlLmNvbS9wYWdl">Example page title</a> about it'
        self.assertEqual(src.read_page(page, src.ENGINES["Bing"][1])[0]["url"], "https://example.com/page")

    def test_a_prove_you_are_human_page_is_blocked_not_empty(self):
        with self.assertRaises(src.Blocked):
            src.read_page("<html><body><h1>Please verify you are human</h1><form>captcha</form></body></html>", ("duckduckgo.com",))
        self.assertEqual(src.read_page("<html><body>Nothing matched.</body></html>", ("duckduckgo.com",)), [])

    def test_exa_answers_in_server_sent_events(self):
        body = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"content":[{"type":"text","text":"Title: BGE small\\nURL: https://hf.co/bge\\nHighlights:\\n36.7 MB in Q8\\n---\\nTitle: Nomic\\nURL: https://hf.co/nomic\\nText: 140 MiB"}]}}\n\n'
        with mock.patch.object(agent_web, "post", return_value=(body, 200)):
            found = src.exa("small embedding models")
        self.assertEqual([x["url"] for x in found], ["https://hf.co/bge", "https://hf.co/nomic"])
        self.assertIn("36.7 MB", found[0]["text"])

    def test_a_rate_limit_inside_an_mcp_answer_is_blocked(self):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"isError": True, "content": [{"type": "text", "text": "Rate limit exceeded for free tier"}]}})
        with mock.patch.object(agent_web, "post", return_value=(body, 200)), self.assertRaises(src.Blocked):
            src.exa("x")


    def test_brave_search_hides_its_links_but_not_its_data(self):
        page = ('<a href="/go/v1#XYZ">CompendiumLabs/bge-small-en-v1.5-gguf</a><script>const data={web:{results:[{title:"CompendiumLabs/bge-small-en-v1.5-gguf \u00b7 Hugging Face",'
                'url:"/go/v1/ARoor",description:"Usage: Model size \u00b7 \\u003Cstrong>33.2M\\u003C/strong> params",meta_url:{scheme:"https",netloc:"huggingface.co",'
                'path:"\u203a CompendiumLabs  \u203a bge-small-en-v1.5-gguf"}},{title:"Cut short",url:"/go/v1/B",meta_url:{netloc:"example.com",path:"\u203a a \u203a \u2026"}},'
                '{type:"augment_with_inline_citation",url:"https://alphasignal.ai/model/bge-24mb",favicon:d,title:"bge-small Hits 816K Downloads",snippet:"Q8_0 (36MB)"},'
                '{title:"logo",url:"https://cdn.search.brave.com/x.png"}]}}</script>')
        found = src.read_page(page, src.ENGINES["Brave Search"][1])
        self.assertEqual([x["url"] for x in found], ["https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf", "https://alphasignal.ai/model/bge-24mb"])
        self.assertEqual(found[0]["text"], "Usage: Model size \u00b7 33.2M params")
        self.assertEqual(found[1]["title"], "bge-small Hits 816K Downloads")

    def test_the_ducks_puzzle_counts_as_blocked(self):
        with self.assertRaises(src.Blocked):
            src.read_page("<p>Unfortunately, bots use DuckDuckGo too. Please complete the following challenge to confirm this search was made by a human.</p>", ("duckduckgo.com",))


class Chain(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        (self.base / "config").mkdir()
        agent_web.home = None
        agent_web.setup(self.base)
        search_chain._memory.update(rest={}, last={}, cache={})
        self.asked = []
        self.sleep = mock.patch.object(search_chain.time, "sleep", lambda s: self.asked.append(("sleep", round(s))))
        self.sleep.start()
        self.addCleanup(self.sleep.stop)
        self.addCleanup(setattr, agent_web, "home", None)
        mock.patch.object(headless, "find", return_value="").start()
        self.addCleanup(mock.patch.stopall)

    def fake(self, answers):
        """name -> list of results, or an exception."""
        def make(name):
            def look(query, key=""):
                self.asked.append(name)
                answer = answers.get(name, [])
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return look
        for name in search_chain.FREE:
            mock.patch.object(src, name.lower(), make(name)).start()
        mock.patch.object(src, "engine", lambda name: make(name)).start()
        mock.patch.object(src, "brave_api", make("Brave API")).start()

    def opt(self, **kw):
        values = {"web.gap": 8, **{k.replace("_", "."): v for k, v in kw.items()}}
        return values.get

    def test_the_first_source_with_results_answers(self):
        self.fake({name: src.Blocked("429") for name in search_chain.FREE} | {"Bing": [{"url": "https://a.com", "title": "A", "text": "about a"}]})
        said = search_chain.search("small models", self.opt())
        self.assertIn("[found with Bing", said)
        self.assertIn("https://a.com", said)
        self.assertEqual([x for x in self.asked if isinstance(x, str)], list(search_chain.FREE[search_chain._turn:] + search_chain.FREE[:search_chain._turn]) + ["Bing"])

    def test_a_source_that_failed_rests_and_is_not_asked_again(self):
        self.fake({"Exa": src.Blocked("429"), "Parallel": [{"url": "https://p.com", "title": "P", "text": ""}], "Keenable": [{"url": "https://k.com", "title": "K", "text": ""}],
                   "Tavily": [{"url": "https://t.com", "title": "T", "text": ""}], "Firecrawl": [{"url": "https://f.com", "title": "F", "text": ""}]})
        for i in range(6):
            search_chain.search(f"question {i}", self.opt())
        self.assertEqual(self.asked.count("Exa"), 1)
        rest = json.loads((self.base / "config" / "web_search.json").read_text())
        self.assertGreater(rest["Exa"]["until"], time.time() + 500)

    def test_failing_again_means_resting_longer(self):
        before = {"until": time.time() - 1, "strikes": 2}
        state = {"rest": {"Exa": before}}
        search_chain._rest(state, "Exa", search_chain.REST_BLOCKED, before)
        self.assertAlmostEqual(state["rest"]["Exa"]["until"] - time.time(), 2400, delta=5)

    def test_the_same_search_is_not_sent_twice(self):
        self.fake({name: [{"url": "https://a.com", "title": "A", "text": ""}] for name in search_chain.FREE})
        search_chain.search("Small  Models", self.opt())
        said = search_chain.search("small models", self.opt())
        self.assertEqual(len([x for x in self.asked if isinstance(x, str)]), 1)
        self.assertIn("not sent twice", said)

    def test_searches_are_spaced_out_and_the_model_is_told(self):
        self.fake({name: src.Blocked("429") for name in search_chain.FREE} | {"Bing": [{"url": "https://a.com", "title": "A", "text": ""}]})
        search_chain.search("one", self.opt())
        search_chain._memory["last"]["Bing"] = time.time()
        with mock.patch.object(search_chain.time, "monotonic", side_effect=[0, 9, 9, 9]):
            said = search_chain.search("two", self.opt())
        self.assertTrue(any(isinstance(x, tuple) and x[1] >= 7 for x in self.asked))
        self.assertIn("do not repeat it", said)

    def test_when_everything_rests_the_model_gets_a_time_and_no_excuse(self):
        self.fake({name: src.Blocked("429") for name in search_chain.FREE + search_chain.PAGES})
        with self.assertRaises(ValueError) as said:
            search_chain.search("x", self.opt())
        self.assertIn("Search is resting until", str(said.exception))
        self.assertIn("Do not make up", str(said.exception))
        self.asked.clear()
        with self.assertRaises(ValueError):
            search_chain.search("y", self.opt())
        self.assertEqual([x for x in self.asked if isinstance(x, str)], [])

    def test_your_own_key_goes_first(self):
        self.fake({"Brave API": [{"url": "https://k.com", "title": "K", "text": ""}]})
        said = search_chain.search("x", self.opt(web_brave="abc"))
        self.assertIn("your key", said)
        self.assertEqual([x for x in self.asked if isinstance(x, str)], ["Brave API"])

    def test_nothing_found_anywhere_is_said_plainly(self):
        self.fake({})
        self.assertIn("No results for", search_chain.search("zzqx", self.opt()))

    def test_the_hidden_browser_comes_right_after_the_free_services(self):
        with mock.patch.object(headless, "find", return_value=r"C:\x\brave.exe"):
            names = [n for n, *_ in search_chain._sources(self.opt())]
            self.assertEqual(names.index("Brave Search in a hidden Brave"), len(search_chain.FREE))
            self.assertFalse(any("hidden" in n for n, *_ in search_chain._sources(self.opt(web_browser=False))))


class Cookies(unittest.TestCase):
    def test_cookies_a_site_sets_are_kept(self):
        import http.cookiejar
        base = Path(tempfile.mkdtemp())
        (base / "config").mkdir()
        agent_web.home = None
        agent_web.setup(base)
        self.addCleanup(setattr, agent_web, "home", None)
        agent_web._jar.set_cookie(http.cookiejar.Cookie(0, "seen", "1", None, False, ".mojeek.com", True, True, "/", True, True, int(time.time()) + 3600, False, None, None, {}))
        agent_web._save_cookies()
        self.assertIn("mojeek.com", (base / "config" / "web_cookies.txt").read_text())


if __name__ == "__main__":
    unittest.main()
