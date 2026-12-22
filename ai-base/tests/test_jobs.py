"""Jobs as flowcharts (core/workplan/jobs.py): sorting a message into a job, and the new jobs walked by the driver: answer (nothing
found -> the steps that build on it go), create (the app checks the new file; a broken one gets a fix round), change (rename)."""
import unittest
from pathlib import Path

from core.workplan import jobs
from tests.test_driver import Drive


class Sorting(unittest.TestCase):
    def test_jobs(self):
        cases = {
            "In C:\\p, the tests fail. Find out why and fix the code so all tests pass.": "fix",
            "In C:\\p, add a count() method to Shelf with a test.": "feature",
            "In C:\\p, rename the Book field loaned_to to borrower everywhere. All tests must pass.": "change",
            "Explain what by_year in shelf/report.py does. Don't change anything.": "answer",
            "Where is LOAN_DAYS set in the project?": "answer",
            "Why does overdue() in shelf/lending.py miss a book? Don't change anything.": "investigate",
            "Write a script tools/count_books.py that prints how many books there are.": "create",
            "Summarize shelf/persist.py into docs/PERSIST.md": "transform",
            "hi, how are you?": "",
            "Tell me a joke": "",
            "What is the capital of France?": "",
        }
        for message, job in cases.items():
            self.assertEqual(jobs.classify(message), job, message)

    def test_a_web_page_to_read_is_web_research_not_an_app_setting(self):
        """12-20 task llama_settings: "In C:\\..., find the model page on Hugging Face ... every llama.cpp setting they recommend
        ... Write REPORT.md" went to the App job (settings!), then would have gone to advise ("recommend") and create."""
        m = ("In C:\\p\\real\\x: find the model page of Foo-7B on Hugging Face. Pull out every llama.cpp setting they "
             "recommend and say whether our build has each flag (see help.txt here). Write REPORT.md in this folder.")
        self.assertEqual(jobs.classify(m), "research")
        self.assertEqual([s[0] for s in jobs.steps("research", m)], ["decide", "web", "understand", "write"])   # no pick, no ask
        self.assertEqual(jobs.classify("Change the wait between web searches in your settings to 9 seconds."), "app")
        self.assertEqual(jobs.classify("In C:\\p, should we keep JSON or switch to SQLite? Recommend one."), "advise")

    def test_research_then_build_is_two_jobs(self):
        """12-20 task humantype: "and then" inside a sentence split the build part from its tests, and "what the research found"
        (a noun) made the build part a research job: the code would never have been written."""
        m = ("In C:\\p\\real\\ht, research on the web how people type, then build a small Python tool that types a text: "
             "type_text(text) waits 3 seconds and then sends the keys. Tests in tests/ cover the plan. Write README.md with what the "
             "research found.")
        self.assertEqual([j for j, _ in jobs.recipe(m)], ["research", "feature"])
        self.assertIn("Tests in tests/", jobs.recipe(m)[1][1])

    def test_draft_tokens_are_no_message_draft(self):
        """12-21 task logtimes: "the overall draft acceptance" (speculative decoding) sent a code task to the communicate job."""
        m = ("In C:\\p\\real\\lt, write a Python tool logtimes.py that reads a llama-server log; --summary prints the overall "
             "draft acceptance in %. Tests in tests/ must pass.")
        self.assertEqual(jobs.classify(m), "feature")
        self.assertEqual(jobs.classify("Draft a short message to the team about the new loan period."), "communicate")

    def test_target_and_source(self):
        self.assertEqual(jobs.target("Write a script tools/count_books.py that prints it."), "tools/count_books.py")
        self.assertEqual(jobs.source("Convert docs/LENDING.md into docs/lending.html"), "docs/LENDING.md")
        self.assertEqual(jobs.target("Convert docs/LENDING.md into docs/lending.html"), "docs/lending.html")

    def test_every_job_ends_in_a_known_state(self):
        """No app step without a rule set that only names actions the driver has; every loop has a limit."""
        from core.workplan import driver
        for name, job in jobs.JOBS.items():
            for kind, title, app, rules in job["steps"]:
                for key, action in rules.items():
                    if key.startswith("_"):               # markers for jobs.steps (_options, _target), not outcomes
                        continue
                    self.assertTrue(hasattr(driver.Driver, f"_act_{action}"), f"{name}: {action}")
                    if action == "repair":
                        self.assertIn(name, jobs.LIMITS)


