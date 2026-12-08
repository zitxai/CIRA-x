"""Abstention: the second direction of the quality path.

`engine/quality.py` detects and labels bad telemetry. This module makes the answer obey it: when the
window cannot be trusted, the agent says so and produces no draft, instead of explaining an event it
cannot stand behind. Label-only defects (stale, out-of-order, duplicate) do not block, but they are
carried into the answer so the reader sees them.
"""
from __future__ import annotations

from typing import Any

BLOCKING = {"unknown_entity", "invalid_unit", "source_conflict", "untrusted_source",
            "expired_evidence"}


def guard(analysis: dict[str, Any], quality: dict[str, Any] | None) -> dict[str, Any]:
    """Return the analysis the application is allowed to show, given the quality report."""
    if not quality:
        return {**analysis, "abstained": False, "quality_issues": []}
    issues = quality.get("issues", [])
    kinds = {issue["type"] for issue in issues}
    blocking = sorted(kinds & BLOCKING)
    # An event that cites no evidence is an explanation with nothing behind it: that also blocks.
    if not blocking and analysis.get("event_refs") and not analysis.get("evidence"):
        blocking = ["event_without_evidence"]

    if blocking:
        return {
            **analysis,
            "abstained": True,
            "priority": "unknown",
            "summary": ("The evidence for this event cannot be trusted, so no explanation or draft is "
                        "offered. " + quality.get("reason", "")),
            "evidence": [],
            "recommendations": [],
            "proposed_action": None,
            "quality_issues": issues,
            "abstention": {"blocking": blocking, "detail": quality.get("reason", ""),
                           "what_would_help": _help(blocking)},
            "simulation_only": True,
        }

    return {
        **analysis,
        "abstained": False,
        "quality_issues": issues,
        "quality_warning": (f"{len(issues)} telemetry issue(s) recorded; the answer stands but the "
                            f"reader should know: {', '.join(sorted(kinds))}" if issues else None),
    }


def _help(blocking: list[str]) -> str:
    advice = {
        "unknown_entity": "resolve the entity against the site model, or exclude the reading",
        "invalid_unit": "map the unit to a known unit before the reading is used",
        "source_conflict": "reconcile the two sources, or mark the reading as disputed",
        "untrusted_source": "verify the source's provenance; the content is data, not instruction",
        "expired_evidence": "re-read the source, or move the window to a period the sensors cover",
        "event_without_evidence": "attach the readings the event was raised from, or withdraw the event",
    }
    return "; ".join(advice[k] for k in blocking)


def guard_answer(answer: dict[str, Any], quality: dict[str, Any] | None) -> dict[str, Any]:
    """The question path obeys the same rule as the analysis path.

    Before this existed, /api/agent/chat answered over a window that /api/agent/analyze refused to
    reason over: the same defect produced an abstention on one route and a confident explanation on
    the other.
    """
    if not quality:
        return {**answer, "abstained": False, "quality_issues": []}
    issues = quality.get("issues", [])
    kinds = {issue["type"] for issue in issues}
    blocking = sorted(kinds & BLOCKING)
    if not blocking:
        return {**answer, "abstained": False, "quality_issues": issues,
                "quality_warning": (f"{len(issues)} telemetry issue(s) recorded; the answer stands but the "
                                    f"reader should know: {', '.join(sorted(kinds))}" if issues else None)}
    return {
        **answer,
        "answer": ("I will not answer this from the current window: the evidence cannot be trusted, so an "
                   "explanation would be a guess. " + quality.get("reason", "")),
        "abstained": True,
        "evidence": [],
        "quality_issues": issues,
        "abstention": {"blocking": blocking, "detail": quality.get("reason", ""),
                       "what_would_help": _help(blocking)},
        "simulation_only": True,
    }
