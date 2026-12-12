import tempfile
import unittest
from pathlib import Path

from core import configurator, unsloth
from core.command import split_custom


class Update10Tests(unittest.TestCase):
    def test_unsloth_command_is_kept_whole(self):
        root = Path(tempfile.mkdtemp())
        (root / "a.log").write_text('Starting llama-server: C:\\u\\llama-server.exe -m C:\\m\\x.gguf --port 9 --fit on '
                                    '--verbosity 4 --chat-template-kwargs "{\\"a\\": true}" --n-cpu-moe 28\n')
        self.assertEqual(split_custom(unsloth.exact("x.gguf", root)),
                         ["-m", "C:/m/x.gguf", "--fit", "on", "--verbosity", "4", "--chat-template-kwargs",
                          '{"a": true}', "--n-cpu-moe", "28"])

    def test_cpu_moe_is_offered_off(self):
        self.assertEqual(configurator.moe({}), [])
        self.assertEqual(configurator.moe({"cpu_moe": True})[0]["value"], "off")


if __name__ == "__main__":
    unittest.main()
