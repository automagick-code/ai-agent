"""Notes to a working model, loading at start, and restart."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, steer
from core.app import App
from web import api, api_control


class ControlTests(unittest.TestCase):
    def test_a_note_interrupts_the_thought_and_reaches_the_model(self):
        inbox, sent, ran = steer.open_for("c"), [], []

        def fake(port, body, calls):
            sent.append(json.dumps(body["messages"]))
            if len(sent) == 1:
                calls[0] = {"id": "1", "name": "read_file", "arguments": "{}"}
                self.assertTrue(steer.add("c", "use the other file"))
                yield {"type": "reasoning", "text": "hmm"}
                self.fail("the thought was not interrupted")
            yield {"type": "content", "text": "ok"}

        with mock.patch.object(agent_loop, "_turn", fake):
            list(agent_loop.run(1, [{"role": "user", "content": "go"}], [], lambda n, a: ran.append(n), inbox=inbox))
        steer.close("c", inbox)
        self.assertIn("use the other file", sent[1])
        self.assertEqual(ran, [])
        self.assertFalse(steer.add("c", "too late"))

    def test_starred_model_loads_and_a_restart_brings_back_the_running_one(self):
        app = App(Path(tempfile.mkdtemp()))
        app.settings.update(starred="star")
        loaded = []
        with mock.patch.object(app, "find_quant", lambda key: ({}, {})), \
                mock.patch.object(api, "load", lambda a, req: loaded.append(req["body"]["quant"])):
            api_control.autoload(app)
            with mock.patch.object(app.server, "status", lambda: {"state": "ready", "key": "running"}):
                api_control.restart(app, {})
            self.assertTrue(app.restart)
            api_control.autoload(app)
            api_control.autoload(app)
        self.assertEqual(loaded, ["star", "running", "star"])


if __name__ == "__main__":
    unittest.main()
