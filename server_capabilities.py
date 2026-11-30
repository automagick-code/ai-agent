"""Version-specific llama-server option discovery and lightweight help parsing."""

from __future__ import annotations

import json
import math
import re
import threading
from pathlib import Path
from typing import Any

from resource_report import _run


CACHE_SCHEMA_VERSION = 4
HEADER_WIDTH = 40
FLAG_PATTERN = re.compile(r"(?<![\w-])(--[A-Za-z0-9][A-Za-z0-9.-]*|-[A-Za-z][A-Za-z0-9.-]*)")
ACTION_ONLY_FLAGS = {"--help", "--usage", "--version", "--cache-list", "--completion-bash", "--list-devices"}
APP_MANAGED_FLAGS = {"--model", "--host", "--port", "--ctx-size", "--gpu-layers", "--n-gpu-layers", "--n-predict", "--predict"}
DOWNLOAD_PRESETS = {
    "--fim-qwen-1.5b-default", "--fim-qwen-3b-default", "--fim-qwen-7b-default",
    "--fim-qwen-7b-spec", "--fim-qwen-14b-spec", "--fim-qwen-30b-default",
    "--gpt-oss-20b-default", "--gpt-oss-120b-default", "--spec-default",
    "--embd-gemma-default", "--vision-gemma-4b-default", "--vision-gemma-12b-default",
}
HIGH_VALUE_GROUPS: dict[str, set[str]] = {
    "Memory placement": {
        "--device", "--gpu-layers", "--split-mode", "--tensor-split", "--main-gpu",
        "--fit", "--fit-target", "--fit-ctx", "--cpu-moe", "--n-cpu-moe",
        "--n-cpu-ffn", "--moe-cache-mib", "--kv-offload", "--op-offload",
    },
    "Context and throughput": {
        "--ctx-size", "--parallel", "--batch-size", "--ubatch-size", "--flash-attn",
        "--cont-batching", "--threads", "--threads-batch",
    },
    "Model loading and cache": {
        "--cache-type-k", "--cache-type-v", "--cache-ram", "--kv-unified",
        "--kv-unified-per-slot", "--load-mode", "--lazy-mode", "--repack", "--swa-full",
    },
    "Reasoning and responses": {
        "--predict", "--reasoning", "--reasoning-format", "--reasoning-effort",
        "--reasoning-budget", "--jinja", "--keep", "--warmup",
    },
    "Sampling": {
        "--seed", "--temp", "--top-k", "--top-p", "--min-p", "--repeat-penalty",
        "--presence-penalty", "--frequency-penalty", "--samplers",
    },
}
HIDDEN_OPTION_REASONS = {
    "--model": "The model is selected in Model files.",
    "--host": "The app binds its owned model server to loopback.",
    "--port": "The app selects a free local port automatically.",
    "--ui": "The app provides its own chat window.",
}
LOCAL_FILE_ONLY_FLAGS = {
    "--model-url", "--docker-repo", "--hf-repo", "--hf-file", "--hf-token",
    "--models-dir", "--models-preset", "--models-max", "--models-memory-margin",
    "--models-autoload",
}