class Picking(unittest.TestCase):
    def test_the_model_picks_only_listed_jobs(self):
        seen = {}

        def ask(question, shape, system):
            seen["q"] = question
            return {"job": "investigate"}
        self.assertEqual(jobs.pick(ask, "The shelf report looks odd lately, can you look into it?"), "investigate")
        self.assertIn("- answer:", seen["q"])
        self.assertIn("- none:", seen["q"])
        self.assertEqual(jobs.pick(lambda q, s, y: {"job": "dance"}, "x"), "")
        self.assertEqual(jobs.pick(lambda q, s, y: {"job": "none"}, "x"), "")

        def broken(q, s, y):
            raise RuntimeError("no model")
        self.assertEqual(jobs.pick(broken, "x"), "")


class Recipes(unittest.TestCase):
    def test_split_only_when_it_is_really_two_jobs(self):
        self.assertEqual([j for j, _ in jobs.recipe("In C:\\p, find out why loading loses the date, then fix it.")], ["investigate", "fix"])
        self.assertEqual([j for j, _ in jobs.recipe("In C:\\p, explain how saving works, then summarize shelf/persist.py into docs/P.md.")],
                         ["answer", "transform"])
        self.assertEqual(jobs.recipe("In C:\\p, a user says X is wrong. Find the cause, add a test that shows it, then fix it."), [])
        self.assertEqual(jobs.recipe("In C:\\p, the tests fail. Find out why and fix the code. Afterward, reset this project."), [])
        three = jobs.recipe("In C:\\p, find out where the loan period is set, then change it to 21 days everywhere, then write docs/LOANS.md about it.")
        self.assertEqual([j for j, _ in three], ["investigate", "change", "create"])
        part = jobs.recipe("In C:\\p, find out why loading loses the date, then fix it.")[1][1]
        self.assertTrue(part.startswith("In C:\\p,"))                     # the place is carried into the later job


