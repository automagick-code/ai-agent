"""No-inference tests for executable-specific llama-server option discovery."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server_capabilities import ServerCapabilityStore, option_override_arguments, parse_server_help, validate_option_overrides


def _help_row(header: str, description: str) -> str:
    return header.ljust(40) + description


class ServerCapabilityTests(unittest.TestCase):
    def test_parser_preserves_groups_aliases_defaults_choices_and_action_flags(self) -> None:
        help_text = "\n".join([
            "----- common params -----",
            _help_row("-h, --help, --usage", "print usage and exit"),
            _help_row("--ctx-size N", "size of context (default: 0)"),
            _help_row("-ngl, --gpu-layers N", "number of layers in VRAM (default: auto)"),
            _help_row("-fa, --flash-attn [on|off|auto]", "Flash Attention setting (default: auto)"),
            "--reasoning-preserve, --no-reasoning-preserve",
            "                                        preserve reasoning trace (default: enabled)",
            "----- sampling params -----",
            _help_row("--top-k N", "top-k sampling (valid range 0 to 100) (default: 40)"),
            "----- example-specific params -----",
            _help_row("--fim-qwen-1.5b-default", "use the built-in Qwen model preset"),
        ])

        options = parse_server_help(help_text)
        by_flag = {flag: option for option in options for flag in option["flags"]}

        self.assertTrue(by_flag["--help"]["action_only"])
        self.assertEqual(by_flag["--ctx-size"]["default"], "0")
        self.assertEqual(by_flag["--gpu-layers"]["flags"], ["-ngl", "--gpu-layers"])
        self.assertEqual(by_flag["--flash-attn"]["choices"], ["on", "off", "auto"])
        self.assertEqual(by_flag["--reasoning-preserve"]["category"], "Chat formatting and reasoning")
        self.assertEqual(by_flag["--top-k"]["range"], {"min": 0.0, "max": 100.0})
        self.assertIn("--fim-qwen-1.5b-default", by_flag)
        self.assertEqual(by_flag["--fim-qwen-1.5b-default"]["category"], "Built-in model presets")

    def test_override_validation_rejects_managed_and_action_flags_and_builds_boolean_pair_args(self) -> None:
        help_text = "\n".join([
            "----- common params -----",
            _help_row("--help", "print usage and exit"),
            _help_row("--ctx-size N", "context size (default: 0)"),
            _help_row("--top-k N", "top-k (valid range 0 to 100) (default: 40)"),
            "--reasoning-preserve, --no-reasoning-preserve",
            "                                        preserve reasoning trace (default: enabled)",
        ])
        options = parse_server_help(help_text)
        values = validate_option_overrides(options, {"--top-k": "80", "--reasoning-preserve": False})
        self.assertEqual(option_override_arguments(options, values), ["--top-k", "80", "--no-reasoning-preserve"])
        with self.assertRaisesRegex(ValueError, "managed by the app"):
            validate_option_overrides(options, {"--ctx-size": "8192"})
        with self.assertRaisesRegex(ValueError, "action-only"):
            validate_option_overrides(options, {"--help": True})
        with self.assertRaisesRegex(ValueError, "between"):
            validate_option_overrides(options, {"--top-k": "101"})

    def test_store_caches_exact_executable_help_and_can_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            executable = root / "llama-server.exe"
            executable.touch()
            help_text = _help_row("--version", "show build info") + "\n" + _help_row("--ctx-size N", "context size (default: 0)")

            def fake_run(command: list[str], timeout: int = 20) -> dict:
                if "--version" in command:
                    return {"available": True, "stdout": "llama.cpp test-build", "stderr": ""}
                if "--help" in command:
                    return {"available": True, "stdout": help_text, "stderr": ""}
                self.fail(f"Unexpected helper command: {command}")

            store = ServerCapabilityStore(root / "capabilities.json")
            with patch("server_capabilities._run", side_effect=fake_run) as run:
                first = store.inspect(executable)
                cached = store.inspect(executable)
                refreshed = store.inspect(executable, force=True)

            self.assertEqual(run.call_count, 4)
            self.assertEqual(first["version"], "llama.cpp test-build")
            self.assertEqual(first["options"], cached["options"])
            self.assertEqual(refreshed["help_line_count"], 2)
            self.assertTrue((root / "capabilities.json").is_file())


if __name__ == "__main__":
    unittest.main()