def _option_category(flags: list[str], help_group: str, action_only: bool) -> str:
    joined = " ".join(flags)
    if action_only:
        return "Action-only commands"
    if any(token in joined for token in ("--vision-", "--image-", "--video-", "--audio", "--tts-", "--media-", "--mmproj", "--mtmd")):
        return "Multimodal input and output"
    if any(token in joined for token in ("--ui-", "--tools", "--mcp-", "--agent", "--connect", "--cors", "--api-key", "--allow-unauthenticated")):
        return "Tools and network access"
    if any(token in joined for token in ("--chat-template", "--jinja", "--reasoning", "--prefill-assistant", "--skip-chat", "--chat-parsing")):
        return "Chat formatting and reasoning"
    if any(token in joined for token in ("--embedding", "--embd-", "--rerank", "--pooling", "--slot-prompt")):
        return "Embeddings and ranking"
    if any(token in joined for token in ("--fim-", "--gpt-oss-", "--vision-gemma-", "-default", "-spec")) and help_group.casefold().startswith("example"):
        return "Built-in model presets"
    if any(token in joined for token in ("--docker-repo", "--model", "--hf-", "--shard", "--mmproj", "--lora", "--control-vector")):
        return "Model files and adapters"
    if any(token in joined for token in ("--override-tensor", "--op-offload", "--cpu-moe")):
        return "CPU, GPU, and offload"
    if "--override-kv" in joined or "--check-tensors" in joined:
        return "Model metadata and validation"
    if "--perf" in joined:
        return "Logging and diagnostics"
    if "--cont-batching" in joined:
        return "Context and throughput"
    if "--ui" in joined:
        return "Server and API"
    if any(token in joined for token in ("--model", "--hf-", "--shard", "--mmproj", "--lora", "--control-vector")):
        return "Model files and adapters"
    if any(token in joined for token in ("--gpu", "--n-gpu", "--device", "--split", "--tensor-split", "--main-gpu", "--fit", "--cpu-moe", "--n-cpu", "--moe-cache", "--rpc")):
        return "CPU, GPU, and offload"
    if any(token in joined for token in ("--cache-type", "--kv-offload", "--cache-ram", "--mmap", "--mlock", "--load-mode", "--lazy-mode", "--no-host", "--repack")):
        return "Memory and cache"
    if any(token in joined for token in ("--lookup-cache", "--kv-unified", "--checkpoint", "--cache-idle", "--cache-prompt", "--cache-reuse", "--sleep-idle", "--swa-full")):
        return "Memory and cache"
    if any(token in joined for token in ("--ctx", "--parallel", "--batch", "--ubatch", "--rope", "--yarn", "--flash-attn")):
        return "Context and throughput"
    if any(token in joined for token in ("--host", "--port", "--api", "--cors", "--ssl", "--tls", "--slots", "--alias", "--metrics")):
        return "Server and API"
    if any(token in joined for token in ("--log", "--verbosity", "--verbose", "--offline")):
        return "Logging and diagnostics"
    if any(token in joined for token in ("--host", "--port", "--path", "--timeout", "--sse-", "--reuse-port", "--alias", "--tags", "--props", "--slot-save")):
        return "Server and API"
    if any(token in joined for token in ("--reverse-prompt", "--context-shift", "--keep", "--predict", "--warmup", "--escape", "--spm-infill")):
        return "Context and generation"
    if "speculative" in help_group.casefold() or "--spec" in joined or "--draft" in joined:
        return "Speculative decoding"
    if "sampling" in help_group.casefold() or any(token in joined for token in ("--temp", "--top-", "--min-p", "--typical", "--dry-", "--penalty", "--seed")):
        return "Sampling and generation"
    if any(token in joined for token in ("--threads", "--cpu-", "--numa", "--prio", "--poll")):
        return "CPU scheduling"
    return help_group


def _option_presentation(flag: str, description: str, action_only: bool) -> dict[str, Any]:
    """Decide whether a runtime flag belongs in this local model settings UI."""
    if action_only:
        return {"visibility": "hidden", "priority": "hidden", "display_group": "", "reason": "This command prints information or exits; it is not a server setting."}
    if flag in DOWNLOAD_PRESETS:
        return {"visibility": "hidden", "priority": "hidden", "display_group": "", "reason": "This built-in preset can download or select a different model; this app loads local GGUF files."}
    if flag in HIDDEN_OPTION_REASONS:
        return {"visibility": "hidden", "priority": "hidden", "display_group": "", "reason": HIDDEN_OPTION_REASONS[flag]}
    if flag in LOCAL_FILE_ONLY_FLAGS:
        return {"visibility": "hidden", "priority": "hidden", "display_group": "", "reason": "Model download/router management is outside this local single-model server profile."}
    if "argument has been removed" in description.casefold():
        return {"visibility": "hidden", "priority": "hidden", "display_group": "", "reason": "This flag is deprecated and removed by the selected llama.cpp build."}
    for group, flags in HIGH_VALUE_GROUPS.items():
        if flag in flags:
            return {"visibility": "settings", "priority": "high", "display_group": group, "reason": "Common model/runtime setting."}
    return {"visibility": "advanced", "priority": "advanced", "display_group": "Advanced · " + _option_category([flag], "Advanced", False), "reason": "Specialized, model-specific, diagnostic, or rarely changed server option."}


