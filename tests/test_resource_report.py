"""No-model checks for the read-only hardware/model report helpers."""

from __future__ import annotations

from pathlib import Path
import struct
import json
import io
import os
import contextlib
import subprocess
import threading
import sys
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import gui
from resource_report import ReportError, _parse_fit_print, _run, build_report, read_gguf_profile
from model_profiles import ModelProfileStore


def gguf_fixture(path: Path) -> None:
    def string(value: str) -> bytes:
        raw = value.encode("utf-8")
        return struct.pack("<Q", len(raw)) + raw

    def kv(key: str, type_id: int, value: bytes) -> bytes:
        return string(key) + struct.pack("<I", type_id) + value

    metadata = b"".join([
        kv("general.architecture", 8, string("qwen2")),
        kv("qwen2.context_length", 10, struct.pack("<Q", 32768)),
        kv("general.custom_flag", 7, struct.pack("<?", True)),
        kv("general.tags", 9, struct.pack("<IQ", 8, 2) + string("local") + string("test")),
        kv("tokenizer.chat_template", 8, string("template")),
    ])
    tensors = b"".join([
        string("blk.0.attn.weight") + struct.pack("<IQIQ", 1, 64, 12, 0),
        string("token_embd.weight") + struct.pack("<IQIQ", 1, 32, 0, 64),
    ])
    header = b"GGUF" + struct.pack("<IQQ", 3, 2, 5)
    path.write_bytes(header + metadata + tensors)


