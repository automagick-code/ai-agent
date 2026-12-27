"""The gates: they speak once, about what is really there, and keep what was mended."""
import unittest

from core.gates import Gates, wanted


class GatesTest(unittest.TestCase):
    def setUp(self):
        self.g = Gates(lambda n: r"C:\Tools\ffmpeg" if n == "ffmpeg" else "")

    def run_(self, command):
        return self.g.before("run", {"what": "command", "target": command})

    def test_names(self):
        self.assertEqual(wanted("winget install --id Gyan.FFmpeg -e"), ["ffmpeg"])
        self.assertEqual(wanted("winget install -s winget EclipseAdoptium.Temurin.25.JDK; echo x"), ["jdk"])
        self.assertEqual(wanted("pip install 'rich==13' pillow[x] -r req.txt"), ["rich", "pillow"])
        self.assertEqual(wanted("pip install -e ."), [])
        self.assertEqual(wanted("winget search ffmpeg"), [])

    def test_what_is_there_is_not_installed_but_he_may_insist(self):
        self.assertIn(r"C:\Tools\ffmpeg", self.run_("winget install Gyan.FFmpeg"))
        self.assertEqual(self.run_("winget install Gyan.FFmpeg"), "")
        self.assertEqual(self.run_("winget install Ghidra"), "")

    def test_an_own_program_only_after_a_look(self):
        big = {"path": "dis.py", "content": "x = 1\n" * 60}
        self.assertEqual(self.g.before("write_file", big, "coding"), "")
        self.assertEqual(self.g.before("write_file", {"path": "a.md", "content": big["content"]}, "run"), "")
        self.assertEqual(self.g.before("write_file", {"path": "a.py", "content": "print(1)\n"}, "run"), "")
        self.assertIn("NOT WRITTEN", self.g.before("write_file", big, "run"))
        self.assertEqual(self.g.before("write_file", big, "run"), "")
        g = Gates(lambda n: "")
        g.before("web_search", {"query": "disassembler"})
        self.assertEqual(g.before("write_file", big, "run"), "")

    def test_what_was_mended_is_kept(self):
        self.g.after("run", {"target": r"C:\t\analyzeHeadless.bat p -postScript E.java"}, "FAILED (exit code 1): x\nINFO start\nERROR Script not found: E.java")
        self.g.after("run", {"target": "dir"}, "WORKED")
        self.g.after("run", {"target": r"C:\t\analyzeHeadless.bat p -scriptPath s -postScript E.java"}, "WORKED\nfine")
        said = self.g.closing()
        self.assertIn("-scriptPath s", said)
        self.assertIn("Script not found", said)
        self.assertEqual(self.g.closing(), "")


if __name__ == "__main__":
    unittest.main()
