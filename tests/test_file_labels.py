"""Files whose name says no size: each its own entry, named by what differs (12-27)."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import hf, scanner
from core.file_labels import labels
from tests.helpers import make_gguf
from web import api_hub


def info(names, repo="mud/Model-APEX-GGUF"):
    body = json.dumps({"sha": "a", "siblings": [{"rfilename": n, "size": 10 + i} for i, n in enumerate(names)]}).encode()
    with mock.patch.object(hf, "_open", lambda *a: io.BytesIO(body)):
        return hf.repo_info(repo)


class Online(unittest.TestCase):
    def of(self, *names, **more):
        return {q["quant"]: [f["name"] for f in q["files"]] for q in info(names, **more)["quants"]}

    def test_each_file_is_its_own_entry(self):
        self.assertEqual(self.of("Model-APEX-Quality.gguf", "Model-APEX-Balanced.gguf", "Model-APEX-I-Quality.gguf", "Model-APEX-Q8_0.gguf"),
                         {"Quality": ["Model-APEX-Quality.gguf"], "Balanced": ["Model-APEX-Balanced.gguf"], "I-Quality": ["Model-APEX-I-Quality.gguf"], "Q8_0": ["Model-APEX-Q8_0.gguf"]})

    def test_one_file(self):
        self.assertEqual(list(self.of("Model-APEX-Quality.gguf")), ["Quality"])
        self.assertEqual(list(self.of("Model-APEX.gguf")), ["Model-APEX"])
        self.assertEqual(list(self.of("Other-Fast.gguf", "Other-Q4_K_M.gguf")), ["Fast", "Q4_K_M"])

    def test_parts_of_a_split_model_stay_together(self):
        got = self.of("Model-APEX-Big-00001-of-00002.gguf", "Model-APEX-Big-00002-of-00002.gguf", "Model-APEX-Small.gguf", "Q4_K_M/M-Q4_K_M-00001-of-00002.gguf", "Q4_K_M/M-Q4_K_M-00002-of-00002.gguf")
        self.assertEqual({k: len(v) for k, v in got.items()}, {"Big": 2, "Small": 1, "Q4_K_M": 2})

    def test_the_same_size_of_two_files(self):
        self.assertEqual({k: len(v) for k, v in self.of("M-Q4_K_M.gguf", "N-Q4_K_M.gguf").items()}, {"Q4_K_M M": 1, "Q4_K_M N": 1})
        self.assertEqual(len(self.of("a/M-Q4_K_M.gguf", "b/M-Q4_K_M.gguf", "a/M-x.gguf", "b/M-x.gguf")), 4)

    def test_names(self):
        self.assertEqual(labels(["Qwen3.6-35B-A-x", "Qwen3.8-35B-A-x"], []), ["Qwen3.6", "Qwen3.8"])
        self.assertEqual(labels(["M", "M-Fast"], []), ["M", "M-Fast"])
        self.assertEqual(labels(["", "--"], []), ["", "--"])

    def test_download_takes_the_label(self):
        root, got = Path(tempfile.mkdtemp()), []
        names = ["Model-APEX-Quality.gguf", "Model-APEX-Balanced.gguf"]
        with mock.patch.object(hf, "repo_info", lambda r, i=info(names): i), mock.patch.object(hf.Download, "_run", lambda self, repo, sha, files, folder: got.extend(files)):
            d = hf.Download()
            d.start(root, "mud/Model-APEX-GGUF", "Balanced")
            d.wait()
        self.assertEqual([f["name"] for f in got], ["Model-APEX-Balanced.gguf"])


class OnDisk(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def put(self, name, at=1000, pad=0, repo="mud--Model-APEX-GGUF"):
        p = self.root / f"models--{repo}" / "snapshots" / "a" / name
        make_gguf(p, pad=pad)
        os.utime(p, (at, at))

    def quants(self):
        return {q["quant"]: q["key"].split("::")[1] for m in scanner.scan(self.root)["models"] for q in m["quants"]}

    def test_the_key_of_the_first_stays(self):
        self.put("Model-APEX-Quality.gguf", pad=500)
        self.assertEqual(self.quants(), {"Quality": "unknown"})
        self.put("Model-APEX-Balanced.gguf", at=2000)       # smaller, but later
        self.assertEqual(self.quants(), {"Quality": "unknown", "Balanced": "unknown#1"})

    def test_what_is_here_is_known_by_its_file(self):
        self.put("Model-APEX-Quality.gguf")
        app = mock.Mock(get_scan=lambda: scanner.scan(self.root))
        with mock.patch.object(hf, "repo_info", lambda r, i=info(["Model-APEX-Quality.gguf", "Model-APEX-Balanced.gguf"]): i):
            got = api_hub.hub_repo_info(app, {"query": {"repo": "mud/Model-APEX-GGUF"}})
        self.assertEqual({q["quant"]: q["installed"] for q in got["quants"]}, {"Quality": True, "Balanced": False})


if __name__ == "__main__":
    unittest.main()
