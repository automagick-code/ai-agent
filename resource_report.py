"""Dependency-free, read-only hardware/model report for GUI and CLI."""

from __future__ import annotations

import csv
import ctypes
import datetime as dt
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from typing import Any


ROOT = Path(__file__).resolve().parent
SETTINGS_PATH = ROOT / "config" / "ui_settings.json"
DEFAULTS_PATH = ROOT / "config" / "config.json"
GGUF_TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1",
    8: "Q8_0", 9: "Q8_1", 10: "Q2_K", 11: "Q3_K", 12: "Q4_K",
    13: "Q5_K", 14: "Q6_K", 15: "Q8_K", 16: "IQ2_XXS", 17: "IQ2_XS",
    18: "IQ3_XXS", 19: "IQ1_S", 20: "IQ4_NL", 21: "IQ3_S", 22: "IQ2_S",
    23: "IQ4_XS",
}
VALUE_TYPES = {
    0: ("UINT8", "B"), 1: ("INT8", "b"), 2: ("UINT16", "H"),
    3: ("INT16", "h"), 4: ("UINT32", "I"), 5: ("INT32", "i"),
    6: ("FLOAT32", "f"), 7: ("BOOL", "?"), 10: ("UINT64", "Q"),
    11: ("INT64", "q"), 12: ("FLOAT64", "d"),
}
PROFILE_SUFFIXES = (
    ".context_length", ".block_count", ".embedding_length", ".feed_forward_length",
    ".expert_count", ".expert_used_count", ".attention.head_count",
    ".attention.head_count_kv", ".attention.key_length", ".attention.value_length",
    ".rope.scaling.type", ".rope.scaling.factor", ".rope.scaling.original_context_length",
    ".ssm.conv_kernel", ".ssm.inner_size", ".ssm.state_size", ".ssm.time_step_rank",
    ".attention.layer_norm_rms_epsilon",
)
GENERAL_KEYS = {
    "general.architecture", "general.name", "general.basename", "general.size_label",
    "general.finetune", "general.file_type", "general.quantization_version",
    "general.alignment", "general.parameter_count", "general.license",
    "general.quantized_by",
}


class ReportError(ValueError):
    """A report input is invalid or a required inspection failed."""


def _read_exact(stream: Any, size: int, path: Path) -> bytes:
    data = stream.read(size)
    if len(data) != size:
        raise ReportError(f"Truncated GGUF file at byte {stream.tell()}: {path.name}")
    return data


def _decode_string(stream: Any, endian: str, path: Path, file_size: int, *, keep: bool) -> tuple[str | None, int]:
    length = struct_unpack(stream, endian, "Q", path)
    if length > min(file_size, 64 * 1024 * 1024):
        raise ReportError(f"GGUF string length is outside safe bounds in {path.name}")
    raw = _read_exact(stream, length, path)
    if not keep:
        return None, length
    return raw.decode("utf-8", errors="replace"), length


def struct_unpack(stream: Any, endian: str, fmt: str, path: Path) -> Any:
    import struct

    size = struct.calcsize(fmt)
    return struct.unpack(endian + fmt, _read_exact(stream, size, path))[0]


