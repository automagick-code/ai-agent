"""Deleting a model from the Models hub: its cache folder, folders and all; never the loaded one, never outside the models folder."""
import tempfile
import unittest
from pathlib import Path

from web import api_hub


class FakeServer:
    def __init__(self, state="idle", key=""):
        self.s = {"state": state, "key": key}

    def status(self):
        return self.s


class FakeApp:
    def __init__(self, root, models, server=None):
        self.root, self.models, self.server, self.scans = root, models, server or FakeServer(), 0

    def models_dir(self):
        return self.root

    def get_scan(self):
        return {"models": self.models}

    def invalidate_scan(self):
        self.scans += 1


class Delete(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        snap = self.root / "hub" / "models--org--m" / "snapshots" / "abc"
        snap.mkdir(parents=True)
        (snap / "m-Q4.gguf").write_bytes(b"x" * 10)
        (self.root / "hub" / "models--org--m" / "blobs").mkdir()
        self.model = {"id": "org/m", "folder": str(snap), "quants": [{"key": "org/m::Q4", "path": str(snap / "m-Q4.gguf"), "mmproj": None, "helpers": []}]}
        loose = self.root / "solo"
        loose.mkdir()
        (loose / "s.gguf").write_bytes(b"y")
        self.solo = {"id": "local/s", "folder": str(loose), "quants": [{"key": "local/s::Q8", "path": str(loose / "s.gguf"), "mmproj": None, "helpers": []}]}

    def test_cache_folder_goes_whole(self):
        app = FakeApp(self.root, [self.model, self.solo])
        self.assertIn("models--org--m", api_hub.model_delete(app, {"body": {"model": "org/m", "dry": True}})["what"])
        api_hub.model_delete(app, {"body": {"model": "org/m"}})
        self.assertFalse((self.root / "hub" / "models--org--m").exists())
        self.assertTrue((self.root / "solo" / "s.gguf").exists())

    def test_own_folder_goes(self):
        app = FakeApp(self.root, [self.model, self.solo])
        api_hub.model_delete(app, {"body": {"model": "local/s"}})
        self.assertFalse((self.root / "solo").exists())

    def test_loaded_model_is_refused(self):
        app = FakeApp(self.root, [self.model], FakeServer("ready", "org/m::Q4"))
        with self.assertRaises(ValueError):
            api_hub.model_delete(app, {"body": {"model": "org/m"}})
        self.assertTrue((self.root / "hub" / "models--org--m").exists())


if __name__ == "__main__":
    unittest.main()
