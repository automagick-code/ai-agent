import tempfile
import unittest
from pathlib import Path

from core import fitreport


class Update11Tests(unittest.TestCase):
    def test_cpu_only_is_called_out(self):
        log = Path(tempfile.mkdtemp()) / "l.log"
        log.write_text("offloaded 41/41 layers to GPU\nload_tensors: CPU_Mapped model buffer size = 1024.00 MiB\n")
        said = fitreport.report(log)
        self.assertIn("CPU ONLY", said)
        self.assertNotIn("41/41", said)


if __name__ == "__main__":
    unittest.main()