def read_gguf_profile(model_path: str | Path) -> dict[str, Any]:
    """Read GGUF metadata and tensor descriptors without reading tensor weights.

    Small scalar/array metadata is retained; large strings and arrays are represented
    by type/count/length so tokenizer vocabularies and templates do not flood reports.
    """
    path = Path(model_path).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() != ".gguf":
        raise ReportError(f"Not an existing GGUF file: {path}")
    file_size = path.stat().st_size
    if file_size < 24:
        raise ReportError(f"GGUF file is too small: {path.name}")

    with path.open("rb") as stream:
        if _read_exact(stream, 4, path) != b"GGUF":
            raise ReportError(f"Invalid GGUF magic: {path.name}")
        import struct

        version_raw = _read_exact(stream, 4, path)
        little_version = struct.unpack("<I", version_raw)[0]
        if little_version in (1, 2, 3):
            version, endian = little_version, "<"
        else:
            big_version = struct.unpack(">I", version_raw)[0]
            if big_version != 3:
                raise ReportError(f"Unsupported GGUF version in {path.name}")
            version, endian = big_version, ">"
        count_fmt = "Q" if version >= 2 else "I"
        tensor_count = struct_unpack(stream, endian, count_fmt, path)
        metadata_count = struct_unpack(stream, endian, count_fmt, path)
        if tensor_count > 2_000_000 or metadata_count > 1_000_000:
            raise ReportError(f"Unreasonable GGUF header counts in {path.name}")

        profile_fields: dict[str, Any] = {}
        metadata_index: list[dict[str, Any]] = []

        def parse_value(type_id: int, capture: bool, depth: int = 0) -> tuple[Any, int | None]:
            if depth > 12:
                raise ReportError(f"GGUF metadata array nesting is too deep in {path.name}")
            if type_id in VALUE_TYPES:
                type_name, fmt = VALUE_TYPES[type_id]
                value = struct_unpack(stream, endian, fmt, path)
                return value if capture else None, None
            if type_id == 8:
                value, length = _decode_string(stream, endian, path, file_size, keep=capture)
                return value, length
            if type_id == 9:
                element_type = struct_unpack(stream, endian, "I", path)
                length = struct_unpack(stream, endian, count_fmt, path)
                if length > 10_000_000:
                    raise ReportError(f"Unreasonable GGUF array length in {path.name}")
                collect = capture and length <= 32
                items = []
                for _ in range(length):
                    item, _ = parse_value(element_type, collect, depth + 1)
                    if collect:
                        items.append(item)
                return (items if collect else None), length
            raise ReportError(f"Unknown GGUF metadata type {type_id} in {path.name}")

        for _ in range(metadata_count):
            key, _ = _decode_string(stream, endian, path, file_size, keep=True)
            assert key is not None
            type_id = struct_unpack(stream, endian, "I", path)
            type_name = VALUE_TYPES.get(type_id, ("STRING" if type_id == 8 else "ARRAY", ""))[0]
            if type_id == 9:
                type_name = "ARRAY"
            capture = key in GENERAL_KEYS or key == "tokenizer.ggml.model" or key.endswith(PROFILE_SUFFIXES)
            if key == "tokenizer.chat_template":
                capture = True
            value, length = parse_value(type_id, capture, 0)
            if key == "tokenizer.chat_template":
                profile_fields["tokenizer.chat_template_present"] = value is not None or length is not None
                profile_fields["tokenizer.chat_template_bytes"] = length
            elif capture and (not isinstance(value, str) or len(value) <= 4096):
                profile_fields[key] = value
            elif capture and isinstance(value, str):
                profile_fields[key] = {"omitted": "large string", "bytes": length}
            metadata_index.append({"key": key, "type": type_name, "count": length if type_id == 9 else None})

        type_counts: dict[str, int] = {}
        layer_ids: set[int] = set()
        tensor_names: list[str] = []
        for _ in range(tensor_count):
            name, _ = _decode_string(stream, endian, path, file_size, keep=True)
            assert name is not None
            dimensions = struct_unpack(stream, endian, "I", path)
            if dimensions > 4:
                raise ReportError(f"Unsupported tensor rank {dimensions} in {path.name}")
            for _ in range(dimensions):
                struct_unpack(stream, endian, "Q", path)
            type_id = struct_unpack(stream, endian, "I", path)
            struct_unpack(stream, endian, "Q", path)  # relative tensor data offset
            type_name = GGUF_TYPES.get(type_id, f"GGML_TYPE_{type_id}")
            type_counts[type_name] = type_counts.get(type_name, 0) + 1
            if name.startswith("blk."):
                try:
                    layer_ids.add(int(name.split(".", 2)[1]))
                except (ValueError, IndexError):
                    pass
            elif len(tensor_names) < 24:
                tensor_names.append(name)

        return {
            "path": str(path),
            "size_bytes": file_size,
            "modified_at": dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat(),
            "gguf_version": version,
            "metadata_count": metadata_count,
            "metadata_fields": profile_fields,
            "metadata_index": metadata_index,
            "tensor_count": tensor_count,
            "block_layer_count": len(layer_ids),
            "tensor_type_counts": type_counts,
            "sample_non_block_tensors": tensor_names,
            "parser": "builtin-gguf-reader-v1",
            "parser_status": "parsed; tensor payloads not read",
        }


def _run(command: list[str], timeout: int = 20) -> dict[str, Any]:
    try:
        options: dict[str, Any] = {}
        if os.name == "nt":
            # llama.cpp helper executables otherwise flash a console window for
            # every probe when this app is launched through pythonw.exe.
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            options["startupinfo"] = startupinfo
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False, **options)
        return {"available": True, "returncode": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "error": str(exc), "stdout": "", "stderr": ""}


