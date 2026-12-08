"""ciraXai fidelity pass: a signal model that behaves like a plant, not like a script.

Three properties matter and each has a test:
  1. inertia - every physical channel moves toward a target through a first-order lag, so a step
     in a driver shows up as a ramp, not a jump
  2. coupling - vibration and current rise together because both follow load and wear; temperature
     lags vibration because a machine heats up after it starts working, not at the same instant
  3. cadence - each source samples on its own period, so a window holds an uneven, realistic mix,
     and a source that misses its period is reported stale instead of silently repeated

Deterministic: same seed and same drivers give the same stream.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Channel:
    """One measured channel of one sensor."""
    sensor_id: str
    entity_id: str
    metric: str
    unit: str
    period_s: float          # sampling period
    tau_s: float             # first-order lag: how fast it follows its target
    noise: float             # 1-sigma measurement noise
    base: float = 0.0        # offset added to the modelled target


# Plausible industrial values for a hydraulic press cell and its utilities.
CHANNELS: tuple[Channel, ...] = (
    Channel("SENSOR-VIB-01", "PRESS-01", "vibration_mm_s", "mm/s", 1.0, 2.0, 0.05),
    Channel("SENSOR-VIB-01", "PRESS-01", "temperature_c", "degC", 5.0, 45.0, 0.15),
    Channel("SENSOR-VIB-01", "PRESS-01", "current_a", "A", 1.0, 3.0, 0.08),
    Channel("SENSOR-PUMP-02", "PUMP-204", "vibration_mm_s", "mm/s", 2.0, 3.0, 0.04),
    Channel("SENSOR-PUMP-02", "PUMP-204", "temperature_c", "degC", 5.0, 60.0, 0.12),
    Channel("SENSOR-PUMP-02", "PUMP-204", "current_a", "A", 2.0, 4.0, 0.06),
    Channel("WORK-TAG-07", "WORKER-07", "distance_to_press_m", "m", 2.0, 0.8, 0.03),
    Channel("ENV-01", "SITE-ALPHA", "ambient_temperature_c", "degC", 5.0, 120.0, 0.08),
    Channel("ENV-01", "SITE-ALPHA", "humidity_pct", "%", 5.0, 120.0, 0.3),
    Channel("ENV-01", "SITE-ALPHA", "air_quality_index", "count", 5.0, 90.0, 0.6),
    # packing line B: an outfeed conveyor with its own drive and gearbox
    Channel("SENSOR-CONV-03", "CONVEYOR-01", "vibration_mm_s", "mm/s", 2.0, 2.5, 0.04),
    Channel("SENSOR-CONV-03", "CONVEYOR-01", "current_a", "A", 2.0, 3.0, 0.07),
    Channel("SENSOR-CONV-03", "CONVEYOR-01", "temperature_c", "degC", 5.0, 50.0, 0.12),
    Channel("SENSOR-CONV-03", "CONVEYOR-01", "speed_mps", "m/s", 2.0, 1.2, 0.01),
    # utilities: the air compressor that feeds both lines
    Channel("SENSOR-COMP-04", "COMPRESSOR-01", "pressure_bar", "bar", 2.0, 4.0, 0.03),
    Channel("SENSOR-COMP-04", "COMPRESSOR-01", "temperature_c", "degC", 5.0, 70.0, 0.14),
    Channel("SENSOR-COMP-04", "COMPRESSOR-01", "current_a", "A", 2.0, 5.0, 0.09),
    # site environment: how loud the press cell is, measured in the cell
    Channel("NOISE-01", "SITE-ALPHA", "noise_db", "dB(A)", 5.0, 20.0, 0.4),
)


@dataclass
class Drivers:
    """What the plant is doing. A fault is a physical change, not a value override."""
    load: float = 0.62          # 0..1 duty of the press
    wear: float = 0.0           # 0..1 bearing wear, ramps in on a machine-condition scenario
    ambient: float = 27.0
    worker_near: bool = False   # operator working in the press cell
    gateway_up: bool = True


@dataclass
class SignalModel:
    seed: int = 42
    channels: tuple[Channel, ...] = CHANNELS
    rng: random.Random = field(init=False)
    state: dict[str, float] = field(default_factory=dict, init=False)
    last_emit: dict[str, float] = field(default_factory=dict, init=False)
    phase: dict[str, float] = field(default_factory=dict, init=False)
    _missed: dict[str, int] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)
        self.state = {}
        self.last_emit = {}
        self._missed = {}
        for ch in self.channels:
            key = self._key(ch)
            self.state[key] = self._target(ch, Drivers())  # start settled at a normal condition
            # stagger each source's sampling instant: real sensors do not all fire on the same tick,
            # so a window holds an uneven mix rather than one synchronised batch
            self.phase[key] = (sum(ord(c) for c in key) % max(1, int(ch.period_s * 10))) / 10.0
            self.last_emit[key] = self.phase[key] - ch.period_s
            self._missed[key] = 0

    @staticmethod
    def _key(ch: Channel) -> str:
        return f"{ch.sensor_id}|{ch.metric}"

    # ---- physics
    def _target(self, ch: Channel, d: Drivers) -> float:
        m, s = ch.metric, ch.sensor_id
        if s == "SENSOR-VIB-01":
            if m == "vibration_mm_s":
                return 2.6 + 1.9 * d.load + 6.4 * d.wear
            if m == "current_a":
                return 15.2 + 6.1 * d.load + 1.8 * d.wear
            if m == "temperature_c":
                # a machine heats with the work it does: current drives it, ambient biases it, and a
                # worn bearing adds friction heat of its own
                return 34.0 + 1.5 * (15.2 + 6.1 * d.load + 1.8 * d.wear) + 0.18 * d.ambient + 12.0 * d.wear
        if s == "SENSOR-PUMP-02":
            if m == "vibration_mm_s":
                return 1.7 + 1.2 * d.load + 1.6 * d.wear
            if m == "current_a":
                return 8.1 + 2.0 * d.load + 0.7 * d.wear
            if m == "temperature_c":
                return 31.0 + 2.2 * (8.1 + 2.0 * d.load) + 0.2 * d.ambient
        if s == "WORK-TAG-07":
            return 1.05 if d.worker_near else 4.35
        if s == "SENSOR-CONV-03":
            if m == "vibration_mm_s":
                return 1.35 + 0.95 * d.load + 3.10 * d.wear
            if m == "current_a":
                return 6.4 + 2.3 * d.load + 0.9 * d.wear
            if m == "temperature_c":
                return 29.0 + 1.1 * (6.4 + 2.3 * d.load) + 0.14 * d.ambient + 5.0 * d.wear
            if m == "speed_mps":
                return 0.62 + 0.34 * d.load
        if s == "SENSOR-COMP-04":
            if m == "pressure_bar":
                return 6.1 + 1.7 * d.load
            if m == "current_a":
                return 11.2 + 3.1 * d.load + 1.2 * d.wear
            if m == "temperature_c":
                return 33.0 + 1.4 * (11.2 + 3.1 * d.load) + 0.22 * d.ambient + 9.0 * d.wear
        if s == "NOISE-01":
            if m == "noise_db":
                return 72.5 + 9.0 * d.load + (5.5 if d.worker_near else 0.0) + 1.5 * d.wear
        if s == "ENV-01":
            if m == "ambient_temperature_c":
                return d.ambient
            if m == "humidity_pct":
                return 46.0 + 0.15 * (d.ambient - 27.0)
            if m == "air_quality_index":
                return 32.0 + 8.0 * d.load
        return ch.base

    def step(self, t: float, dt: float, drivers: Drivers) -> dict[str, float]:
        """Advance every channel one time step and return the true (un-noised) state."""
        for ch in self.channels:
            key = self._key(ch)
            target = self._target(ch, drivers)
            current = self.state[key]
            alpha = 1.0 - math.exp(-dt / ch.tau_s)   # exact first-order step
            self.state[key] = current + alpha * (target - current)
        return dict(self.state)

    # ---- sampling
    def sample(self, t: float, drivers: Drivers) -> list[dict[str, Any]]:
        """Return the readings that are due at this instant. A missing gateway drops sensor traffic."""
        out: list[dict[str, Any]] = []
        for ch in self.channels:
            key = self._key(ch)
            if t - self.last_emit[key] + 1e-9 < ch.period_s:
                continue
            if ch.sensor_id.startswith("SENSOR") and not drivers.gateway_up:
                self._missed[key] += 1
                continue
            self._missed[key] = 0
            self.last_emit[key] = t
            true_value = self.state[key]
            value = true_value + self.rng.gauss(0.0, ch.noise)
            out.append({"sensor_id": ch.sensor_id, "entity_id": ch.entity_id, "metric": ch.metric,
                        "unit": ch.unit, "value": round(value, 3), "t": round(t, 3),
                        "true_value": round(true_value, 3), "quality": "good"})
        return out

    def freshness(self, t: float) -> dict[str, dict[str, Any]]:
        """Per-channel staleness: how long since the last sample, and whether that is too long."""
        out = {}
        for ch in self.channels:
            key = self._key(ch)
            age = t - self.last_emit[key]
            stale_after = ch.period_s * 3
            out[key] = {"sensor_id": ch.sensor_id, "metric": ch.metric, "age_s": round(age, 3),
                        "period_s": ch.period_s,
                        "quality": "stale" if age > stale_after else "good"}
        return out


def wear_ramp(t: float, start: float = 30.0, ramp_s: float = 180.0) -> float:
    """Bearing wear develops over minutes. This is what makes a threshold crossing look real."""
    if t <= start:
        return 0.0
    return min(1.0, (t - start) / ramp_s)
