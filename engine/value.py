"""The two numbers the demo measures about itself, from its own answers.

1. Time from a question arriving to an answer that names its evidence.
2. How many answers were produced without evidence.

Both are measured on this host, on this process, by the same path the page uses. Nothing here is
estimated, and nothing is claimed about a live site: the questions are synthetic and so are the
readings behind them.
"""
from __future__ import annotations

import statistics
import threading
from collections import deque


class Meter:
    """A bounded record of answered questions, kept in memory for the life of the process."""

    def __init__(self, capacity: int = 400) -> None:
        self._rows: deque = deque(maxlen=capacity)
        self._lock = threading.Lock()

    def record(self, *, surface: str, language: str, elapsed_ms: float, evidence_count: int,
               refused: bool = False, intent: str | None = None) -> None:
        with self._lock:
            self._rows.append({"surface": surface, "language": language,
                               "elapsed_ms": round(float(elapsed_ms), 2),
                               "evidence_count": int(evidence_count),
                               "refused": bool(refused), "intent": intent})

    @property
    def measured(self) -> int:
        with self._lock:
            return len(self._rows)

    def summary(self) -> dict:
        with self._lock:
            rows = list(self._rows)
        if not rows:
            return {"measured": 0, "with_evidence": 0, "without_evidence": 0, "refusals": 0,
                    "median_ms": None, "p90_ms": None, "fastest_ms": None, "slowest_ms": None,
                    "languages": {}, "simulation_only": True}
        with_ev = [r for r in rows if r["evidence_count"] > 0 and not r["refused"]]
        without = [r for r in rows if not (r["evidence_count"] > 0 and not r["refused"])]
        times = sorted(r["elapsed_ms"] for r in with_ev) or sorted(r["elapsed_ms"] for r in rows)
        p90 = times[min(len(times) - 1, int(round(0.9 * (len(times) - 1))))]
        langs: dict[str, int] = {}
        for r in rows:
            langs[r["language"]] = langs.get(r["language"], 0) + 1
        return {"measured": len(rows), "with_evidence": len(with_ev), "without_evidence": len(without),
                "refusals": sum(1 for r in rows if r["refused"]),
                "median_ms": round(statistics.median(times), 1), "p90_ms": round(p90, 1),
                "fastest_ms": round(times[0], 1), "slowest_ms": round(times[-1], 1),
                "languages": langs, "simulation_only": True}


METER = Meter()