class GGUFProfileTests(unittest.TestCase):
    def test_server_command_builder_appends_validated_options_without_shell_text(self) -> None:
        capabilities = {"options": [
            {"canonical_flag": "--flash-attn", "flags": ["--flash-attn"], "value_kind": "enum"},
            {"canonical_flag": "--verbose", "flags": ["--verbose"], "value_kind": "boolean"},
        ]}
        command = gui.build_server_command(
            "C:/llama/llama-server.exe", "C:/models/a model.gguf", 45000,
            8192, 99, 2048, {"--flash-attn": "on", "--verbose": True}, capabilities,
        )
        self.assertEqual(command.count("--ctx-size"), 1)
        self.assertEqual(command[-3:], ["--flash-attn", "on", "--verbose"])
        self.assertIn("C:/models/a model.gguf", command)

    def test_capacity_controls_are_in_model_server_settings(self) -> None:
        self.assertNotIn('id="settings-tab-resources" onclick=', gui.PAGE)
        self.assertIn("$('settings-server-content').appendChild(resourcePanel)", gui.PAGE)
        self.assertIn("function displayValue(value", gui.PAGE)
        self.assertIn("function renderServerOptions()", gui.PAGE)
        self.assertEqual(gui.PAGE.count('id="settings-server"'), 1)
        self.assertIn("text!==undefined&&text!==null", gui.PAGE)
        self.assertNotIn("All metadata keys and GGUF types", gui.PAGE)
        self.assertNotIn("GGUF metadata keys", gui.PAGE)

    @unittest.skipUnless(os.name == "nt", "Windows console-window behavior only")
    def test_helper_processes_do_not_create_console_windows(self) -> None:
        completed = subprocess.CompletedProcess(["helper.exe"], 0, "ok", "")
        with patch("resource_report.subprocess.run", return_value=completed) as run:
            result = _run(["helper.exe", "--help"])

        self.assertTrue(result["available"])
        self.assertTrue(run.call_args.kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW)
        self.assertEqual(run.call_args.kwargs["startupinfo"].wShowWindow, subprocess.SW_HIDE)

    def test_reads_model_fields_and_tensor_inventory_without_weights(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "tiny.gguf"
            gguf_fixture(path)
            profile = read_gguf_profile(path)

        self.assertEqual(profile["gguf_version"], 3)
        self.assertEqual(profile["metadata_fields"]["general.architecture"], "qwen2")
        self.assertEqual(profile["metadata_fields"]["qwen2.context_length"], 32768)
        self.assertTrue(profile["metadata_fields"]["tokenizer.chat_template_present"])
        self.assertEqual(profile["metadata_index"][-1]["key"], "tokenizer.chat_template")
        self.assertEqual(profile["tensor_count"], 2)
        self.assertEqual(profile["block_layer_count"], 1)
        self.assertEqual(profile["tensor_type_counts"], {"Q4_K": 1, "F32": 1})

    def test_rejects_invalid_magic_and_truncated_header(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bad_magic = Path(temporary) / "bad.gguf"
            bad_magic.write_bytes(b"NOPE" + bytes(32))
            with self.assertRaisesRegex(ReportError, "magic"):
                read_gguf_profile(bad_magic)
            truncated = Path(temporary) / "short.gguf"
            truncated.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 1, 1))
            with self.assertRaisesRegex(ReportError, "Truncated"):
                read_gguf_profile(truncated)

    def test_fit_print_parser_preserves_per_device_breakdown(self) -> None:
        output = "CUDA0 4861 178 521\nHost 545 0 36\n"
        self.assertEqual(_parse_fit_print(output), [
            {"device": "CUDA0", "model_mib": 4861, "context_mib": 178, "compute_mib": 521, "estimated_total_mib": 5560},
            {"device": "Host", "model_mib": 545, "context_mib": 0, "compute_mib": 36, "estimated_total_mib": 581},
        ])

    def test_build_report_uses_mocked_probes_and_marks_speed_unmeasured(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model_dir = root / "Models"
            runtime_dir = root / "runtime"
            model_dir.mkdir()
            runtime_dir.mkdir()
            gguf_fixture(model_dir / "tiny.gguf")
            server = runtime_dir / "llama-server.exe"
            fitter = runtime_dir / "llama-fit-params.exe"
            server.touch()
            fitter.touch()
            config_dir = root / "config"
            config_dir.mkdir()
            (config_dir / "config.json").write_text(json.dumps({"APP": {"model_dir": "Models", "server_path": "runtime/llama-server.exe", "default_model": "tiny.gguf"}}), encoding="utf-8")
            (config_dir / "ui_settings.json").write_text(json.dumps({"selected_model": "tiny.gguf", "context_size": 4096, "gpu_layers": 99, "max_tokens": 1024}), encoding="utf-8")

            def fake_run(command: list[str], timeout: int = 20) -> dict:
                if command[0] == "nvidia-smi" and "--query-gpu" in command[1]:
                    return {"available": True, "returncode": 0, "stdout": "0, NVIDIA RTX Test, GPU-1, 12288, 6788, 5500, 4, 621.24", "stderr": ""}
                if command[0] == "nvidia-smi":
                    return {"available": True, "returncode": 0, "stdout": "", "stderr": ""}
                if "--version" in command:
                    return {"available": True, "returncode": 0, "stdout": "llama.cpp test", "stderr": ""}
                if "--list-devices" in command:
                    return {"available": True, "returncode": 0, "stdout": "CUDA0: NVIDIA RTX Test (12287 MiB, 11253 MiB free)", "stderr": ""}
                if "--help" in command:
                    return {"available": True, "returncode": 0, "stdout": "--fit --fit-target --ctx-size --n-gpu-layers", "stderr": ""}
                if "--fit-print" in command:
                    return {"available": True, "returncode": 0, "stdout": "CUDA0 1000 100 100\nHost 0 0 10", "stderr": ""}
                if "--fit-target" in command:
                    return {"available": True, "returncode": 0, "stdout": "-c 8192 -ngl -1", "stderr": ""}
                self.fail(f"Unexpected subprocess command: {command}")

            with patch("resource_report._run", side_effect=fake_run):
                report = build_report("speed_memory", 20, root)

        self.assertEqual(report["status"], "insufficient_measurements")
        self.assertFalse(report["inference_performed"])
        self.assertEqual(report["apply_action"], "none")
        self.assertIsNone(report["speed_measurement"])
        self.assertEqual(report["selected_model_estimates"]["fit_target_candidates"][0]["suggested_context"], 8192)
        context = report["selected_model_estimates"]["context_estimates"][0]
        self.assertEqual(context["fit_band"], "likely_fits")
        self.assertEqual(context["device_budgets"][0]["remaining_after_estimate_mib"], 1842)
        self.assertEqual(report["selected_model_estimates"]["fit_target_candidates"][0]["target_margin_mib"], 8211)
        self.assertEqual(report["selected_model_estimates"]["fit_target_candidates"][0]["external_occupancy_adjustment_mib"], 5753)
        self.assertTrue(report["hardware"]["runtime"]["capabilities"]["--fit"])

    def test_cli_emits_machine_readable_json_from_shared_service(self) -> None:
        stdout = io.StringIO()
        with patch("main.build_report", return_value={"status": "estimate_only"}) as build:
            with contextlib.redirect_stdout(stdout):
                exit_code = main.main(["--report-resources", "--goal", "fit_headroom", "--format", "json"])
        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout.getvalue()), {"status": "estimate_only"})
        build.assert_called_once_with("fit_headroom", 20)

    def test_gui_resource_endpoint_uses_the_shared_report_service(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch("gui.build_report", return_value={"goal": "speed_memory", "status": "insufficient_measurements"}) as build:
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/resource-report?goal=speed_memory&reserve_percent=10", timeout=3) as response:
                    payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["goal"], "speed_memory")
            build.assert_called_once_with("speed_memory", 10)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_gui_model_profile_endpoint_returns_cached_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model_dir = root / "Models"
            model_dir.mkdir()
            gguf_fixture(model_dir / "tiny.gguf")
            store = ModelProfileStore(root / "profiles.json")
            store.discover([model_dir / "tiny.gguf"])
            server = ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(gui.RUNTIME, "model_profiles", store):
                    query = urlencode({"name": "tiny.gguf", "model_dir": str(model_dir)})
                    url = f"http://127.0.0.1:{server.server_port}/api/model-profile?{query}"
                    with urlopen(url, timeout=3) as response:
                        profile = json.loads(response.read().decode("utf-8"))
                self.assertEqual(profile["status"], "ready")
                self.assertEqual(profile["profile"]["metadata_fields"]["general.architecture"], "qwen2")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_gui_option_catalog_endpoint_uses_configured_executable(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            capabilities = {"available": True, "version": "test-build", "options": []}
            with patch.object(gui.RUNTIME, "get_server_capabilities", return_value=capabilities) as inspect:
                query = urlencode({"server_path": "C:/llama/llama-server.exe"})
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/server-options?{query}", timeout=3) as response:
                    result = json.loads(response.read().decode("utf-8"))
            self.assertEqual(result, capabilities)
            inspect.assert_called_once_with("C:/llama/llama-server.exe", force=False)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_gui_command_preview_endpoint_does_not_save_or_start_server(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            preview = {"command": '"C:\\llama\\llama-server.exe" --ctx-size 8192', "server_options": {}}
            with patch.object(gui.RUNTIME, "preview_command", return_value=preview) as build:
                request = Request(f"http://127.0.0.1:{server.server_port}/api/command-preview", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
                with urlopen(request, timeout=3) as response:
                    result = json.loads(response.read().decode("utf-8"))
            self.assertEqual(result, preview)
            build.assert_called_once_with({})
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