def _parse_mib(value: str) -> int | None:
    value = value.strip()
    if not value or value.upper() in {"N/A", "[N/A]", "NOT SUPPORTED"}:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def _ram_snapshot() -> dict[str, Any]:
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(status)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return {"total_bytes": int(status.ullTotalPhys), "available_bytes": int(status.ullAvailPhys), "source": "GlobalMemoryStatusEx"}
        except (AttributeError, OSError):
            pass
    return {"total_bytes": None, "available_bytes": None, "source": "unavailable"}


def _cpu_name() -> tuple[str | None, str]:
    if os.name == "nt":
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            with key:
                name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(name).strip(), "Windows processor registry"
        except (ImportError, OSError):
            pass
    name = platform.processor() or platform.machine()
    return name or None, "platform/os"


def collect_hardware(model_dir: str | Path, server_path: str | Path) -> dict[str, Any]:
    captured = dt.datetime.now(dt.timezone.utc).isoformat()
    gpus: list[dict[str, Any]] = []
    gpu_cmd = ["nvidia-smi", "--query-gpu=index,name,uuid,memory.total,memory.used,memory.free,utilization.gpu,driver_version", "--format=csv,noheader,nounits"]
    gpu_result = _run(gpu_cmd)
    if gpu_result["available"] and gpu_result["returncode"] == 0:
        for row in csv.reader(gpu_result["stdout"].splitlines()):
            if len(row) < 8:
                continue
            gpus.append({
                "index": row[0].strip(), "name": row[1].strip(), "uuid": row[2].strip(),
                "total_mib": _parse_mib(row[3]), "used_mib": _parse_mib(row[4]),
                "free_mib": _parse_mib(row[5]), "utilization_percent": _parse_mib(row[6]),
                "driver_version": row[7].strip(), "source": "nvidia-smi", "sampled_at": captured,
            })
    process_result = _run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_gpu_memory", "--format=csv,noheader,nounits"])
    process_rows = []
    if process_result["available"] and process_result["returncode"] == 0:
        for row in csv.reader(process_result["stdout"].splitlines()):
            if len(row) >= 3:
                process_rows.append({"pid": row[0].strip(), "name": row[1].strip(), "used_mib": _parse_mib(row[2])})

    server = Path(server_path).expanduser()
    runtime: dict[str, Any] = {"server_path": str(server), "version": None, "cuda_devices": [], "capabilities": {}, "warnings": []}
    if server.is_file():
        ver = _run([str(server), "--version"])
        runtime["version"] = ver["stdout"] or ver.get("stderr") if ver.get("available") else None
        devices = _run([str(server), "--list-devices"])
        if devices.get("available"):
            for line in devices["stdout"].splitlines():
                match = re.search(r"(CUDA\d+):\s*(.*?)\s*\((\d+) MiB, (\d+) MiB free\)", line)
                if match:
                    runtime["cuda_devices"].append({"device": match.group(1), "name": match.group(2), "total_mib": int(match.group(3)), "free_mib": int(match.group(4)), "source": "llama-server --list-devices", "sampled_at": captured})
        help_result = _run([str(server), "--help"], timeout=30)
        help_text = help_result.get("stdout", "") + "\n" + help_result.get("stderr", "")
        for flag in ("--fit", "--fit-target", "--fit-ctx", "--ctx-size", "--n-gpu-layers", "--n-cpu-moe"):
            runtime["capabilities"][flag] = flag in help_text
        if not ver.get("available") or not devices.get("available"):
            runtime["warnings"].append("Could not inspect one or more llama-server properties.")
    else:
        runtime["warnings"].append("Configured llama-server executable was not found.")

    folder = Path(model_dir).expanduser()
    disk = shutil.disk_usage(folder if folder.exists() else ROOT)
    cpu_name, cpu_source = _cpu_name()
    return {
        "captured_at": captured,
        "cpu": {"name": cpu_name, "logical_processors": os.cpu_count(), "source": cpu_source},
        "ram": _ram_snapshot(),
        "disk": {"path": str(folder), "total_bytes": disk.total, "free_bytes": disk.free, "source": "shutil.disk_usage"},
        "gpus": gpus,
        "compute_processes": {"entries": process_rows if process_rows else None, "source": "nvidia-smi --query-compute-apps", "status": "reported" if process_rows else "no rows reported; GPU process use may be hidden by the driver"},
        "runtime": runtime,
        "warnings": ([] if gpus else ["NVIDIA GPU inventory is unavailable or returned no devices."]),
    }


