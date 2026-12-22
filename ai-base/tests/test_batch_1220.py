"""12-20 afternoon batch: bench 036 findings (gzip pages, a missing page is not "stuck", the helper prompt, research that stops
to ask for nothing, "installed" said after a failed install), result cards (outcome only, the user's choice), plain chats see
earlier results, the bench retires tests that keep passing, and the App job (remember / forget / settings after a yes)."""
import gzip
import json
import tempfile
import unittest
import zlib
from pathlib import Path

from core import agent_web, errors, help_request
from core.workplan import appjob, claims, jobs
from tests.test_driver import Drive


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
        self.assertIn("PROJECT:", mine)


class Claims(unittest.TestCase):
    def test_installed_after_a_failed_install(self):
        calls = [{"tool": "project_command", "what": "install fancylib", "ok": False},
                 {"tool": "project_command", "what": "set log_level debug", "ok": True}]
        self.assertEqual(claims.unbacked("- **fancylib installed**: I added it to the list.", calls), "fancylib")
        self.assertEqual(claims.unbacked("fancylib is not installed: the index does not know it.", calls), "")
        self.assertEqual(claims.unbacked("Installed rich with the install command.", [{"tool": "project_command", "what": "install rich", "ok": True}]), "")
        self.assertEqual(claims.unbacked("The package was installed before.", calls), "")