def parse_server_help(help_text: str) -> list[dict[str, Any]]:
    """Parse option records from llama.cpp's fixed-column help output.

    The raw help is also retained by the caller. This parser is intentionally
    conservative: it extracts published defaults, choices, and ranges only
    when they are explicit, and never invents a numeric bound.
    """
    sections: list[dict[str, str]] = []
    group = "Other"
    current: dict[str, str] | None = None

    def finish() -> None:
        nonlocal current
        if current:
            sections.append(current)
            current = None

    for line in help_text.splitlines():
        group_match = re.fullmatch(r"-----\s*(.*?)\s*-----", line.strip())
        if group_match:
            finish()
            group = group_match.group(1).strip().title() or "Other"
            continue
        if line.startswith("-"):
            finish()
            header = line[:HEADER_WIDTH].rstrip()
            tail = line[HEADER_WIDTH:]
            if line[HEADER_WIDTH - 1:HEADER_WIDTH] and not line[HEADER_WIDTH - 1:HEADER_WIDTH].isspace():
                header += tail
                description = ""
            else:
                description = tail.strip()
            current = {"group": group, "header": header.strip(), "description": description}
        elif current and line.strip():
            continuation = line.strip()
            if not current["description"] and line.startswith(" "):
                current["description"] = continuation
            else:
                current["description"] = f"{current['description']} {continuation}".strip()
    finish()

    options: list[dict[str, Any]] = []
    for item in sections:
        flags = list(dict.fromkeys(FLAG_PATTERN.findall(item["header"])))
        if not flags:
            continue
        argument_spec = FLAG_PATTERN.sub("", item["header"])
        argument_spec = re.sub(r"[,\s]+", " ", argument_spec).strip()
        description = item["description"].strip()
        default_match = re.search(r"\(default:\s*([^)]*)\)", description, re.IGNORECASE)
        long_flags = [flag for flag in flags if flag.startswith("--")]
        choices: list[str] = []
        allowed_match = re.search(r"(?:allowed values|allowed):\s*([A-Za-z0-9_,\s|/-]+)", description, re.IGNORECASE)
        if allowed_match:
            choices = [value.strip(" '`") for value in re.split(r"[,|]", allowed_match.group(1)) if value.strip()]
        if not choices:
            bullet_choices = re.findall(r"(?:^|\s)-\s*([A-Za-z][A-Za-z0-9_-]*)(?:\s+\([^)]*\))?:", description)
            if len(bullet_choices) > 1:
                choices = bullet_choices
        if not choices:
            one_of_match = re.search(r"one of:\s*([A-Za-z0-9_,\s|/-]+)", description, re.IGNORECASE)
            if one_of_match:
                choices = [value.strip(" '`") for value in re.split(r"[,|]", one_of_match.group(1)) if value.strip()]
        if not choices:
            header_choices = re.search(r"[\[{]([^\]}]+)[\]}]", item["header"])
            if header_choices and re.search(r"[,|\s]", header_choices.group(1).strip()):
                choices = [value.strip(" '`") for value in re.split(r"[,|\s]+", header_choices.group(1).strip()) if value.strip()]
        range_match = re.search(r"(?:valid range|range)\s*[:=]?\s*(-?\d+(?:\.\d+)?)\s*(?:to|\.\.)\s*(-?\d+(?:\.\d+)?)", description, re.IGNORECASE)
        if not range_match:
            range_match = re.search(r"<(-?\d+(?:\.\d+)?)\.\.\.(-?\d+(?:\.\d+)?)>", item["header"])
        if not choices and "either an exact number" in description:
            choice_source = description.split("(default:", 1)[0]
            choices = re.findall(r"'([^']+)'", choice_source)
        action_only = any(flag in ACTION_ONLY_FLAGS for flag in flags)
        category = _option_category(flags, item["group"], action_only)
        presentation = _option_presentation(long_flags[0] if long_flags else flags[0], description, action_only)
        if not argument_spec:
            value_kind = "boolean"
        elif choices:
            value_kind = "number_or_enum" if "either an exact number" in description else "enum"
        elif range_match or re.fullmatch(r"(?:N|INDEX|COUNT|SIZE|PORT|THREADS|MI[Bb]|SECONDS)", argument_spec.split()[0], re.IGNORECASE):
            value_kind = "number"
        else:
            value_kind = "text"
        environment_match = re.search(r"\(env:\s*([^)]*)\)", description, re.IGNORECASE)
        positive_flags = [flag for flag in long_flags if not flag.startswith("--no-")]
        negative_flags = [flag for flag in long_flags if flag.startswith("--no-")]
        boolean_pair = any(f"--no-{flag[2:]}" in negative_flags for flag in positive_flags)
        options.append({
            "group": item["group"],
            "category": category,
            "flags": flags,
            "canonical_flag": long_flags[0] if long_flags else flags[0],
            "argument_spec": argument_spec,
            "argument_count": len(argument_spec.split()),
            "value_kind": value_kind,
            "boolean_pair": boolean_pair,
            "default": default_match.group(1).strip() if default_match else None,
            "choices": choices,
            "range": {"min": float(range_match.group(1)), "max": float(range_match.group(2))} if range_match else None,
            "environment_variable": environment_match.group(1) if environment_match else None,
            "description": description,
            "action_only": action_only,
            "configurable": not action_only,
            "managed_by_app": any(flag in APP_MANAGED_FLAGS for flag in flags),
            "restart_required": not action_only,
            **presentation,
        })
    return options