def _parse_fit_print(text: str) -> list[dict[str, Any]]:
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 4 and (parts[0] == "Host" or re.fullmatch(r"CUDA\d+", parts[0])):
            try:
                model, context, compute = (int(parts[i]) for i in (1, 2, 3))
            except ValueError:
                continue
            rows.append({"device": parts[0], "model_mib": model, "context_mib": context, "compute_mib": compute, "estimated_total_mib": model + context + compute})
    return rows


def _assess_context_estimates(estimate: dict[str, Any], hardware: dict[str, Any], reserve_percent: int) -> None:
    """Add transparent per-tier fit arithmetic; never merge RAM and VRAM."""
    gpu_by_index = {str(gpu.get("index")): gpu for gpu in hardware.get("gpus", [])}
    cuda_by_index = {str(device.get("device", "").replace("CUDA", "")): device for device in hardware.get("runtime", {}).get("cuda_devices", [])}
    ram = hardware.get("ram", {})
    ram_free = ram.get("available_bytes")
    ram_free_mib = int(ram_free // (1024 * 1024)) if isinstance(ram_free, int) else None
    for context in estimate.get("context_estimates", []):
        tier_bands = []
        budgets = []
        for device_estimate in context.get("device_estimates", []):
            device_name = device_estimate["device"]
            required = device_estimate["estimated_total_mib"]
            if device_name == "Host":
                available = ram_free_mib
                budget = {
                    "device": "Host", "estimated_peak_mib": required, "available_mib": available,
                    "reserve_mib": None, "usable_after_reserve_mib": available,
                    "reserve_status": "not_configured_for_host_ram", "source": ram.get("source", "unavailable"),
                }
                if available is None:
                    band = "unknown"
                else:
                    band = "likely_fits" if required <= available else "unlikely_to_fit"
            else:
                index = device_name.replace("CUDA", "")
                cuda = cuda_by_index.get(index, {})
                gpu = gpu_by_index.get(index, {})
                readings = [value for value in (cuda.get("free_mib"), gpu.get("free_mib")) if isinstance(value, int)]
                available = min(readings) if readings else None
                total = gpu.get("total_mib") or cuda.get("total_mib")
                reserve = round(total * reserve_percent / 100) if isinstance(total, int) else None
                usable = max(0, available - reserve) if available is not None and reserve is not None else None
                budget = {
                    "device": device_name, "estimated_peak_mib": required, "available_readings_mib": {
                        source: value for source, value in (("llama_cuda", cuda.get("free_mib")), ("nvidia_smi", gpu.get("free_mib"))) if isinstance(value, int)
                    }, "available_mib": available, "reserve_percent": reserve_percent,
                    "reserve_mib": reserve, "usable_after_reserve_mib": usable,
                    "source": "conservative minimum of available GPU readings",
                }
                if available is None or usable is None:
                    band = "unknown"
                elif required > available:
                    band = "unlikely_to_fit"
                elif required > usable:
                    band = "near_limit"
                else:
                    band = "likely_fits"
            budget["remaining_after_estimate_mib"] = (budget["usable_after_reserve_mib"] - required) if isinstance(budget["usable_after_reserve_mib"], int) else None
            budget["fit_band"] = band
            budgets.append(budget)
            tier_bands.append(band)
        if "unlikely_to_fit" in tier_bands:
            context_band = "unlikely_to_fit"
        elif "unknown" in tier_bands or not tier_bands:
            context_band = "unknown"
        elif "near_limit" in tier_bands:
            context_band = "near_limit"
        else:
            context_band = "likely_fits"
        context["device_budgets"] = budgets
        context["fit_band"] = context_band
        context["fit_profile"] = "all GPU layers"
        context["fit_band_note"] = "All-GPU fit estimate only; host RAM fit does not yet apply a configurable reserve. This does not validate the saved launch profile."


def estimate_model(model_path: str | Path, fit_path: str | Path, contexts: list[int], targets: list[dict[str, int]], metadata_context_limit: int | None = None) -> dict[str, Any]:
    model = Path(model_path).resolve()
    fitter = Path(fit_path).resolve()
    result: dict[str, Any] = {"model": str(model), "fit_tool": str(fitter), "context_estimates": [], "fit_target_candidates": [], "warnings": []}
    if not model.is_file():
        return {**result, "warnings": ["Model file is missing; no fit estimate was run."]}
    if not fitter.is_file():
        return {**result, "warnings": ["llama-fit-params.exe is missing; no fit estimate was run."]}
    for context in contexts:
        command = [str(fitter), "--model", str(model), "--ctx-size", str(context), "--n-gpu-layers", "all", "--fit-print", "on"]
        run = _run(command, timeout=90)
        record = {"context_tokens": context, "fit_profile": "all GPU layers", "within_metadata_context_limit": metadata_context_limit is None or context <= metadata_context_limit, "arguments": command, "exit_code": run.get("returncode"), "device_estimates": _parse_fit_print(run.get("stdout", "")), "raw_stdout": run.get("stdout", ""), "warnings": []}
        if not run.get("available") or run.get("returncode") != 0:
            record["warnings"].append(run.get("error") or run.get("stderr") or "Fit tool returned a non-zero exit code.")
        if not record["device_estimates"]:
            record["warnings"].append("Could not parse per-device estimates from this fit-tool output.")
        result["context_estimates"].append(record)
    for target in targets:
        margin = target["fit_margin_mib"]
        command = [str(fitter), "--model", str(model), "--fit-target", str(margin)]
        run = _run(command, timeout=90)
        text = run.get("stdout", "")
        match_ctx = re.search(r"(?:^|\s)-c\s+(\d+)", text)
        match_gpu = re.search(r"(?:^|\s)-ngl\s+(-?\d+)", text)
        suggested_context = int(match_ctx.group(1)) if match_ctx else None
        effective_context = min(suggested_context, metadata_context_limit) if suggested_context is not None and metadata_context_limit is not None else suggested_context
        record = {"target_margin_mib": margin, "requested_reserve_mib": target["requested_reserve_mib"], "external_occupancy_adjustment_mib": target["external_occupancy_adjustment_mib"], "arguments": command, "exit_code": run.get("returncode"), "suggested_context": suggested_context, "metadata_context_limit": metadata_context_limit, "context_within_metadata_limit": suggested_context is None or metadata_context_limit is None or suggested_context <= metadata_context_limit, "context_after_metadata_cap": effective_context, "suggested_gpu_layers": int(match_gpu.group(1)) if match_gpu else None, "raw_stdout": text, "warnings": []}
        if not run.get("available") or run.get("returncode") != 0:
            record["warnings"].append(run.get("error") or run.get("stderr") or "Fit tool returned a non-zero exit code.")
        if match_ctx is None:
            record["warnings"].append("Could not parse a context suggestion from this fit-tool output.")
        elif metadata_context_limit is not None and suggested_context > metadata_context_limit:
            record["warnings"].append("Fit-tool context suggestion exceeds the GGUF metadata context limit and must be capped.")
        result["fit_target_candidates"].append(record)
    return result


def load_settings(root: str | Path = ROOT) -> dict[str, Any]:
    root = Path(root)
    defaults = {}
    try:
        defaults = json.loads((root / "config" / "config.json").read_text(encoding="utf-8")).get("APP", {})
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    configured = {"model_dir": "Models", "default_model": "", "server_path": "runtime/llama.cpp/llama-server.exe", "context_size": 4096, "gpu_layers": 99, "max_tokens": 4096}
    configured.update(defaults)
    try:
        saved = json.loads((root / "config" / "ui_settings.json").read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            configured.update(saved)
    except (OSError, json.JSONDecodeError):
        pass
    model_dir = Path(str(configured.get("model_dir", "Models"))).expanduser()
    if not model_dir.is_absolute():
        model_dir = root / model_dir
    configured["model_dir"] = str(model_dir.resolve())
    server = Path(str(configured.get("server_path", "runtime/llama.cpp/llama-server.exe"))).expanduser()
    if not server.is_absolute():
        server = root / server
    configured["server_path"] = str(server.resolve())
    return configured


def build_report(goal: str = "fit_headroom", reserve_percent: int = 20, root: str | Path = ROOT) -> dict[str, Any]:
    if goal not in {"fit_headroom", "speed_memory", "maximum_safe_context"}:
        raise ReportError("Choose fit_headroom, speed_memory, or maximum_safe_context.")
    if isinstance(reserve_percent, bool) or not isinstance(reserve_percent, int) or not 0 <= reserve_percent <= 50:
        raise ReportError("Reserve percent must be a whole number from 0 to 50.")
    root = Path(root).resolve()
    settings = load_settings(root)
    model_dir = Path(settings["model_dir"])
    server_path = Path(settings["server_path"])
    fit_path = server_path.with_name("llama-fit-params.exe")
    model_files = sorted(model_dir.glob("*.gguf")) if model_dir.is_dir() else []
    selected = str(settings.get("selected_model") or settings.get("default_model") or "")
    if not selected and model_files:
        selected = model_files[0].name
    selected_path = next((path for path in model_files if path.name == selected), None)
    contexts = sorted({max(512, min(int(settings.get("context_size", 4096)), 262144)), 8192, 16384, 32768})
    gpu_from_cuda = None
    # Build the hardware snapshot before passing target margins to the fitter.
    hardware = collect_hardware(model_dir, server_path)
    if hardware["runtime"]["cuda_devices"]:
        gpu_from_cuda = hardware["runtime"]["cuda_devices"][0]["total_mib"]
    gpu_total = next((gpu["total_mib"] for gpu in hardware["gpus"] if gpu["total_mib"]), None) or gpu_from_cuda
    cuda_free = hardware["runtime"]["cuda_devices"][0]["free_mib"] if hardware["runtime"]["cuda_devices"] else None
    nvidia_free = hardware["gpus"][0]["free_mib"] if hardware["gpus"] else None
    discrepancy = abs(cuda_free - nvidia_free) if cuda_free is not None and nvidia_free is not None else None
    occupancy_adjustment = max(0, cuda_free - nvidia_free) if cuda_free is not None and nvidia_free is not None else 0
    reserve_levels = ([round(gpu_total * reserve_percent / 100)] if gpu_total and reserve_percent > 0 else [])
    reserve_levels += [round(gpu_total * 0.10), round(gpu_total * 0.20)] if gpu_total else []
    reserve_levels = list(dict.fromkeys(reserve_levels))
    targets = []
    seen_margins = set()
    for requested_reserve in reserve_levels:
        fit_margin = requested_reserve + occupancy_adjustment
        if fit_margin not in seen_margins:
            targets.append({"requested_reserve_mib": requested_reserve, "external_occupancy_adjustment_mib": occupancy_adjustment, "fit_margin_mib": fit_margin})
            seen_margins.add(fit_margin)
    models = []
    for model_file in model_files:
        try:
            profile = read_gguf_profile(model_file)
            profile["metadata_source"] = "GGUF file"
        except (OSError, ReportError) as exc:
            profile = {"path": str(model_file.resolve()), "size_bytes": model_file.stat().st_size, "parser": "builtin-gguf-reader-v1", "parser_status": "error", "error": str(exc), "metadata_fields": {}}
        models.append(profile)
    model_estimates = []
    for profile in models:
        path = Path(profile["path"])
        context_limit = next((value for key, value in profile.get("metadata_fields", {}).items() if key.endswith(".context_length") and isinstance(value, int)), None)
        profile_contexts = sorted({min(context, context_limit) if context_limit else context for context in contexts})
        estimate = estimate_model(path, fit_path, profile_contexts, targets, context_limit)
        _assess_context_estimates(estimate, hardware, reserve_percent)
        estimate["model_name"] = profile.get("metadata_fields", {}).get("general.name", path.name)
        estimate["metadata_context_limit"] = context_limit
        model_estimates.append(estimate)
    selected_estimate = next((estimate for estimate in model_estimates if Path(estimate["model"]).name == selected), None)
    measured_speed = None
    if goal == "speed_memory":
        goal_status = "insufficient_measurements"
    elif selected_estimate is None:
        goal_status = "no_selected_model"
    else:
        goal_status = "estimate_only"
    warnings = list(hardware["warnings"])
    warnings.append("Built-in metadata parser has not been cross-checked against upstream gguf-py.")
    warnings.append("Fit estimates are not calibrated against a measured server load.")
    if discrepancy is not None and discrepancy > 512:
        warnings.append(f"CUDA and NVIDIA free-VRAM readings differ by {discrepancy} MiB; estimates are low-confidence and use separate source records.")
    if occupancy_adjustment:
        warnings.append(f"Fit-target margins include an additional {occupancy_adjustment} MiB because NVIDIA reports less free VRAM than llama.cpp device enumeration; this is a conservative reconciliation, not process attribution.")
    if len(hardware["gpus"]) > 1 or len(hardware["runtime"]["cuda_devices"]) > 1:
        warnings.append("Fit-target occupancy reconciliation currently uses the first GPU only; multi-GPU target margins are not yet calculated per device.")
    if hardware["compute_processes"]["entries"] is None:
        warnings.append("Per-process GPU allocations were not reported; this is not evidence of zero external GPU use.")
    for estimate in model_estimates:
        warnings.extend(estimate["warnings"])
        for context_estimate in estimate["context_estimates"]:
            warnings.extend(context_estimate["warnings"])
        for target_estimate in estimate["fit_target_candidates"]:
            warnings.extend(target_estimate["warnings"])
    command_preview = None
    if selected_path:
        command_preview = [str(server_path), "--model", str(selected_path.resolve()), "--host", "127.0.0.1", "--port", "<free loopback port>", "--ctx-size", str(settings.get("context_size", 4096)), "--gpu-layers", str(settings.get("gpu_layers", 99)), "--n-predict", str(settings.get("max_tokens", 4096)), "--reasoning", "on", "--reasoning-format", "deepseek"]
    return {
        "schema_version": 1,
        "captured_at": hardware["captured_at"],
        "goal": goal,
        "status": goal_status,
        "reserve_percent": reserve_percent,
        "fit_target_policy": {"requested_reserve_levels_mib": reserve_levels, "external_occupancy_adjustment_mib": occupancy_adjustment, "effective_fit_target_margins_mib": [target["fit_margin_mib"] for target in targets], "basis": "Requested reserve plus max(0, llama.cpp CUDA free MiB - nvidia-smi free MiB); one-GPU conservative adjustment."},
        "settings": {"selected_model": selected, "model_dir": str(model_dir), "server_path": str(server_path), "context_size": int(settings.get("context_size", 4096)), "gpu_layers": int(settings.get("gpu_layers", 99)), "max_tokens": int(settings.get("max_tokens", 4096)), "source": "config/ui_settings.json or config/config.json"},
        "configured_command_preview": command_preview,
        "hardware": hardware,
        "models": models,
        "model_estimates": model_estimates,
        "selected_model_estimates": selected_estimate,
        "speed_measurement": measured_speed,
        "confidence": {"level": "low", "reasons": warnings},
        "warnings": warnings,
        "apply_action": "none",
        "inference_performed": False,
    }


def render_text(report: dict[str, Any]) -> str:
    lines = [f"Model/resource report · {report['captured_at']}", f"Goal: {report['goal']} · status: {report['status']}", f"Reserve: {report['reserve_percent']}%", ""]
    for gpu in report["hardware"]["gpus"]:
        lines.append(f"GPU {gpu['index']}: {gpu['name']} · {gpu['free_mib']} MiB free / {gpu['total_mib']} MiB · source: {gpu['source']}")
    ram = report["hardware"]["ram"]
    lines.append(f"RAM: {ram['available_bytes']} bytes available / {ram['total_bytes']} bytes · source: {ram['source']}")
    lines.append(f"Selected model: {report['settings']['selected_model'] or '(none)'} · context {report['settings']['context_size']}")
    if report["selected_model_estimates"]:
        for estimate in report["selected_model_estimates"]["context_estimates"]:
            cuda_budget = next((budget for budget in estimate.get("device_budgets", []) if budget["device"].startswith("CUDA")), None)
            margin = cuda_budget.get("remaining_after_estimate_mib") if cuda_budget else None
            lines.append(f"  Context {estimate['context_tokens']} (all GPU layers): {estimate['fit_band']} · CUDA reserve remaining {margin} MiB · {estimate['device_estimates'] or estimate['warnings']}")
        for candidate in report["selected_model_estimates"]["fit_target_candidates"]:
            lines.append(f"  Fit target {candidate['target_margin_mib']} MiB (reserve {candidate['requested_reserve_mib']} + occupancy adjustment {candidate['external_occupancy_adjustment_mib']}): -c {candidate['context_after_metadata_cap']} -ngl {candidate['suggested_gpu_layers']}")
    for warning in report["warnings"]:
        lines.append(f"Warning: {warning}")
    if report["goal"] == "speed_memory":
        lines.append("Speed ranking unavailable: no comparable speed measurements recorded.")
    lines.append("Estimate only. No settings were applied and no inference was run.")
    return "\n".join(lines)