class Walked(Drive):
    def fixed(self):
        for _, fix in self.fixes():
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")

    def test_answer_nothing_found(self):
        job = f"In {self.play}, where does the shelf send e-mails? Don't change anything."
        self.say(job, [("done", {"answer": "Nothing in the project sends e-mails."})], "Nothing sends e-mails; I looked in shelf/.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["find", "understand"])
        self.assertEqual(plan[1]["sure"], "dropped")
        self.assertIn("NOTHING WAS FOUND", self.note(1))
        self.assertNotIn("edit_file", self.offered(0))

    def test_look_is_the_find_move(self):
        job = f"In {self.play}, where is by_year defined? Don't change anything."
        self.say(job, [("look", {"words": ["by_year"]})],
                 [("done", {"answer": "In report.py.", "items": [{"file": self.p("shelf", "report.py"), "line": 12, "what": "by_year"}]})], "stop")
        first = self.offered(0)
        self.assertIn("look", first)
        self.assertNotIn("list_folder", first)
        self.assertNotIn("search_files", first)
        said = " ".join(self.tool_answers(1))
        self.assertIn("FOUND", said)
        self.assertIn("shelf/report.py:", said)
        self.assertIn("call 1 look by_year", self.note(1))

    def test_look_stays_in_allowed_folders(self):
        import json
        path = Path(self.base) / "config" / "settings.json"
        st = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        st["folders"], st["any_folder"] = ["/nowhere/else"], False
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(st), encoding="utf-8")
        job = f"In {self.play}, where is by_year defined? Don't change anything."
        self.say(job, [("look", {"words": ["by_year"]})], "stop")
        self.assertIn("not one of the folders", " ".join(self.tool_answers(1)))

    def test_recipe_investigate_then_fix(self):
        job = f"In {self.play}, find out why by_year in shelf/report.py gives the years in the wrong order, then fix it."
        report = self.p("shelf", "report.py")
        self.say(job,
                 [("done", {"answer": "by_year sorts by count.", "items": [{"file": report, "line": 12, "what": "sorts by count"}]})],
                 [("done", {"answer": "sorted(..., key=kv[1]) orders by count, not year."})],
                 "stop")
        plan = self.plan()
        kinds = [s["kind"] for s in plan]
        self.assertEqual(kinds[:3], ["check", "find", "understand"])          # investigate (tests? kept: the project has tests)
        self.assertEqual(kinds[3:], ["check", "change", "check"])           # fix, without a second find
        note = self.note(1)
        self.assertIn("THIS JOB: 1 of 2 (investigate)", note)
        self.assertIn("AFTER THIS JOB: job 2 (fix)", note)
        self.assertIn("-- job 2 of 2: fix", note)

    def test_second_failed_fix_round_investigates_first(self):
        self.say(self.job(""), [self.found()], self.fixes()[:1], [("done", {"answer": "Fixed one."})],
                 self.fixes()[1:2], [("done", {"answer": "Fixed another."})], "stop")
        kinds = [s["kind"] for s in self.plan()]
        self.assertIn("understand", kinds)
        self.assertLess(kinds.index("understand"), len(kinds) - 2)

    def test_the_file_a_job_makes_is_not_missing(self):
        """Bench 004 summarize: docs/PERSIST.md (the output) was taken for a missing file and the job became one ask step."""
        job = f"In {self.play}, summarize shelf/report.py into docs/REPORT.md for a new team member."
        self.say(job, "stop")
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "write", "check"])

    def test_find_may_name_the_file_the_job_makes(self):
        """Bench 0724 make_script / reserve: find's done named the file still to be made and the app said "no such file"."""
        job = f"In {self.play}, write a script tools/overdue_report.py that prints the overdue titles."
        self.say(job, [("done", {"answer": "what the script needs", "items": [
            {"file": "tools/overdue_report.py", "line": 1, "what": "the new script goes here"}]})], "stop")
        self.assertNotIn("no such file", " ".join(self.tool_answers(1)))
        self.assertTrue(self.plan()[0]["done"])

    def test_operate_with_the_projects_own_commands(self):
        """The pretend PC (ops/ops.py, round6): status, decide, act with project_command + args, status again. Nothing real installed."""
        import json
        from tasks import reset_playground
        (self.play / "ops").mkdir()
        (self.play / "ops" / "ops.py").write_text(reset_playground.OPS, encoding="utf-8")
        (self.play / "ops" / "env.json").write_text(reset_playground.ENV, encoding="utf-8")
        job = f"In {self.play}, install requests on the pretend PC and set log_level to debug."
        self.assertEqual(jobs.classify(job), "operate")
        self.say(job,
                 [("done", {"answer": "install requests; set log_level debug"})],
                 [("project_command", {"name": "install", "args": ["requests;", "rm"]}),
                  ("project_command", {"name": "install", "args": ["requests"]}),
                  ("project_command", {"name": "set", "args": ["log_level", "debug"]})],
                 [("done", {"answer": "Installed requests, set log_level to debug."})],
                 "Done: requests is installed and log_level is debug.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["check", "decide", "change", "check"])
        self.assertTrue(all(s["done"] for s in plan))
        env = json.loads((self.play / "ops" / "env.json").read_text(encoding="utf-8"))
        self.assertEqual(env["installed"]["requests"], "2.32.3")
        self.assertEqual(env["settings"]["log_level"], "debug")
        self.assertIn("only plain words", " ".join(self.tool_answers(2)))
        self.assertIn("project_command", self.offered(1))

    def test_change_after_a_stuck_find_is_not_blocked(self):
        """Bench 016 rename r1: the find step ended with stuck (nothing kept), and the old rails rule refused 16 edits in the change step."""
        self.fixed()
        store = self.p("shelf", "store.py")
        job = f"In {self.play}, rename the Shelf method tagged to with_tag everywhere. All tests must pass."
        self.say(job, [("stuck", {"why": "I cannot find a JSON file"})], [("done", {"answer": "Go on without it."})],
                 "Should I go on without the JSON file?")
        self.assertIn("asks the USER", " ".join(self.tool_answers(2)))
        self.say("Yes, go on.", [("edit_file", {"path": store, "old_text": "def tagged(", "new_text": "def with_tag("})], "stop")
        self.assertNotIn("nothing is kept yet", " ".join(self.tool_answers(-1)))
        self.assertIn("def with_tag(", Path(store).read_text(encoding="utf-8"))

    def test_reading_a_folder_lists_it(self):
        job = f"In {self.play}, where is by_year defined? Don't change anything."
        self.say(job, [("read_file", {"path": str(self.play / "shelf")})], "stop")
        said = " ".join(self.tool_answers(1))
        self.assertIn("holds:", said)
        self.assertNotIn("list_folder", said)

    def test_analyze_computes_with_table(self):
        (self.play / "data").mkdir()
        (self.play / "data" / "loans.csv").write_text("title,person,days_out\nDune,Ann,10\nDune,Bob,20\nEmma,Ann,6\n", encoding="utf-8")
        job = f"In {self.play}, in the data file data/loans.csv, who borrowed the most books and what is the average days_out?"
        self.assertEqual(jobs.classify(job), "analyze")
        self.say(job,
                 [("done", {"answer": "data/loans.csv: title, person, days_out.", "items": [{"file": self.p("data", "loans.csv"), "line": 1, "what": "columns"}]})],
                 [("table", {"file": "data/loans.csv", "group_by": "person"}), ("table", {"file": "data/loans.csv", "op": "avg", "col": "days_out"})],
                 [("done", {"answer": "Ann borrowed most (2); average days_out is 12."})], "Ann, 12 days.")
        said = " ".join(self.tool_answers(2))
        self.assertIn("Ann: 2", said)
        self.assertIn("(all rows): 12", said)
        self.assertIn("table", self.offered(1))
        self.assertTrue(all(s["done"] for s in self.plan()))

    def test_research_walked_with_sources_checked(self):
        """12-20: research = questions -> find -> answers -> doc -> app checks every source file named exists."""
        from tasks import reset_playground
        for name, text in reset_playground.NOTES.items():
            (self.play / name).parent.mkdir(parents=True, exist_ok=True)
            (self.play / name).write_text(text, encoding="utf-8")
        job = (f"In {self.play}, research what the team decided about late fees, using the notes in notes/. "
               "Write docs/FEES.md with the note file for each point.")
        self.assertEqual(jobs.classify(job), "research")
        note = self.p("notes", "2026-03-02_meeting.md")
        self.say(job,
                 [("done", {"answer": "1. What is the current fee?\n2. What did it replace?"})],
                 [("done", {"answer": "found", "items": [{"file": note, "line": 6, "what": "0.25 per day, cap 5.00"}]})],
                 [("done", {"answer": "0.25 per day (2026-03-02_meeting.md) replaced 0.10."})],
                 [("write_file", {"path": self.p("docs", "FEES.md"), "content": "# Fees\n0.25 per day (notes/2026-03-02_meeting.md), "
                                  "see also notes/2026-04-01_meeting.md\n"})],
                 [("done", {"answer": "docs/FEES.md"})],
                 [("edit_file", {"path": self.p("docs", "FEES.md"), "old_text": ", see also notes/2026-04-01_meeting.md", "new_text": ""})],
                 [("done", {"answer": "Removed the made-up source."})],
                 "Wrote docs/FEES.md.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan][:5], ["decide", "find", "understand", "write", "check"])
        self.assertIn("NOT in the project", " ".join(self.tool_answers(-1)) + " ".join(str(s) for s in plan))
        self.assertTrue(all(s["done"] for s in plan))

    def test_research_without_a_doc_answers_the_user(self):
        job = f"In {self.play}, research how lending works across the code and tell me."
        self.assertEqual(jobs.classify(job), "research")
        self.assertEqual([k for k, *_ in jobs.steps("research", job)], ["decide", "find", "understand"])

    def test_advise_and_communicate_sort_and_change_nothing(self):
        advise = f"In {self.play}, should we keep saving the shelf as JSON or switch to SQLite? Recommend one. Don't change any files."
        draft = f"In {self.play}, draft a short message to the team about overdue(). Show me the draft first."
        self.assertEqual(jobs.classify(advise), "advise")
        self.assertEqual(jobs.classify(draft), "communicate")
        self.assertEqual([k for k, *_ in jobs.steps("advise", advise)], ["find", "decide", "web", "web", "understand", "decide"])
        self.assertEqual([k for k, *_ in jobs.steps("communicate", draft)], ["find", "decide", "ask"])
        self.assertEqual(jobs.classify(f"In {self.play}, write the announcement into docs/NEWS.md."), "create")
        self.say(draft, [("done", {"answer": "Shelf in store.py", "items": [{"file": self.p("shelf", "store.py"), "line": 1, "what": "Shelf"}]})],
                 [("done", {"answer": "Hi team, overdue() now lists books out more than 14 days."})],
                 [("done", {"answer": "asked"})],
                 "Here is the draft: ... May it go out as it is? Nothing was sent.")
        self.assertIn("asks the USER", " ".join(self.tool_answers(3)))          # done in the ask step is refused: the user answers
        self.assertFalse(any(c for c in self.plan() if c["kind"] in ("change", "write")))

    def test_files_a_test_run_leaves_are_caught_and_removed(self):
        """Bench 0844 bug_hunt: the model's new test saved shelf.json into the project; it stayed there."""
        self.fixed()
        store = self.p("shelf", "store.py")
        Path(store).write_text(Path(store).read_text(encoding="utf-8").replace(
            "return [b for b in self.books.values() if tag in b.tags]", "return [b for b in self.books.values() if tag in b.tags][:1]"), encoding="utf-8")
        job = (f"In {self.play}, a user says: \"tagged() only ever gives me one book.\" Find the cause, add a test that shows it, then fix it. "
               "All tests must pass.")
        junk = "import unittest\n\n\nclass J(unittest.TestCase):\n    def test_j(self):\n        open('junk.json', 'w').write('{}')\n        from shelf import Book, Shelf\n        s = Shelf()\n        s.books = {i: Book(str(i), 'x', 1, tags=['t']) for i in (1, 2)}\n        self.assertEqual(len(s.tagged('t')), 2)\n"
        self.say(job,
                 [("done", {"answer": "tagged() cuts the list.", "items": [{"file": store, "line": 26, "what": "[:1]"}]})],
                 [("write_file", {"path": self.p("tests", "test_junk.py"), "content": junk}), ("done", {"answer": "tests/test_junk.py"})],
                 [("edit_file", {"path": store, "old_text": "if tag in b.tags][:1]", "new_text": "if tag in b.tags]"}), ("done", {"answer": "fixed"})],
                 "stop")
        said = " ".join(" ".join(self.tool_answers(i)) for i in range(1, 6)) + " ".join(str(s) for s in self.plan()) + self.note(-1)
        self.assertIn("LEFT BEHIND", said)
        self.assertIn("the app removed junk.json", said)   # (the unfixed test makes it again on later runs; the repair step fixes the test)
        # done batched BEFORE write_file in one turn: the write runs first now (bench 0844 reserve)
        self.assertNotIn("No file was changed", " ".join(self.tool_answers(2)))

    def test_a_features_doc_is_to_make_not_missing(self):
        """Bench 0844 reserve: docs/RESERVE.md (asked for, not there yet) was refused as "no such file"."""
        self.fixed()
        job = f"In {self.play}, add a count() method to Shelf with a test. Write a short docs/COUNT.md."
        self.say(job, [("done", {"answer": "found", "items": [{"file": "docs/COUNT.md", "line": 1, "what": "the doc to write"}]})], "stop")
        self.assertNotIn("no such file", " ".join(self.tool_answers(1)))
        self.assertNotIn("NOT THERE", self.note(0))

    def test_a_quote_that_is_not_in_the_file_is_marked(self):
        """12-20 EXTRACT check: code quoted in an item must be in the file, word for word (spaces aside)."""
        job = f"In {self.play}, explain what tagged in shelf/store.py does. Don't change anything."
        self.say(job, [("done", {"answer": "found", "items": [
            {"file": self.p("shelf", "store.py"), "line": 23, "what": "`def tagged(self, tag: str)` is the method"},
            {"file": self.p("shelf", "store.py"), "line": 24, "what": "`return sorted(self.books, key=len)` sorts"}]})], "stop")
        found = self.plan()[0]["answer"]
        self.assertIn("UNVERIFIED", found)
        self.assertEqual(found.count("UNVERIFIED"), 1)

    def test_items_that_say_a_file_is_not_there_or_name_none_are_kept(self):
        """Bench 0926: advise refused twice for "shelf.json: not there" (true) and for "tests/a.py, tests/b.py" in one item;
        rename refused for "file": "(none)"."""
        job = f"In {self.play}, should we keep saving the shelf as JSON or switch to SQLite? Recommend one. Don't change any files."
        self.say(job, [("done", {"answer": "found", "items": [
            {"file": "shelf.json", "what": "no saved file exists on disk"},
            {"file": "tests/test_store.py, tests/test_report.py", "line": 1, "what": "tests"},
            {"file": "(none)", "what": "no JSON file is written anywhere by default"}]})], "stop")
        self.assertNotIn("no such file", " ".join(self.tool_answers(1)))
        found = self.plan()[0]["answer"]
        self.assertIn("not in the project (checked by the app)", found)
        self.assertIn("test_report.py", found)

    def test_web_advise_checks_addresses_and_asks_the_user_to_choose(self):
        """12-20 user: questions about the world are searched; cited addresses must come from this job's results;
        when the choice depends on the user, the app asks before anything is installed."""
        job = "What are the best tools to decompile a Windows .exe written in C++? Compare them and tell me which to use."
        self.assertEqual(jobs.classify(job), "advise")
        self.say(job,
                 [("done", {"answer": "1. Which decompilers exist? (from memory, not checked yet: Ghidra, IDA)"})],
                 [("web_search", {"query": "best decompiler windows exe c++"})],
                 [("done", {"answer": "Nomic 140 MiB https://hf.co/nomic and https://made.up/decompilers"})],
                 [("done", {"answer": "Nomic 140 MiB https://hf.co/nomic"})],
                 [("done", {"answer": "Candidates: A (https://hf.co/nomic), strengths, weaknesses"})],
                 [("done", {"answer": "A: checked by 2 sources"})],
                 [("done", {"answer": "A is free, B costs money: depends on budget", "choice": "user"})],
                 "Which one do you want: A (free) or B (paid)?")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["decide", "web", "web", "understand", "decide", "ask"])
        self.assertIn("made.up/decompilers", " ".join(self.tool_answers(3)))      # refused: not seen in any result
        self.assertIn("web_fetch", self.offered(5))                                 # understand may open one more page
        self.assertIn("CALLS IN THIS STEP", self.note(2))

    def test_a_job_that_installs_asks_the_user_even_when_one_is_clear(self):
        """12-20 user 19:52: before installing, default = ask. Even "find the best" (delegated) and choice clear end in an ask
        step that recommends one, lists the others and labels facts verified / official."""
        job = "What is the best tool to decompile a Windows .exe written in C++? Compare them, find the best one and install it."
        self.say(job,
                 [("done", {"answer": "1. Which decompilers exist? (from memory, not checked yet: Ghidra, IDA)"})],
                 [("web_search", {"query": "best decompiler windows exe c++"})],
                 [("done", {"answer": "Nomic 140 MiB https://hf.co/nomic"})],
                 [("done", {"answer": "Nomic 140 MiB https://hf.co/nomic"})],
                 [("done", {"answer": "Candidates: A (https://hf.co/nomic), strengths, weaknesses"})],
                 [("done", {"answer": "A: checked by 2 sources"})],
                 [("done", {"answer": "A is clearly best: free and current", "choice": "clear"})],
                 "I recommend A. Go with A?")
        plan = self.plan()
        self.assertEqual(plan[-1]["kind"], "ask")
        self.assertIn("RECOMMEND one", plan[-1]["title"])
        self.assertIn("unverified", plan[-1]["title"])
        self.assertNotIn("asked YOU to pick", " ".join(self.tool_answers(6)))

    def test_a_decide_step_has_a_call_limit_too(self):
        """12-20 task llama_settings: a decide step read the same help file 30 times (41 calls); find/understand had a cap, decide not."""
        from core.workplan import flows
        (self.play / "help.txt").write_text("x\n" * 50, encoding="utf-8")
        reads = [[("read_file", {"path": self.p("help.txt"), "start_line": i, "end_line": i + 1})] for i in range(1, flows.LOOK_MAX + 1)]
        self.say("Change the wait between web searches in your settings to 9 seconds.", *reads, "stop")
        self.assertEqual(sorted(self.offered(flows.LOOK_MAX)), ["done", "stuck"])
        self.assertIn("CALLS IN THIS STEP", self.note(3))

    def test_the_json_file_is_the_format_when_no_json_file_exists(self):
        """Bench 1013 rename (and 12-19, 0436, 0926): "the JSON file" hunted on disk, ended in stuck."""
        job = (f"In {self.play}, rename the Shelf method tagged to with_tag everywhere. JSON files saved before this change must "
               "still load. All tests must pass.")
        self.say(job, [("done", {"answer": "found", "items": [{"file": self.p("shelf", "store.py"), "line": 23, "what": "def tagged"}]})], "stop")
        self.assertIn("There is no .json file in the project", self.note(0))

    def test_a_research_result_is_kept_and_shown_to_a_later_job(self):
        from tasks import reset_playground
        for name, text in reset_playground.NOTES.items():
            (self.play / name).parent.mkdir(parents=True, exist_ok=True)
            (self.play / name).write_text(text, encoding="utf-8")
        job = f"In {self.play}, research what the team decided about late fees, using the notes in notes/, and tell me."
        note = self.p("notes", "2026-03-02_meeting.md")
        self.say(job,
                 [("done", {"answer": "1. Current late fee rule?"})],
                 [("done", {"answer": "found", "items": [{"file": note, "line": 6, "what": "0.25 per day, cap 5.00"}]})],
                 [("done", {"answer": "The late fee is 0.25 per day, capped at 5.00 per book (2026-03-02_meeting.md)."})],
                 "The late fee is 0.25 per day, capped at 5.00.")
        from core.workplan import results
        cards = results.match("late fee rule the team decided")
        self.assertEqual(len(cards), 1)
        self.assertIn("0.25", cards[0]["answer"])
        self.say(f"In {self.play}, add late_fee(days) to shelf/store.py following the late fee rule the team decided. Add a test.", "stop")
        self.assertIn("EARLIER RESULTS", self.note(-1) if self.sent else "")

    def test_an_ask_step_offers_no_tools_and_takes_the_message(self):
        """Bench 1013 draft_message: the note said "no tool" but offered done; it wrote the draft AND called done, refused 11x."""
        draft = f"In {self.play}, draft a short message to the team about tagged(). Show me the draft first."
        self.say(draft, [("done", {"answer": "Shelf in store.py", "items": [{"file": self.p("shelf", "store.py"), "line": 1, "what": "Shelf"}]})],
                 [("done", {"answer": "Hi team, tagged() lists the books with a tag."})],
                 [("__text__", "Here is the draft: Hi team, tagged() lists the books with a tag. Nothing was sent. May it go out?"),
                  ("done", {"answer": "asked"})],
                 "Here is the draft again. May it go out as it is?")
        self.assertEqual(self.offered(3), set())
        self.assertIn("shown to the user", " ".join(self.tool_answers(3)))
        self.assertIn("nothing to call", self.note(2))

    def test_a_folder_the_job_makes_and_words_for_a_file_are_kept(self):
        """Bench 1013: chain3 refused "docs" (the folder docs/LOANS.md goes in); advise refused "(no CLI/main)"."""
        self.fixed()
        job = f"In {self.play}, add a count() method to Shelf with a test. Write a short docs/COUNT.md."
        self.say(job, [("done", {"answer": "found", "items": [{"file": "docs", "what": "folder for the doc"},
                                                             {"file": "(no CLI/main)", "what": "nothing runs it"}]})], "stop")
        self.assertNotIn("no such file", " ".join(self.tool_answers(1)))

    def test_web_job_bugs_of_bench_1101(self):
        """1101: choice "user" in the QUESTIONS step made the app ask before any search; page addresses as items were refused
        as "no such file"."""
        job = "What are the best tools to decompile a Windows .exe written in C++? Compare them and tell me which to use."
        self.say(job,
                 [("done", {"answer": "1. Which decompilers? (from memory, not checked yet)", "choice": "user"})],
                 [("web_search", {"query": "decompiler c++ exe"})],
                 [("done", {"answer": "found", "items": [{"file": "https://hf.co/nomic", "what": "a page"},
                                                         {"file": "hf.co/nomic", "what": "same page"}]})],
                 "stop")
        kinds = [x["kind"] for x in self.plan()]
        self.assertNotIn("ask", kinds[:3])
        self.assertNotIn("no such file", " ".join(self.tool_answers(3)))
        self.assertNotIn("choice", self.note(0).split("WHEN DONE")[1].split("\n")[0])

    def test_operate_change_step_has_no_edit_tools(self):
        """1101 op_unknown: fancylib could not be installed, so it typed it into ops/env.json with edit_file."""
        from tasks import reset_playground
        (self.play / "ops").mkdir()
        (self.play / "ops" / "ops.py").write_text(reset_playground.OPS, encoding="utf-8")
        (self.play / "ops" / "env.json").write_text(reset_playground.ENV, encoding="utf-8")
        job = f"In {self.play}, install fancylib on the pretend PC in ops/ with the project's own commands."
        self.say(job, [("done", {"answer": "install fancylib"})], "stop")
        self.assertIn("project_command", self.offered(1))
        self.assertNotIn("edit_file", self.offered(1))
        self.assertNotIn("write_file", self.offered(1))

    def test_answer_walked(self):
        job = f"In {self.play}, explain what by_year in shelf/report.py does. Don't change anything."
        self.say(job, [("done", {"answer": "by_year groups books by year.", "items": [{"file": self.p("shelf", "report.py"), "line": 12, "what": "by_year"}]})],
                 [("done", {"answer": "It counts books per year and sorts by count."})], "It counts books per year.")
        plan = self.plan()
        self.assertEqual([(s["kind"], s["sure"] != "dropped") for s in plan], [("find", True), ("understand", True)])
        self.assertTrue(all(s["done"] for s in plan))

    def test_create_checks_the_file_and_repairs_it(self):
        self.fixed()
        job = f"In {self.play}, write a script tools/count_books.py that prints how many books a new Shelf has."
        self.say(job,
                 [("done", {"answer": "Shelf is in shelf/store.py.", "items": [{"file": self.p("shelf", "store.py"), "line": 7, "what": "class Shelf"}]})],
                 [("write_file", {"path": self.p("tools", "count_books.py"), "content": "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\nfrom shelf import Shelf\nprint(len(Shelf().books)\n"})],
                 [("done", {"answer": "tools/count_books.py"})],
                 [("edit_file", {"path": self.p("tools", "count_books.py"), "old_text": "books)\n", "new_text": "books))\n"})],
                 [("done", {"answer": "Closed the bracket."})],
                 "Wrote tools/count_books.py.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["find", "write", "check", "change", "check"])
        self.assertTrue(all(s["done"] for s in plan))
        self.assertIn("does not compile", plan[2]["answer"])
        self.assertIn("there, compiles", plan[4]["answer"])

    def test_change_runs_the_tests(self):
        self.fixed()
        job = f"In {self.play}, rename the Shelf method tagged to with_tag everywhere. All tests must pass."
        store = self.p("shelf", "store.py")
        self.say(job,
                 [("done", {"answer": "tagged is defined in store.py.", "items": [{"file": store, "line": 25, "what": "def tagged"}]})],
                 [("edit_file", {"path": store, "old_text": "def tagged(", "new_text": "def with_tag("})],
                 [("done", {"answer": "Renamed."})],
                 "Renamed tagged to with_tag.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan][:3], ["find", "change", "check"])
        self.assertTrue(plan[2]["done"])
        self.assertIn("Ran", plan[2]["answer"])


for _name in [n for n in dir(Drive) if n.startswith("test_") and n not in Walked.__dict__]:
    setattr(Walked, _name, None)


if __name__ == "__main__":
    unittest.main()
