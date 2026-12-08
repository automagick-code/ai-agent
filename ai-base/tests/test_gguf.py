import tempfile
import unittest
from pathlib import Path

from core import gguf
from tests.helpers import make_gguf


class GgufTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_header_fields(self):
        meta = gguf.read_meta(make_gguf(self.dir / "m.gguf", arch="qwen3", name="Q", ctx=262144, experts=128))
        self.assertEqual(meta["architecture"], "qwen3")
        self.assertEqual(meta["context_length"], 262144)
        self.assertEqual(meta["block_count"], 32)
        self.assertEqual(meta["expert_count"], 128)
        self.assertEqual(meta["name"], "Q")

    def test_projector_architecture(self):
        meta = gguf.read_meta(make_gguf(self.dir / "p.gguf", arch="clip", gguf_type="mmproj"))
        self.assertEqual(meta["architecture"], "clip")
        self.assertEqual(meta["type"], "mmproj")

    def test_garbage_and_truncated_files_return_none(self):
        (self.dir / "bad.gguf").write_bytes(b"not a model at all")
        self.assertIsNone(gguf.read_meta(self.dir / "bad.gguf"))
        good = make_gguf(self.dir / "g.gguf").read_bytes()
        (self.dir / "cut.gguf").write_bytes(good[:60])
        self.assertIsNone(gguf.read_meta(self.dir / "cut.gguf"))
        self.assertIsNone(gguf.read_meta(self.dir / "missing.gguf"))

    def test_cache_refreshes_when_file_changes(self):
        p = make_gguf(self.dir / "c.gguf", ctx=1000)
        self.assertEqual(gguf.read_meta_cached(p)["context_length"], 1000)
        make_gguf(p, ctx=2000, pad=10)
        self.assertEqual(gguf.read_meta_cached(p)["context_length"], 2000)


if __name__ == "__main__":
    unittest.main()
