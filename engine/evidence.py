"""Structured evidence.

The analysis carries evidence as sentences, because that is what a person reads. A jury asks for the
numbers, so the same sentences are parsed into sensor, value, unit and threshold, and the numbers are
what the console shows and what the approval digest covers.
"""
from __future__ import annotations

import re
from typing import Any

PATTERN = re.compile(
    r"(?P<sensor>[A-Za-z0-9_\-]+)\s*=\s*(?P<value>-?\d+(?:\.\d+)?)\s*(?P<unit>[^\s,;]*)?"
    r"(?:.*?threshold\s*(?P<threshold>-?\d+(?:\.\d+)?)\s*(?P<threshold_unit>[^\s,;]*))?",
    re.IGNORECASE)


def parse_evidence(items: list[str]) -> list[dict[str, Any]]:
    """Every evidence sentence, with whatever numbers it carries pulled out. Never invents a value."""
    parsed: list[dict[str, Any]] = []
    for text in items or []:
        match = PATTERN.search(str(text))
        if not match:
            parsed.append({"raw": str(text), "sensor": None, "value": None, "unit": None,
                           "threshold": None})
            continue
        value = float(match.group("value"))
        threshold = match.group("threshold")
        parsed.append({
            "raw": str(text),
            "sensor": match.group("sensor"),
            "value": value,
            "unit": (match.group("unit") or "").strip() or None,
            "threshold": float(threshold) if threshold is not None else None,
            "threshold_unit": (match.group("threshold_unit") or "").strip() or None,
            "crossed": (value > float(threshold)) if threshold is not None else None,
        })
    return parsed