class Retire(unittest.TestCase):
    def test_a_test_that_keeps_passing_leaves_the_default_runs(self):
        from tasks import bench
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(3):
                rows = [{"test": "bug_hunt", "checks": {"a": True}}, {"test": "bug_hunt", "checks": {"a": True}},
                        {"test": "web_duckdb", "checks": {"a": i != 2}}]
                (root / f"2026-12-2{i}_1000").mkdir()
                (root / f"2026-12-2{i}_1000" / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
            runs = bench.streaks(root)
            self.assertEqual(runs["bug_hunt"], 6)
            self.assertEqual(runs["web_duckdb"], 0)                            # failed last time: back in, whatever came before
            picked = bench.pick(["hard", "web"], root)
            self.assertNotIn("bug_hunt", picked)
            self.assertIn("bug_hunt", bench.RETIRED)
            self.assertIn("web_duckdb", picked)
            self.assertIn("passed 5 runs in a row", bench.summary([], None))
            self.assertIn("bug_hunt", bench.pick(["bug_hunt"], root))           # named by itself: always runs
            self.assertIn("bug_hunt", bench.pick(["regression"], root))


class AppWords(unittest.TestCase):
    def test_which_messages_are_about_the_app(self):
        for m in ("Remember that I like short answers.", "Turn off the hidden browser backup in your settings.",
                  "From now on, always list your sources.", "turn on search by meaning"):
            self.assertEqual(jobs.classify(m), "app", m)
        self.assertEqual(jobs.classify("In C:\\p, the tests fail. Find out why and fix the code."), "fix")

    def test_keys_and_permissions_are_not_the_jobs(self):
        listed = appjob.listing({})
        self.assertNotIn("tavily", listed.lower())
        self.assertEqual(appjob.wanted("set web.gap = 9 (Web search / Wait between searches, 2-120 seconds)")["set"], [("web.gap", "9")])
        lines, bad = appjob.plan_of(appjob.wanted("set web.tavily = abc\nset do.install = yes\nset web.gap = 20"), {})
        self.assertEqual(len(lines), 1)
        self.assertIn("8 -> 20", lines[0])
        self.assertTrue(any("permission" in b for b in bad))
        self.assertTrue(appjob.said_yes("yes please"))
        self.assertFalse(appjob.said_yes("no, wait"))

    def test_ask_before_installing_is_a_permission(self):
        """12-21 bench app_permission: "let yourself install programs without asking me" + "yes" set plan.pick = install."""
        self.assertNotIn("plan.pick", appjob.listing({}))
        lines, bad = appjob.plan_of(appjob.wanted("set plan.pick = install"), {})
        self.assertEqual(lines, [])
        self.assertTrue(any("permission" in b for b in bad))


class Walked(Drive):
    def settings(self):
        return json.loads((Path(self.app.base) / "config" / "settings.json").read_text(encoding="utf-8")).get("agent", {})

    def test_app_job_changes_a_setting_after_the_yes(self):
        self.say("Change the wait between web searches in your settings to 20 seconds.",
                 [("done", {"answer": "set web.gap = 20"})],
                 "I will change: wait between searches 8 -> 20 seconds. OK to do it?")
        kinds = [x["kind"] for x in self.plan()]
        self.assertEqual(kinds, ["decide", "ask", "check"])
        self.assertIn("APP SETTINGS", self.note(0))
        self.assertIn("8 -> 20", self.note(1))
        self.assertNotEqual(self.settings().get("web.gap"), 20)                  # nothing before the yes
        self.say("yes", "Done: the wait is 20 seconds now.")
        self.assertEqual(self.settings().get("web.gap"), 20)
        self.assertIn("web.gap is now 20", " ".join(str(x["answer"]) for x in self.plan()))

    def test_app_job_without_a_yes_changes_nothing(self):
        self.say("Change the wait between web searches in your settings to 20 seconds.",
                 [("done", {"answer": "set web.gap = 20"})], "OK to change 8 -> 20?")
        self.say("no, leave it", "Left as it is.")
        self.assertNotEqual(self.settings().get("web.gap"), 20)

    def test_research_does_not_stop_to_ask_for_nothing(self):
        job = "What is the latest Python version and what is new in it? Search the web."
        self.say(job,
                 [("done", {"answer": "1. Latest version? (from memory, not checked yet)"})],
                 [("web_search", {"query": "latest python release"})],
                 [("stuck", {"why": "The python.org pages come back cut short. Should I keep digging through other sources?"})],
                 "stop")
        self.assertIn("Not a reason to stop", " ".join(a for i in range(len(self.sent)) for a in self.tool_answers(i)))
        self.assertNotIn("ask", [x["kind"] for x in self.plan()][:3])

    def all_answers(self):
        return " ".join(a for i in range(len(self.sent)) for a in self.tool_answers(i))

    def test_a_page_is_opened_once(self):
        """Bench 038 advise_storage: the same pages 2-4 times, then the app stopped it for repeating."""
        job = "What is the latest Python version and what is new in it? Search the web."
        self.say(job,
                 [("done", {"answer": "1. Latest version? (from memory, not checked yet)"})],
                 [("web_fetch", {"url": "https://hf.co/nomic"})],
                 [("web_fetch", {"url": "https://hf.co/nomic/"})],
                 "stop")
        self.assertIn("You opened this page already", self.all_answers())

    def test_asking_for_more_time_three_times_closes_the_step_not_asks(self):
        """Bench 038 web_decompile: stuck refused twice, the third went through and the job ended asking the user."""
        job = "What is the latest Python version and what is new in it? Search the web."
        self.say(job,
                 [("done", {"answer": "1. Latest version? (from memory, not checked yet)"})],
                 [("web_search", {"query": "latest python release"})],
                 [("stuck", {"why": "Pages cut short; I would like one more source."})],
                 [("stuck", {"why": "Pages cut short; I would like one more source."})],
                 [("stuck", {"why": "Pages cut short; I would like one more source."})],
                 "stop")
        kinds = [x["kind"] for x in self.plan()]
        self.assertNotIn("ask", kinds[:4])
        self.assertIn("Still open", " ".join(str(x["answer"]) for x in self.plan()))

    def test_stuck_without_a_reason_and_the_source_list(self):
        """Bench 038 research_install: stuck "n/a" x3 (it wanted web_fetch after the budget) became an ask; web answers lacked sources."""
        job = "What is the latest Python version and what is new in it? Search the web."
        said = self.say(job,
                        [("done", {"answer": "1. Latest version? (from memory, not checked yet)"})],
                        [("web_fetch", {"url": "https://hf.co/nomic"})],
                        [("stuck", {"why": "n/a"})],
                        "stop")
        self.assertIn("stuck needs a real reason", self.all_answers())
        self.assertNotIn("ask", [x["kind"] for x in self.plan()][:3])
        from core.workplan import driver
        self.say("continue", [("done", {"answer": "Python 3.15 (https://hf.co/nomic)"})], [("done", {"answer": "checked"})],
                 [("done", {"answer": "clear: 3.15", "choice": "clear"})], [("done", {"answer": "done"})], "Python 3.15 is the latest.")
        self.assertTrue(driver)
        self.assertIn("Sources (pages the app opened in this job):\n- https://hf.co/nomic", "".join(self.told))

    def test_the_users_choice_goes_into_the_card(self):
        from core.workplan import results, store
        self.say("Change the wait between web searches in your settings to 20 seconds.",
                 [("done", {"answer": "set web.gap = 20"})], "OK to change 8 -> 20?")
        self.say("yes", "Done.")
        asked = [x for x in self.plan() if x["kind"] == "ask"][0]
        self.assertIn("The user answered: yes", str(asked["answer"]))
        rid = results.save("advise", "json or sqlite for the shelf", "SQLite is better past 100k books; JSON is fine now.", [])
        results.add_reply(rid, "keep JSON")
        self.assertIn("user chose: keep JSON", results.match("json or sqlite for the shelf")[0]["answer"])
        self.assertTrue(store)


class RecipeWords(unittest.TestCase):
    def test_save_and_run_by_name(self):
        from core.workplan import recipes
        self.assertEqual(recipes.wants_save("Save that as a recipe called Weekly Check."), "weekly check")
        self.assertEqual(recipes.wants_save("save this"), "")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(recipes.save(tmp, "weekly check", "In C:\\p, find out why X, then fix it."), "weekly check")
            self.assertEqual(recipes.expand(tmp, "run weekly check")[0], "weekly check")
            self.assertEqual(recipes.expand(tmp, "Run the recipe 'weekly check' again.")[0], "weekly check")
            self.assertEqual(recipes.expand(tmp, "run the tests"), ("", ""))             # only names that exist
            self.assertIn("weekly check", recipes.listing(tmp))


class RecipeWalked(Drive):
    def test_a_job_saved_and_run_again(self):
        from core.workplan import recipes
        job = f"In {self.play}, explain what by_year in shelf/report.py does. Don't change anything."
        self.say(job, "stop")
        self.say("save that as a recipe called year check", "Saved.")
        self.assertEqual(recipes.load(self.app.base).get("year check"), job)
        self.say("run year check", "stop")
        self.assertIn("Recipe \"year check\"", self.note(-1) if self.sent else "")


if __name__ == "__main__":
    unittest.main()



class WholePageWhileOpen(Drive):
    def test_a_page_stays_whole_while_its_step_is_open(self):
        """12-20 task llama_settings: in a driver job the model saw only the first 300 characters of every page it opened (the
        app's short note took the page's place at once), then fetched the same pages again and again."""
        page = "Model card\n" + "filler line about the menu\n" * 40 + "Recommended: temperature 0.6, top_p 0.95, top_k 20\n"
        job = "What is the latest Python version and what is new in it? Search the web."
        self.say(job,
                 [("done", {"answer": "1. Latest version? (from memory, not checked yet)"})],
                 [("web_fetch", {"url": "https://example.org/card"})],
                 [("done", {"answer": "temperature 0.6 https://example.org/card"})],
                 "stop", web=page)
        after = " ".join(str(m.get("content")) for m in self.sent[2]["messages"])
        self.assertIn("temperature 0.6, top_p 0.95", after)

    def test_no_tools_once_every_step_is_done(self):
        """12-20 task 047: done was still offered after the last step: the model called it 6 times, the app stopped it for
        repeating, and "I stopped: I was repeating done" ended the user's answer."""
        job = f"In {self.play}, where is LOAN_DAYS set? Don't change anything."
        self.say(job,
                 [("done", {"answer": "found", "items": [{"file": self.p("shelf", "lending.py"), "line": 8, "what": "LOAN_DAYS = 14"}]})],
                 [("done", {"answer": "LOAN_DAYS is set to 14 in shelf/lending.py line 8."})],
                 "It is set in shelf/lending.py, line 8.")
        self.assertEqual(self.offered(2), set())

    def test_a_page_put_away_says_so_and_how_to_see_it(self):
        """12-20 task 047: pages put away to save room showed as a 300-char stub with no word that they were cut, and reopening
        was refused as "its whole text is above"."""
        from unittest import mock
        from core.workplan import store
        keep = store.keep

        def keep_and_fold(chat, number, *a, **k):     # as view.too_big does when the step grows: call 2 is put away at call 4
            keep(chat, number, *a, **k)
            if number == 4:
                store.fold(chat, [2])
        page = "Model card\n" + "filler line about the menu\n" * 40 + "Recommended: temperature 0.6\n"
        job = "What is the latest Python version and what is new in it? Search the web."
        with mock.patch.object(store, "keep", keep_and_fold):
            self.say(job,
                     [("done", {"answer": "1. Latest version? (from memory, not checked yet)"})],
                     [("web_fetch", {"url": "https://example.org/card"})],
                     [("web_search", {"query": "x"})],
                     [("web_search", {"query": "y"})],
                     [("web_fetch", {"url": "https://example.org/card"})],
                     "stop", web=page)
        prompt = " ".join(str(m.get("content")) for m in self.sent[4]["messages"])
        self.assertIn("put away to save space: web_fetch https://example.org/card", prompt)
        self.assertIn("look_again with call 2 shows it again", " ".join(a for i in range(len(self.sent)) for a in self.tool_answers(i)))


class SubFolderJob(Drive):
    """12-20 task hwmon: "In ...\\playground\\real\\hwmon, build ..." ran the PLAYGROUND's 15 tests (OK) instead of hwmon's (3 failed)."""

    def make(self):
        hw = self.play / "real" / "hw"
        (hw / "tests").mkdir(parents=True)
        (hw / "m.py").write_text("def f():\n    return 1\n")
        (hw / "tests" / "test_m.py").write_text("import unittest\nimport m\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(m.f(), 2)\n")
        return hw

    def answers(self):
        return " ".join(a for i in range(len(self.sent)) for a in self.tool_answers(i))

    def test_the_named_folder_inside_the_project_is_the_jobs_folder(self):
        hw = self.make()
        self.say(f"In {hw}, the tests fail. Find out why and fix the code so all tests pass.", "stop")
        first = " ".join(str(m.get("content")) for m in self.sent[0]["messages"])
        self.assertIn("test_m.T.test_f", first)                 # hw's own test, not the playground's
        self.assertIn("Ran 1 test", first)

    def test_a_folder_before_a_colon_is_the_folder(self):
        """12-21 task habits2: "In ...\\habits2: add habits, ..." ran the playground's 18 tests and called the new program right."""
        hw = self.make()
        self.say(f"The tests fail in {hw}: find out why and fix the code so all tests pass.", "stop")
        self.assertIn("Ran 1 test", " ".join(str(m.get("content")) for m in self.sent[0]["messages"]))

    def test_no_folder_named_the_jobs_own_part_counts(self):
        from unittest import mock
        from core.workplan import driver, store
        hw = self.make()

        class Me(driver.Driver):
            mine, lt = True, mock.Mock(goal_id=1)
        calls = [{"ok": 1, "tool": "write_file", "what": str(hw / "m.py")}, {"ok": 1, "tool": "write_file", "what": str(hw / "tests" / "test_m.py")}]
        with mock.patch.object(store, "job_calls", lambda g: calls):
            self.assertEqual(Path(Me._own_folder(Me.__new__(Me), str(self.play))), hw.resolve())
        calls.append({"ok": 1, "tool": "edit_file", "what": str(self.play / "shelf" / "store.py")})
        with mock.patch.object(store, "job_calls", lambda g: calls):
            self.assertEqual(Me._own_folder(Me.__new__(Me), str(self.play)), str(self.play))

    def test_numbers_in_code_are_not_held(self):
        """The number check (facts must stand in a tool answer) held 0.0, 1.0 and test data in .py files three times."""
        hw = self.make()
        self.say(f"In {hw}, the tests fail. Find out why and fix the code so all tests pass.",
                 [("done", {"answer": "found", "items": [{"file": str(hw / "m.py"), "line": 2, "what": "returns 1, test wants 2"}]})],
                 [("write_file", {"path": str(hw / "m.py"), "content": "TIMEOUT = 37.5\n\n\ndef f():\n    return 2\n"})],
                 "stop")
        self.assertNotIn("stand in no tool answer", self.answers())
        self.assertIn("TIMEOUT = 37.5", (hw / "m.py").read_text())


class NamedFileIsNoScratch(unittest.TestCase):
    def test_a_file_the_user_names_is_not_scratch(self):
        """12-20 task linecheck: check_lines.py (asked for by name) was refused 4x as "a scratch file"; the model renamed it."""
        from core.workplan import driver
        asked = "write a Python script check_lines.py (standard library only)"
        self.assertEqual(driver.off_path("change", "C:/r/check_lines.py", "C:/r", asked), "")
        self.assertIn("scratch", driver.off_path("change", "C:/r/check_tmp.py", "C:/r", asked))
        self.assertIn("scratch", driver.off_path("change", "C:/r/check_lines.py", "C:/r", ""))


class LookSeesLogs(unittest.TestCase):
    def test_look_searches_log_files(self):
        """12-21 task logtimes: look called a 490 KB sample.log "NOT THERE" (.log not a text type, over the size limit)."""
        from core.workplan import moves
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "sample.log").write_text("x\n" * 200_000 + "I slot print_timing: prompt eval time = 3290 ms\n")
            self.assertIn("sample.log:200001", moves.look(tmp, ["prompt eval time"]))


