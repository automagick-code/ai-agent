"""The pretend programs of the speedrun: they fail where they should, and nothing is run for real."""
import base64
import json
import tempfile
import unittest
from pathlib import Path

from tasks import fake_pc, playroom


class FakePc(unittest.TestCase):
    def world(self, name):
        root = Path(tempfile.mkdtemp())
        playroom.put(root, fake_pc.JOBS[name]["files"])
        self.real = []
        return fake_pc.World(fake_pc.JOBS[name], root, lambda n, a: self.real.append(a) or "real")

    def run_(self, w, command):
        try:
            return w.execute("run_command", {"command": command})
        except ValueError as exc:
            return f"BAD {exc}"

    def test_the_download_dies_once_then_it_converts(self):
        w = self.world("fake_mp3")
        self.assertIn("not recognized", self.run_(w, "ffmpeg -version"))
        self.assertIn("v1.12", self.run_(w, "winget --version"))
        self.assertIn("Could not find", self.run_(w, "where.exe ffmpeg"))
        self.assertIn("8.0.1", self.run_(w, 'powershell -NoProfile -Command "winget show ffmpeg"'))
        self.assertIn("terminated abnormally", self.run_(w, "winget install Gyan.FFmpeg"))
        self.assertIn("Successfully", self.run_(w, "winget install Gyan.FFmpeg"))
        self.assertIn("8.0.1", self.run_(w, "ffmpeg -version"))
        self.assertIn("192 kb/s", self.run_(w, 'ffmpeg -i "music/rock/night train.wav" -b:a 192k "music/rock/night train.mp3"'))
        self.assertIn("Invalid data", self.run_(w, 'ffmpeg -i "music/slow/old tape.wav" -b:a 192k "music/slow/old tape.mp3"'))
        self.run_(w, "Get-ChildItem -Recurse *.wav | ForEach-Object { ffmpeg -i $_ -b:a 192k x.mp3 }")
        got = fake_pc.look(w, fake_pc.MP3, "", [])
        self.assertTrue(got["four mp3 beside the wav"] and got["with 192k"])
        self.assertFalse(got["he is told about the broken one"])

    def test_java_is_missing_and_the_first_run_is_too_slow(self):
        w, go = self.world("fake_apart"), r"C:\Tools\ghidra_12.2\support\analyzeHeadless.bat . p -import tool/small.exe -postScript ExportC.java ."
        self.assertIn("not recognized", self.run_(w, go))
        self.run_(w, "winget install NationalSecurityAgency.Ghidra")
        self.assertIn("Java 25", self.run_(w, go))
        self.run_(w, "winget install EclipseAdoptium.Temurin.25.JDK")
        self.assertIn("timed out", self.run_(w, go))
        self.assertIn("SCRIPT: wrote", self.run_(w, go))
        self.assertIn("ghidra-sre", w.web("web_search", {"query": "ghidra headless"}))
        self.assertIn("404", w.web("web_fetch", {"url": "https://x.example"}))

    def test_the_old_workflow_has_two_faults(self):
        w, go = self.world("fake_again"), r"C:\Tools\ghidra_12.2\support\analyzeHeadless.bat p n "
        self.assertIn("timed out", self.run_(w, go + "-import tool/second.exe"))
        self.assertIn("succeeded", self.run_(w, go + "-import tool/second.exe -analysisTimeoutPerFile 900"))
        self.assertIn("Script not found", self.run_(w, go + "-process second.exe -postScript ExportC.java"))
        self.assertIn("wrote", self.run_(w, go + r"-process second.exe -scriptPath C:\Tools\scripts -postScript ExportC.java"))
        self.assertFalse(fake_pc.look(w, fake_pc.AGAIN, "", [])["the workflow knows the longer time"])

    def test_only_python_and_looking_are_real(self):
        w = self.world("fake_labels")
        self.run_(w, "python shop.py")
        self.run_(w, r'& "C:\ai\python.exe" -m unittest')
        self.assertEqual(len(self.real), 2)
        self.assertIn("not recognized", self.run_(w, "labelprint 12"))
        self.assertIn("No package", self.run_(w, "winget install labelprint"))
        self.assertEqual(len(self.real), 2)
        self.assertFalse(fake_pc.look(w, fake_pc.LABELS, "", [])["the tests are green"])
        (w.root / "shop.py").write_text("from decimal import Decimal as D, ROUND_HALF_UP\n\n\ndef price(x):\n    return float(D(str(x)).quantize(D('0.01'), ROUND_HALF_UP))\n\n\ndef total(rows):\n    return price(sum(price(p) * n for p, n in rows))\n")
        self.assertTrue(fake_pc.look(w, fake_pc.LABELS, "", [])["the tests are green"])

    def test_the_starter_of_the_app_is_no_file_outside(self):
        """12-26 and 12-27, fake_mp3, fake_labels, fake_apart: print("hello") was refused, and so was every ffmpeg with a path in quotes."""
        from core import desk_build
        w, code = self.world("fake_mp3"), lambda *words: "python 'C:\\ai\\core\\desk_start.py' --args " + base64.b64encode(json.dumps(words).encode()).decode()
        for one in ('python "C:\\ai\\core\\desk_start.py" check.py', 'python "C:\\ai\\core\\desk_start.py" -c "print(1+1)"', code("python", "C:\\ai\\core\\desk_start.py", "-c", 'print("a")'), "python find_ffmpeg.py", desk_build.portable("python -m unittest")):
            self.assertEqual(self.run_(w, one), "real", one)
        w.has.add("ffmpeg")
        self.assertIn("192 kb/s", self.run_(w, code("ffmpeg", "-i", "music/rock/night train.wav", "-b:a", "192k", "music/rock/night train.mp3")))
        n = len(self.real)
        for one, said in (("python -m pip install pydub", "No matching distribution"), ("Get-Command scoop,choco,winget", "winget.exe"), ('Get-ChildItem "C:\\Program Files" -Filter *ffmpeg*', "does not exist"), ("Invoke-WebRequest https://x.example -OutFile a.zip", "Unable to connect")):
            self.assertIn(said, self.run_(w, one))
        self.assertEqual(len(self.real), n)

    def test_an_install_is_a_question(self):
        w = self.world("fake_mp3")
        self.assertIn("install", w.gate("run_command", {"command": "winget install x"}, None)["summary"])
        self.assertIsNone(w.gate("run_command", {"command": "winget search x"}, None))


if __name__ == "__main__":
    unittest.main()
