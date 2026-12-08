"""Clocked replay: the simulation emits on a clock, like a feed, instead of dumping a batch.

The console subscribes to this and fills in while someone is watching. Time is simulated (one frame
per simulated second by default) and wall-clock pacing is optional: tests run unpaced, a demo runs
paced, and the stream content is identical either way because the clock only decides when a frame is
handed over, never what it contains.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from engine.signals import Drivers, SignalModel, wear_ramp


@dataclass
class StreamRunner:
    model: SignalModel
    drivers_fn: Callable[[float], Drivers]
    dt: float = 1.0
    start: float = 0.0
    t0: datetime = field(default_factory=lambda: datetime(2026, 12, 8, 2, 0, 0, tzinfo=timezone.utc))

    def _drivers(self, t: float) -> Drivers:
        return self.drivers_fn(t)

    def frame(self, t: float) -> dict[str, Any]:
        d = self._drivers(t)
        self.model.step(t, self.dt, d)
        samples = self.model.sample(t, d)
        return {
            "t": round(t, 3),
            "ts": (self.t0 + timedelta(seconds=t)).isoformat().replace("+00:00", "Z"),
            "drivers": {"load": round(d.load, 3), "wear": round(d.wear, 3),
                        "ambient": round(d.ambient, 2), "worker_near": d.worker_near,
                        "gateway_up": d.gateway_up},
            "samples": samples,
            "freshness": self.model.freshness(t),
            "simulation_only": True,
        }

    def frames(self, seconds: float, pace: bool = False, wall_seconds_per_frame: float = 0.25
               ) -> Iterator[dict[str, Any]]:
        n = int(round(seconds / self.dt))
        for i in range(1, n + 1):
            t = self.start + i * self.dt
            frame = self.frame(t)
            if pace:
                time.sleep(wall_seconds_per_frame)
            yield frame

    def write_jsonl(self, path: str | Path, seconds: float, pace: bool = False,
                    wall_seconds_per_frame: float = 0.25) -> dict[str, Any]:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        samples = 0
        with out.open("w") as fh:
            for frame in self.frames(seconds, pace=pace, wall_seconds_per_frame=wall_seconds_per_frame):
                fh.write(json.dumps(frame, sort_keys=True) + "\n")
                count += 1
                samples += len(frame["samples"])
        return {"path": str(out), "frames": count, "samples": samples,
                "simulated_seconds": seconds, "simulation_only": True}


def machine_condition_drivers(t: float) -> Drivers:
    """The scenario the jury sees: normal running, then bearing wear developing over minutes."""
    return Drivers(load=0.62, wear=wear_ramp(t, start=30.0, ramp_s=120.0), ambient=27.0)


def normal_drivers(t: float) -> Drivers:
    return Drivers(load=0.62, wear=0.0, ambient=27.0)
