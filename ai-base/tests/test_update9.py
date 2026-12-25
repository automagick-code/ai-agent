import tempfile
import unittest
from pathlib import Path

from core import configurator, fitreport, gguf


class Update9Tests(unittest.TestCase):
    def test_load_mode_and_error_words(self):
        said = fitreport.explain("W context type MTP requested but model doesn't contain MTP layers", "exited")
        self.assertIn("no MTP helper", said)


if __name__ == "__main__":
    unittest.main()
