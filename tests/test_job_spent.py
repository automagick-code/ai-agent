"""Where the time of a run went (core/job_runs.py spent)."""
import unittest

from core import job_runs


class Spent(unittest.TestCase):
    def test_each_website_and_the_model(self):
        t = lambda name, detail, took: {"type": "tool", "name": name, "detail": detail, "took": took}      # noqa: E731
        got = job_runs.spent([t("web_fetch", "https://www.ebay.com/sch?q=1", 4), t("browser", "https://slickdeals.net/f/1", 10), t("browser", "click", 5), t("web_search", "rtx", 2), t("run_command", "python a.py", 9), {"type": "content", "text": "x"}], 100)
        self.assertEqual(got, {"whole": 100, "model": 70, "other": 9, "sites": [["slickdeals.net", 15, 2], ["ebay.com", 4, 1], ["searching", 2, 1]]})

    def test_nothing_was_done(self):
        self.assertEqual(job_runs.spent([], 3), {"whole": 3, "model": 3, "other": 0, "sites": []})


if __name__ == "__main__":
    unittest.main()