def validate_option_overrides(options: list[dict[str, Any]], overrides: Any) -> dict[str, Any]:
    """Validate persisted user overrides against this executable's catalog."""
    if not isinstance(overrides, dict):
        raise ValueError("Server option overrides must be an object.")
    by_flag = {option["canonical_flag"]: option for option in options}
    validated: dict[str, Any] = {}
    for flag, value in overrides.items():
        option = by_flag.get(str(flag))
        if option is None:
            raise ValueError(f"This server build does not expose {flag}.")
        if option["action_only"]:
            raise ValueError(f"{flag} is an action-only command, not a server setting.")
        if option.get("managed_by_app"):
            raise ValueError(f"{flag} is managed by the app's model/server controls.")
        if option["value_kind"] == "boolean":
            if not isinstance(value, bool):
                raise ValueError(f"{flag} requires a true/false value.")
            if value is False and not option.get("boolean_pair"):
                raise ValueError(f"{flag} has no matching off flag in this build.")
            validated[flag] = value
            continue
        count = int(option.get("argument_count", 1))
        values = value if isinstance(value, list) else [value]
        if count > 1 and len(values) != count:
            raise ValueError(f"{flag} requires {count} separate values.")
        if not values or any(item is None or str(item).strip() == "" for item in values):
            raise ValueError(f"{flag} requires a value.")
        normalized: list[str] = [str(item).strip() for item in values]
        choices = option.get("choices") or []
        value_kind = option["value_kind"]
        if value_kind == "enum" and (len(normalized) != 1 or normalized[0] not in choices):
            raise ValueError(f"{flag} must be one of: {', '.join(choices)}.")
        if value_kind == "number_or_enum" and len(normalized) == 1 and normalized[0] not in choices:
            try:
                number = float(normalized[0])
            except ValueError as exc:
                raise ValueError(f"{flag} must be numeric or one of: {', '.join(choices)}.") from exc
            if not math.isfinite(number):
                raise ValueError(f"{flag} must be a finite number.")
        if value_kind == "number":
            for item in normalized:
                try:
                    number = float(item)
                except ValueError as exc:
                    raise ValueError(f"{flag} requires numeric values.") from exc
                if not math.isfinite(number):
                    raise ValueError(f"{flag} requires finite numeric values.")
                bounds = option.get("range")
                if bounds and not bounds["min"] <= number <= bounds["max"]:
                    raise ValueError(f"{flag} must be between {bounds['min']} and {bounds['max']}.")
        if value_kind == "text" and choices and len(normalized) == 1 and normalized[0] not in choices:
            raise ValueError(f"{flag} must be one of: {', '.join(choices)}.")
        validated[flag] = normalized if count > 1 else normalized[0]
    return validated


