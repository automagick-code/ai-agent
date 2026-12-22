"""Deep research with a small fake web and a scripted model that only knows what stands on the page it is shown."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_web, live, search_chain
from core.deepweb import job, pages, report, run, think
from core.deepweb.table import Table
from tests import test_driver

SITE = "https://aider.example"


def page(title, *text, links=(), more=""):
    return (f"<html><head><title>{title}</title>{more}</head><body><nav>" + "".join(f'<a href="{u}">{t}</a>' for t, u in links) + "</nav>"
            + "".join(f"<p>{t}</p>" for t in text) + "</body></html>")


MENU = [("GitHub", "https://github.com/Aider-AI/aider"), ("A friend", "https://github.com/other/thing"), ("Usage", "/docs/usage.html"), ("More info", "/docs/more-info.html"), ("Repository map", "/docs/repomap.html"), ("Privacy policy", "/docs/legal/privacy.html")]
WEB = {
    f"{SITE}/docs/": page("Aider documentation", "Aider is AI pair programming in your terminal, for code in a local git repository.", links=MENU),
    f"{SITE}/docs/usage.html": page("Usage", "Aider applies the edits of the model and commits every change to git with a sensible message.", links=[("Chat modes", "/docs/usage/modes.html")]),
    f"{SITE}/docs/more-info.html": page("More info", "This part of the documentation holds the details of aider: its edit formats and other inner parts.", links=[("Edit formats", "/docs/more/edit-formats.html")]),
    f"{SITE}/docs/more/edit-formats.html": page("Edit formats", "Aider uses various \u201cedit formats\u201d to let models edit files. Different models work better or worse with different formats: whole, diff, diff-fenced and udiff.",
                                                "The <code>udiff</code> format is mostly used with the GPT-4 Turbo family,\n because it reduced their \"lazy coding\" tendencies."),
    f"{SITE}/docs/usage/modes.html": page("Chat modes", "In architect mode a main model proposes the solution, and an editor model turns it into specific file edits."),
    f"{SITE}/docs/repomap.html": page("Repository map", "The size of the map is influenced by the --map-tokens switch, which defaults to 1k tokens.",
                                      "Aider will expand the repo map significantly at times, especially when no files have been added to the chat.", more='<meta property="article:modified_time" content="2026-03-01T10:00">'),
    "https://blog.example/aider": page("Aider review", "In my review the repo map of aider always uses exactly 4096 tokens, whatever you do.", "I like aider a lot because it is quick to set up."),
    "https://mirror.example/aider-review": page("Copy of the review", "In my review the repo map of aider always uses exactly 4096 tokens, whatever you do.", "I like aider a lot because it is quick to set up."),
}
HITS = [("Aider documentation", f"{SITE}/docs/?utm_source=x"), ("Aider review", "https://blog.example/aider"), ("Copy", "https://mirror.example/aider-review"), ("Gone", "https://dead.example/aider"),
        ("Aider documentation", f"{SITE}/docs")]
FACTS = [("defaults to 1k tokens", "The repo map budget (--map-tokens) defaults to 1k tokens.", "which defaults to 1k tokens"),
         ("expand the repo map", "The repo map grows a lot when no files are in the chat.", "Aider will expand the repo map significantly at times, especially when no files have been added to the chat"),
         ("various", "Different models get different edit formats: whole, diff, diff-fenced, udiff.", "Different models work better or worse with different formats: whole, diff, diff-fenced and udiff"),
         ("lazy coding", "The udiff format is used for GPT-4 Turbo because it reduced \"lazy coding\".", "mostly used with the GPT-4 Turbo family, because it reduced their 'lazy coding' tendencies"),
         ("architect mode", "Architect mode: one model proposes, an editor model writes the file edits.", "a main model proposes the solution, and an editor model turns it into specific file edits"),
         ("exactly 4096", "The repo map always uses exactly 4096 tokens.", "the repo map of aider always uses exactly 4096 tokens"),
         ("quick to set up", "Aider was made by 12 people in Berlin.", "aider was made by twelve people in Berlin")]


class Model:
    """Knows nothing by itself: opens what has a fitting title, takes claims only from the text it is shown."""
    def __init__(self):
        self.asked, self.longest = [], 0

    def __call__(self, question, shape, system=""):
        props = shape.get("properties", {})
        self.asked.append(question)
        self.longest = max(self.longest, len(question))
        listed = [(int(n), t) for n, t in re.findall(r"^(\d+)\. (.+)$", question, re.M)]
        if "subject" in props:
            return {"subject": "the coding tool Aider", "names": ["Aider"], "searches": ["aider docs", "aider source"]}
        if "official" in props:
            return {"official": [n for n, t in listed if "aider.example" in t], "open": [n for n, t in listed if "aider.example" in t][:1]}
        if "why" in str(shape) and "open" in props:
            own = [n for n, t in listed if "|" not in t]
            return {"questions": [{"question": "What are the edit formats and which model gets which?", "why": "named, not explained", "searches": ["aider edit formats"]}]
                    if "edit formats" in question.lower() and "whole, diff" not in question else [], "open": own[-1:] if "Edit formats" in question else []}
        if "questions" in props:
            self.tree = question
            return {"questions": [{"question": "How does the repository map of Aider work?", "angle": "inside", "searches": ["aider repo map", "aider map tokens"]},
                                  {"question": "How is Aider used and what happens to edits?", "angle": "use", "searches": ["aider usage"]},
                                  {"question": "What changed lately in Aider?", "angle": "news", "searches": ["aider news"]}]}
        if "open" in props:
            focus = pages.words(question.split("\n")[0])
            return {"open": sorted((n for n, t in listed), key=lambda n: -len(focus & pages.words(dict(listed)[n].split("|")[0])))[:2] + [99]}
        if "claims" in props:
            text = question.split("<<<")[1].split(">>>")[0]
            links = question.split("Links on this page:")[1] if "Links on this page:" in question else ""
            return {"claims": [{"question": 1 if "map" in c else 2, "claim": c, "quote": q} for mark, c, q in FACTS if mark in text], "unexplained": ["edit formats"] if "edit formats" in text else [],
                    "follow": [int(n) for n, t in re.findall(r"^(\d+)\. (.+)$", links, re.M) if t.startswith("Chat modes")]}
        if "against" in props:
            a, b = ([n for n, t in listed if w in t] for w in ("1k tokens", "4096"))
            return {"same": [], "against": [{"a": a[0], "b": b[0], "why": "1k or 4096"}] if a and b else []}
        if "points" in props:                         # writes two claims, one with a figure that nobody gave
            ids = [int(n) for n in re.findall(r"^(\d+)\. ", question, re.M)]
            return {"points": [{"text": "It has 777 users.", "claims": ids[:1]}, {"text": "Made up without a claim.", "claims": [555]}]}
        return {}


def fake_get(url):
    for known, body in WEB.items():
        if pages.key(known) == pages.key(url):
            return body, "text/html"
    raise ValueError("The site returned HTTP 404")


class Web(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(setattr, agent_web, "home", agent_web.home)
        agent_web.home = None
        for what in (mock.patch.object(agent_web, "_get", fake_get), mock.patch.object(search_chain, "_sources", lambda opt: [("Fake", lambda q, k: [{"url": u, "title": t, "text": ""} for t, u in HITS], "", 0)])):
            what.start()
            self.addCleanup(what.stop)
        search_chain._memory.update(rest={}, last={}, cache={})

    def go(self, model=None, **limits):
        self.model, self.notes = model or Model(), []
        self.table = Table(self.base / "r.json", "Research everything about Aider: how it works inside")
        r = run.Run(self.table, self.model, search_chain.hits, pages.read, {"pages": 30, "minutes": 30, "rounds": 2, **limits}, lambda *a: self.notes.append(a))
        r.go()
        return self.table.d


class Deep(Web):
    def test_the_facts_two_links_deep_end_up_in_the_report(self):
        d = self.go()
        for fact in ("whole, diff, diff-fenced, udiff", "lazy coding", "when no files are in the chat", "an editor model writes"):
            self.assertIn(fact, d["report"])
        self.assertIn("Repository map", self.model.tree)                      # the questions were made from what the site really has
        self.assertEqual(d["official"], ["aider.example", "github.com/aider-ai/aider"])      # the repository the site itself names, no fork
        self.assertLess(self.model.longest, 16000)                            # never a flood

    def test_what_is_named_but_not_explained_is_followed_up(self):
        lazy = Model()
        picks = lambda q, shape, system="": {"open": [n for n, t in re.findall(r"^(\d+)\. (.+)$", q, re.M) if "More info" in t and "edit formats" not in q][:1] and [int(re.search(r"^(\d+)\. More info", q, re.M)[1])]} \
            if list(shape["properties"]) == ["open"] else lazy(q, shape, system)      # noqa: E731
        d = self.go(picks, rounds=0)
        self.assertNotIn("whole, diff", d["report"])
        self.table.path.unlink()
        search_chain._memory["cache"].clear()
        d = self.go(picks, rounds=2)
        self.assertTrue(any("What are the edit formats" in q["text"] for q in d["questions"]))
        self.assertIn("whole, diff", d["report"])

    def test_quotes_figures_and_points_are_checked(self):
        d = self.go()
        self.assertNotIn("Berlin", d["report"])                               # its quote stands on no page
        self.assertGreater(d["dropped"], 0)
        self.assertNotIn("777", d["report"])
        self.assertNotIn("Made up", d["report"])

    def test_contradictions_dead_links_and_sources(self):
        d = self.go()
        text = d["report"]
        self.assertIn("## Where the sources disagree", text)
        self.assertIn("Better supported: \"The repo map budget", text)
        self.assertIn("4096", text.split("Where the sources disagree")[1])
        self.assertEqual(sum(1 for p in d["pages"].values() if p["ok"] and "review" in p["title"].lower()), 1)       # the copy does not count twice
        sources = text.split("## Sources")[1]
        self.assertIn(f"{SITE}/docs/more/edit-formats.html (official)", sources)
        self.assertIn("(official, 2026-03-01)", sources)
        self.assertIn("https://blog.example/aider (by others)", sources)
        numbers = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
        self.assertEqual(numbers, set(range(1, len(d["sources"]) + 1)))
        self.assertIn("What changed lately in Aider?: no page that was read answers it", text)

    def test_the_budget_ends_it_and_the_report_says_so(self):
        d = self.go(pages=1, rounds=0)
        self.assertEqual(self.table.count_read(), 1)
        self.assertIn("the limit of 1 pages was reached", d["report"])

    def test_a_stopped_run_goes_on_where_it_was(self):
        with mock.patch.object(live, "stopped", lambda: self.table.count_read() >= 2):
            with self.assertRaises(run.Stopped):
                self.go()
        before = set(self.table.d["pages"])
        self.assertEqual(self.table.d["stage"], "read")
        again = Model()
        d = self.go(again)
        self.assertLess(before, set(d["pages"]))
        self.assertFalse(any("what has to be researched" in q for q in again.asked))
        self.assertIn("lazy coding", d["report"])

    def test_a_model_that_answers_nothing_ends_it(self):
        with self.assertRaises(ValueError) as why:
            self.go(lambda *a: {})
        self.assertIn("did not answer", str(why.exception))

    def test_every_question_shape_is_small_and_whole(self):
        for shape in (think.SUBJECT, think.HOME, think.TREE, think.PICK, think.CLAIMS, think.COMPARE, think.GAPS, think.POINTS):
            self.assertEqual(shape["required"], list(shape["properties"]))


class Quotes(unittest.TestCase):
    TEXT = "The \u201cudiff\u201d format is mostly used with the GPT\u20114 Turbo family,\nbecause it reduced their lazy coding. It costs 1,024 tokens by default."

    def test_quotes(self):
        self.assertTrue(pages.stands('the "udiff" format is **mostly** used', self.TEXT))
        self.assertTrue(pages.stands("format is mostly used ... reduced their lazy coding", self.TEXT))
        self.assertIn("1,024", pages.stands("It costs 1,024 tokens per default", self.TEXT))          # a slip: the page's own words come back
        self.assertEqual(pages.stands("It costs 2,048 tokens by default", self.TEXT), "")
        self.assertEqual(pages.stands("the udiff format was invented by the makers of git", self.TEXT), "")
        self.assertEqual(pages.stands("format", self.TEXT), "")

    def test_figures(self):
        self.assertEqual(pages.numbers_missing("defaults to 1024 tokens", "1,024 tokens"), [])
        self.assertEqual(pages.numbers_missing("defaults to 1000 tokens", "1k tokens"), [])
        self.assertEqual(pages.numbers_missing("about 61% of it", "it was 20%"), ["61"])

    def test_addresses(self):
        self.assertEqual(pages.key("https://www.a.org/docs/index.html?utm_source=x#top"), pages.key("http://a.org/docs/"))
        self.assertEqual(pages.plain("https://github.com/A/b/blob/main/docs/x.md"), "https://raw.githubusercontent.com/A/b/main/docs/x.md")
        self.assertEqual(pages.kind("https://raw.githubusercontent.com/A/b/main/x.md", ["github.com/a/b"]), "official")
        self.assertEqual(pages.kind("https://github.com/fork/b", ["github.com/a/b"]), "community")

    def test_a_very_long_page_shows_its_best_parts(self):
        text = "\n".join(f"line {i} about nothing at all, only filler words" for i in range(2000)) + "\n" + "the edit formats are here " * 20
        shown, left = pages.parts(text, "edit formats", 3)
        self.assertEqual(len(shown), 3)
        self.assertGreater(left, 0)
        self.assertIn("edit formats are here", shown[-1])


class Wish(unittest.TestCase):
    def test_depth_only_when_asked_for(self):
        for yes in ("Research everything about the coding tool Aider.", "Do a deep dive into how DuckDB stores data and tell me", "Research solar inverters thoroughly", "Give me a detailed report on Aider"):
            self.assertTrue(job.wanted(yes), yes)
        for no in ("Is SQLite or DuckDB better for 50 GB?", "Fix the deep copy bug properly", "research the best mp3 player", "Tell me how deep learning works"):
            self.assertFalse(job.wanted(no), no)
        self.assertEqual([r["use"] for r in job.rows("Research thoroughly whether I should use SQLite or DuckDB", "research")], ["deep_research", "choose"])

    def test_inside_research_and_decide(self):
        from core.pieces import cards
        every = cards.all_cards()
        plan = [{"use": "research_and_decide", "what": "Aider"}, {"use": "write_file", "what": "docs/PLAN.md with the plan", "from": {"from": 1}}]
        new = job.deepen(plan, "Research Aider in depth, then write docs/PLAN.md for our own tool", every)
        self.assertEqual([r["use"] for r in new], ["deep_research", "choose", "write_file"])
        self.assertEqual(new[2]["from"]["from"], 2)
        self.assertEqual(job.deepen(plan, "Research Aider, then write docs/PLAN.md", every), plan)


class InTheApp(test_driver.Drive):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, agent_web, "home", agent_web.home)
        for what in (mock.patch.object(agent_web, "_get", fake_get), mock.patch.object(search_chain, "_sources", lambda opt: [("Fake", lambda q, k: [{"url": u, "title": t, "text": ""} for t, u in HITS], "", 0)])):
            what.start()
            self.addCleanup(what.stop)
        self.model = Model()

    def ask(self, question, shape, system=""):
        return self.model(question, shape, system) if system == think.SYSTEM else super().ask(question, shape, system)

    def test_the_report_is_shown_and_kept(self):
        from core.workplan import results
        said = self.say("Research everything about the coding tool Aider: how it works inside. I want a proper report.", "Aider maps the repository and picks an edit format per model.")
        self.assertIn("lazy coding", said)
        self.assertIn("## Sources", said)
        titles = [s["title"] for s in self.plan()]
        self.assertTrue(any("question 1 of" in t for t in titles), titles)
        self.assertTrue(all(s["done"] for s in self.plan()))
        self.assertIn("tell the user the short answer", self.text(0))
        card = next(r for r in results.listing() if "Aider" in r["question"])
        path = re.search(r"Full report with every quote: (\S+)", card["answer"])[1]
        self.assertIn("Every claim with its quote", Path(path).read_text(encoding="utf-8"))
        self.assertTrue(Path(path).with_suffix(".json").is_file())

    def test_written_into_the_file_that_was_asked_for(self):
        self.assertEqual(job.rows("Research Aider in depth on the web and write the report to C:\\notes\\AIDER.md.", "create")[0]["use"], "deep_research")
        said = self.say(f"Research Aider in depth on the web and write the report to {self.play / 'AIDER.md'}.", "The report is written.")
        text = (self.play / "AIDER.md").read_text(encoding="utf-8")
        self.assertIn("## Where the sources disagree", text)
        self.assertNotIn("## Where the sources disagree", said)
        self.assertIn("AIDER.md", said)


for _name in [n for n in dir(test_driver.Drive) if n.startswith("test_")]:       # those run in their own file
    setattr(InTheApp, _name, None)

if __name__ == "__main__":
    unittest.main()