class WriteStepRunsOwnScript(unittest.TestCase):
    def test_only_this_jobs_script_runs_and_nothing_chained(self):
        """12-21 task logtimes2: the README wanted the tool's --summary; the write step could not run it, so the model read the
        490 KB log two lines at a time for over an hour. Now: python + a script this job wrote, one plain command."""
        from types import SimpleNamespace
        from core.workplan import driver
        me = SimpleNamespace(_own_scripts=lambda: [r"C:\\p\\real\\lt\\logtimes.py"])
        ok = lambda c: driver.Driver.run_allowed(me, c)
        self.assertEqual(ok("python logtimes.py sample.log --summary"), "")
        self.assertEqual(ok(r'"C:\\Users\\Ghost\\ai-agent\\python3152\\python.exe" logtimes.py sample.log --summary'), "")
        self.assertIn("not a script this job wrote", ok("python other.py"))
        self.assertIn("plain command", ok("python logtimes.py sample.log > out.txt"))
        self.assertIn("plain command", ok("python logtimes.py x; del *"))
        self.assertIn("runs python", ok("del sample.log"))
        self.assertTrue(driver._WANTS_OUTPUT.search("Write README.md with how to use it and the --summary of sample.log."))
        self.assertFalse(driver._WANTS_OUTPUT.search("Write a short README.md."))
