"""No-model regression checks for local chat request and SSE handling."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gui import LocalRuntime


class FakeResponse:
    def __init__(self, lines: list[bytes]):
        self.lines = lines

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def __iter__(self):
        return iter(self.lines)


def runtime_for_test() -> LocalRuntime:
    runtime = object.__new__(LocalRuntime)
    runtime.lock = threading.RLock()
    runtime.status = "ready"
    runtime.port = 12345
    runtime.settings = {"max_tokens": 4096}
    return runtime


class ChatRequestTests(unittest.TestCase):
    def test_effort_maps_to_bounded_thinking_budget(self) -> None:
        runtime = runtime_for_test()
        expected = {"off": 0, "low": 256, "medium": 1024, "high": 2048}
        for effort, budget in expected.items():
            with self.subTest(effort=effort):
                request = runtime._chat_request([{"role": "user", "content": "hello"}], effort)
                payload = json.loads(request.data)
                self.assertEqual(payload["thinking_budget_tokens"], budget)
                self.assertTrue(payload["stream"])
                self.assertEqual(payload["max_tokens"], 4096)
                if effort == "off":
                    self.assertNotIn("reasoning_effort", payload)
                else:
                    self.assertEqual(payload["reasoning_effort"], effort)

    def test_invalid_effort_is_rejected(self) -> None:
        runtime = runtime_for_test()
        with self.assertRaisesRegex(ValueError, "Choose Off, Low, Medium, or High"):
            runtime._chat_request([{"role": "user", "content": "hello"}], "extreme")

    def test_stream_returns_reasoning_and_final_text_separately(self) -> None:
        runtime = runtime_for_test()
        chunks = [
            {"choices": [{"delta": {"reasoning_content": "Let me think. "}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": "Hello there!"}, "finish_reason": None}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}]},
        ]
        lines = [f"data: {json.dumps(chunk)}\n\n".encode("utf-8") for chunk in chunks]
        lines.append(b"data: [DONE]\n\n")
        with patch("gui.urllib.request.urlopen", return_value=FakeResponse(lines)):
            events = list(runtime.stream_chat([{"role": "user", "content": "hello"}], "low"))
        self.assertEqual(events, [
            {"type": "reasoning", "text": "Let me think. "},
            {"type": "content", "text": "Hello there!"},
            {"type": "finish", "reason": "stop"},
        ])


if __name__ == "__main__":
    unittest.main()