def option_override_arguments(options: list[dict[str, Any]], overrides: dict[str, Any]) -> list[str]:
    """Turn validated option values into an argv tail (never a shell string)."""
    by_flag = {option["canonical_flag"]: option for option in options}
    arguments: list[str] = []
    for flag, value in overrides.items():
        option = by_flag[flag]
        if option["value_kind"] == "boolean":
            if option.get("boolean_pair"):
                desired = "--" + flag[2:] if value else "--no-" + flag[2:]
                arguments.append(desired)
            elif value:
                arguments.append(flag)
            continue
        arguments.append(flag)
        arguments.extend(str(item) for item in (value if isinstance(value, list) else [value]))
    return arguments


class ServerCapabilityStore:
    """Cache exact executable version/help by file identity; no network used."""

    def __init__(self, cache_path: str | Path):
        self.cache_path = Path(cache_path)
        self._lock = threading.RLock()
        self._cache: dict[str, dict[str, Any]] = {}
        try:
            document = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if document.get("schema_version") == CACHE_SCHEMA_VERSION and isinstance(document.get("servers"), dict):
                self._cache = document["servers"]
        except (OSError, json.JSONDecodeError, AttributeError):
            pass

    def inspect(self, executable: str | Path, force: bool = False) -> dict[str, Any]:
        path = Path(executable).expanduser().resolve()
        if not path.is_file():
            return {"available": False, "error": "llama-server executable not found", "options": []}
        stat = path.stat()
        identity = {"path": str(path), "size_bytes": stat.st_size, "modified_ns": stat.st_mtime_ns}
        key = str(path).casefold()
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached.get("identity") == identity and not force:
                return dict(cached["capabilities"])
            version = _run([str(path), "--version"], timeout=15)
            help_result = _run([str(path), "--help"], timeout=20)
            if not help_result.get("available") or not help_result.get("stdout"):
                return {"available": False, "identity": identity, "error": help_result.get("error") or help_result.get("stderr") or "llama-server did not return help text", "options": []}
            help_text = help_result["stdout"]
            capabilities = {
                "available": True,
                "identity": identity,
                "version": version.get("stdout") or version.get("stderr") or "Unknown llama.cpp version",
                "help_line_count": len(help_text.splitlines()),
                "options": parse_server_help(help_text),
                "help_text": help_text,
                "source": "configured llama-server --help",
            }
            self._cache[key] = {"identity": identity, "capabilities": capabilities}
            try:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                temporary_path = self.cache_path.with_suffix(self.cache_path.suffix + ".tmp")
                temporary_path.write_text(json.dumps({"schema_version": CACHE_SCHEMA_VERSION, "servers": self._cache}, indent=2), encoding="utf-8")
                temporary_path.replace(self.cache_path)
            except OSError:
                pass
            return dict(capabilities)
