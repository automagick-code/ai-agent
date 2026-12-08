"""Decides each setting's value and where it came from.

A layer is {setting_id: value}. A missing id means "not set". Later layers win.
"""
from __future__ import annotations

from typing import Any, Mapping


def resolve(entry: dict, layers: list[tuple[str, dict]], env: Mapping[str, str]) -> dict[str, Any]:
    """Returns {value, source}. value None means: send nothing, llama.cpp decides."""
    value, source = None, "llama.cpp default"
    for name in entry.get("env", []):
        if name in env:
            source = f"environment variable {name}={env[name]}"
            break
    for layer_name, values in layers:
        if entry["id"] in values:
            value, source = values[entry["id"]], layer_name
    return {"value": value, "source": source}


def clean(entry: dict, value: Any, facts: Mapping[str, Any] | None = None) -> Any:
    """Returns the value in the right type, or raises ValueError with a readable message."""
    kind, label = entry["type"], entry["label"]
    if kind in ("switch", "bool"):
        if not isinstance(value, bool):
            raise ValueError(f"{label}: must be on or off")
        return value
    text = str(value).strip()
    if kind == "choice":
        if text not in entry["choices"]:
            raise ValueError(f"{label}: must be one of {', '.join(entry['choices'])}")
        return text
    if kind in ("int", "float"):
        if text in entry.get("words", []):
            return text
        try:
            number = int(text) if kind == "int" else float(text)
        except ValueError:
            raise ValueError(f"{label}: needs a {'whole ' if kind == 'int' else ''}number") from None
        low, high = entry.get("min"), entry.get("max")
        high = (facts or {}).get(entry.get("max_from")) or high
        if number != number or (low is not None and number < low) or (high is not None and number > high):
            raise ValueError(f"{label}: allowed range is {low} to {high if high is not None else 'any'}")
        return number
    if not text:
        raise ValueError(f"{label}: is empty (untick Override instead)")
    return text
