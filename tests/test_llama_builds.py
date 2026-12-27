"""Getting a new llama.cpp: the right files are picked, a damaged download changes nothing, the old build stays."""
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from core import llama_builds as lb

# names as on the release pages of ggml-org/llama.cpp (b12939, 12-03); the fork's names are matched by the same words
NAMES = ["llama-b12939-bin-win-cpu-x64.zip", "llama-b12939-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip", "llama-b12939-bin-win-cuda-13.5-x64.zip",
         "cudart-llama-bin-win-cuda-13.5-x64.zip", "llama-b12939-bin-win-cuda-13.5-arm64.zip", "llama-b12939-bin-win-vulkan-x64.zip", "llama-b12939-bin-ubuntu-x64.zip"]


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


class Builds(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.base = self.root
        old = self.root / "runtime" / "llama.cpp"
        old.mkdir(parents=True)
        self.base.mkdir(exist_ok=True)
        (old / "llama-server.exe").write_text("old")
        (old / "RUNTIME_SOURCE.md").write_text("build `b12774` from the official", encoding="utf-8")
        self.data = {"main": zipped({"llama-server.exe": "new", "ggml.dll": "x"}), "rt": zipped({"cudart64_12.dll": "y"})}

    def get(self, url, headers=None):
        if "api.github.com" in url:
            assets = [{"name": n, "size": 0, "browser_download_url": f"https://github.com/x/{n}"} for n in NAMES]
            for a in assets:
                if "12.4" in a["name"]:
                    d = self.data["rt" if a["name"].startswith("cudart") else "main"]
                    a.update(size=len(d), digest="sha256:" + hashlib.sha256(d).hexdigest())
            return io.BytesIO(json.dumps([{"tag_name": "b13000", "assets": assets[:1]}, {"tag_name": "b12939", "published_at": "2026-12-03T05:00:00Z", "html_url": "p", "assets": assets}]).encode())
        return io.BytesIO(self.data["rt" if "cudart" in url else "main"])

    def test_the_right_files(self):
        new = lb.newest("official", self.get)
        self.assertEqual((new["tag"], [f["name"] for f in new["files"]]), ("b12939", [NAMES[1], NAMES[2]]))
        self.assertEqual(lb.pick([{"name": "llama-b11408-mix-1e24fc5-windows-x64-cuda12.zip"}])[0]["name"], "llama-b11408-mix-1e24fc5-windows-x64-cuda12.zip")
        self.assertEqual(lb.pick([{"name": "llama-b1-bin-win-cuda-13.5-x64.zip"}]), [])

    def test_next_to_the_old_one(self):
        got = lb.install(self.base, lb.newest("official", self.get), get=self.get, check=lambda exe: "version: 12939")
        rows = lb.installed(self.base, str(self.root / "runtime" / "llama.cpp" / "llama-server.exe"))
        self.assertEqual([(r["tag"], r["used"]) for r in rows], [("b12774", True), ("b12939", False)])
        self.assertTrue((Path(got["exe"]).parent / "cudart64_12.dll").is_file())
        self.assertEqual((self.root / "runtime" / "llama.cpp" / "llama-server.exe").read_text(), "old")
        with self.assertRaises(ValueError):
            lb.install(self.base, lb.newest("official", self.get), get=self.get, check=lambda exe: "v")

    def test_a_damaged_or_broken_one_leaves_nothing(self):
        new = lb.newest("official", self.get)
        real, self.data["main"] = self.data["main"], self.data["main"][:-1] + b"?"
        with self.assertRaises(ValueError) as why:
            lb.install(self.base, new, get=self.get, check=lambda exe: "v")
        self.assertIn("fingerprint", str(why.exception))
        self.data["main"] = real

        def broken(exe):
            raise ValueError("does not start")
        with self.assertRaises(ValueError):
            lb.install(self.base, new, get=self.get, check=broken)
        self.assertEqual([p.name for p in (self.root / "runtime").iterdir()], ["llama.cpp"])

    def test_nothing_lands_outside(self):
        evil = self.root / "e.zip"
        evil.write_bytes(zipped({"../../evil.txt": "x"}))
        with self.assertRaises(ValueError):
            lb._unpack(evil, self.root / "to")

    def test_only_a_build_of_the_list_can_be_used(self):
        from core.app import App
        from web import api_llama
        app = App(self.base)
        with self.assertRaises(ValueError):
            api_llama.use(app, {"body": {"exe": "C:/evil.exe"}})
        self.assertEqual(api_llama.status(app, {"query": {}})["builds"][0]["tag"], "b12774")


if __name__ == "__main__":
    unittest.main()
