"""The words of a note are no command (core/only_text.py)."""
import unittest

from core import his_browser, only_text

NOTE = "Add-Content 'research/ignore_urls.txt' @'`nreason | expired deal (hand-check): sold out | https://slickdeals.net/f/19160176-32gb-ddr5-\nsecond | https://x.test\n'@"


class OnlyText(unittest.TestCase):
    def test_his_note(self):
        self.assertTrue(his_browser.opened_by(NOTE))
        self.assertEqual(his_browser.opened_by(only_text.bare(NOTE)), "")
        self.assertIn("ignore_urls.txt", only_text.bare(NOTE))

    def test_other_ways_to_write(self):
        for c in ("Set-Content -Path notes.md -Value 'Remove-Item x | https://x.test' -Encoding utf8", "@'\na | https://x.test\n'@ | Add-Content 'a b.csv'", "Add-Content a.txt 'one'; Add-Content b.log \"two | https://x.test\"", "'a | https://x.test' | Out-File -Append -FilePath a.txt"):
            self.assertNotEqual(only_text.bare(c), c, c)
            self.assertNotIn("https", only_text.bare(c))

    def test_everything_else_stays_as_it_is(self):
        for c in ("Add-Content run.ps1 'start https://x.test'", "Add-Content a.txt 'x'; start https://x.test", "Add-Content a.txt \"$(start https://x.test)\"", "Add-Content a.txt 'x' | start https://x.test",
                  "Add-Content a.txt 'x'\nstart https://x.test", "@\"\n$(start https://x.test)\n\"@ | Set-Content a.txt", "Set-Content a.txt (start https://x.test)", "powershell -c \"start https://x.test\"", "Add-Content a.txt 'x' & start https://x.test",
                  "Add-Content a.txt 'it''s' ; iex 'start https://x.test'", "echo 'a | https://x.test'", "Set-Content a.py 'import webbrowser'; python a.py"):
            self.assertEqual(only_text.bare(c), c, c)
        self.assertEqual(only_text.bare(NOTE, "cmd"), NOTE)


if __name__ == "__main__":
    unittest.main()
