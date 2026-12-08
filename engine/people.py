"""The people layer: who is on site, where, since when, doing what, and the device signal behind it.

The plant model already carried machines and three people. A supervisor's questions are about
people, so the people get the same treatment the machines get: a named person, a zone, a shift,
a device that reports a reading with a timestamp, and a record the agent can point at.

Every reading here is a signal from a wearable device, never a health or medical conclusion.
The words that would turn a device signal into a diagnosis are kept out of the payload and a test
holds that line.
"""
from __future__ import annotations

import random
from typing import Any

# The five zones the site is drawn as. The ids are what the agent quotes; the names are what a
# person reads.
ZONES = [
    {"id": "ENGINE-ROOM", "ar": "غرفة المحركات", "en": "Engine room"},
    {"id": "LINE-A", "ar": "خط الإنتاج أ", "en": "Line A"},
    {"id": "PACKING", "ar": "التعبئة", "en": "Packing"},
    {"id": "BREAK-ROOM", "ar": "غرفة الاستراحة", "en": "Break room"},
    {"id": "CONTROL-ROOM", "ar": "غرفة التحكم", "en": "Control room"},
]
ZONE_IDS = [z["id"] for z in ZONES]
ZONE_NAME = {z["id"]: z for z in ZONES}

# Where a person's activity comes from: the zone they are standing in.
ACTIVITY = {
    "ENGINE-ROOM": ("checking the cooling pump", "يفحص مضخة التبريد"),
    "LINE-A": ("operating the press cell", "يشغّل خلية المكبس"),
    "PACKING": ("packing outfeed", "يعمل على التعبئة"),
    "BREAK-ROOM": ("on a scheduled break", "في استراحة مجدولة"),
    "CONTROL-ROOM": ("watching the console", "يراقب لوحة العمليات"),
}

# The roster. shift A is on site now; the two on shift B are the people the supervisor asks about
# when he asks who is missing.
ROSTER = [
    {"id": "WORKER-07", "name": "K. Saleh", "ar": "ك. صالح", "role": "Machine operator",
     "role_ar": "مشغّل معدة", "shift": "A", "device": "WORK-TAG-07", "home": "LINE-A", "on_site": True},
    {"id": "WORKER-12", "name": "M. Adel", "ar": "م. عادل", "role": "Maintenance technician",
     "role_ar": "فني صيانة", "shift": "A", "device": "WORK-TAG-12", "home": "ENGINE-ROOM", "on_site": True},
    {"id": "WORKER-03", "name": "H. Fathy", "ar": "ح. فتحي", "role": "Shift supervisor",
     "role_ar": "مشرف وردية", "shift": "A", "device": "WORK-TAG-03", "home": "CONTROL-ROOM", "on_site": True},
    {"id": "WORKER-21", "name": "A. Kamal", "ar": "أ. كمال", "role": "Quality inspector",
     "role_ar": "مفتش جودة", "shift": "A", "device": "WORK-TAG-21", "home": "PACKING", "on_site": True},
    {"id": "WORKER-25", "name": "S. Nabil", "ar": "س. نبيل", "role": "Packing operator",
     "role_ar": "عامل تعبئة", "shift": "A", "device": "WORK-TAG-25", "home": "PACKING", "on_site": True},
    {"id": "WORKER-31", "name": "R. Hassan", "ar": "ر. حسن", "role": "Electrician",
     "role_ar": "فني كهرباء", "shift": "A", "device": "WORK-TAG-31", "home": "ENGINE-ROOM", "on_site": True},
    {"id": "WORKER-34", "name": "T. Omar", "ar": "ت. عمر", "role": "Forklift driver",
     "role_ar": "سائق رافعة", "shift": "A", "device": "WORK-TAG-34", "home": "PACKING", "on_site": True},
    {"id": "WORKER-42", "name": "N. Samir", "ar": "ن. سمير", "role": "Machine operator",
     "role_ar": "مشغّل معدة", "shift": "B", "device": "WORK-TAG-42", "home": "LINE-A", "on_site": False},
    {"id": "WORKER-45", "name": "F. Ashraf", "ar": "ف. أشرف", "role": "Control room operator",
     "role_ar": "مشغّل غرفة تحكم", "shift": "B", "device": "WORK-TAG-45", "home": "CONTROL-ROOM", "on_site": False},
]

# A device signal, not a diagnosis: how steady the person's movement reads, and how long since the
# device last recorded a pause. Nothing here is a medical measurement.
SIGNAL_LABELS = {
    "attention_pct": ("attention signal", "إشارة انتباه"),
    "fatigue_signal_pct": ("fatigue signal", "إشارة إجهاد"),
}


class PeopleModel:
    """Seeded movement of a named roster between five zones, one step per simulator tick."""

    def __init__(self, seed: int = 42, tick_seconds: float = 1.0) -> None:
        self.rng = random.Random(seed + 7)
        self.tick_seconds = tick_seconds
        self.people: list[dict[str, Any]] = []
        for member in ROSTER:
            self.people.append({
                **member,
                "zone": member["home"] if member["on_site"] else None,
                "since_tick": 0,
                "activity": None,
                "attention_pct": round(self.rng.uniform(62, 94), 1),
                "fatigue_signal_pct": round(self.rng.uniform(8, 38), 1),
                "movement_m": 0.0,
                "dwell": self.rng.randint(25, 90),
            })
        self._apply_activity()

    # -- internals -------------------------------------------------------------------------
    def _apply_activity(self) -> None:
        for p in self.people:
            if p["zone"] is None:
                p["activity"], p["activity_ar"] = ("off site", "خارج الموقع")
            else:
                p["activity"], p["activity_ar"] = ACTIVITY[p["zone"]]

    def _move(self, p: dict, tick: int) -> None:
        """A person changes zone, or stays and their device signal drifts."""
        if p["zone"] is None:
            return
        if tick - p["since_tick"] >= p["dwell"]:
            choices = [z for z in ZONE_IDS if z != p["zone"]]
            # people drift toward their home zone, and the break room pulls everyone eventually
            weights = []
            for z in choices:
                weight = 3.0 if z == p["home"] else 1.0
                if z == "BREAK-ROOM":
                    weight += 0.8
                weights.append(weight)
            p["zone"] = self.rng.choices(choices, weights=weights, k=1)[0]
            p["since_tick"] = tick
            p["dwell"] = self.rng.randint(25, 90)
            p["movement_m"] = round(self.rng.uniform(12.0, 48.0), 1)
        else:
            p["movement_m"] = round(self.rng.uniform(0.0, 6.0) if self.rng.random() < 0.35 else 0.0, 1)
        drift = self.rng.uniform(-1.2, 1.2)
        p["attention_pct"] = round(min(99.0, max(35.0, p["attention_pct"] + drift)), 1)
        p["fatigue_signal_pct"] = round(min(85.0, max(3.0, p["fatigue_signal_pct"] + self.rng.uniform(-0.5, 0.6))), 1)
        p["activity"], p["activity_ar"] = ACTIVITY[p["zone"]]

    # -- public ----------------------------------------------------------------------------
    def step(self, tick: int) -> None:
        for p in self.people:
            self._move(p, tick)

    def snapshot(self, tick: int) -> list[dict]:
        out = []
        for p in self.people:
            row = {k: p[k] for k in ("id", "name", "ar", "role", "role_ar", "shift", "device", "zone",
                                     "activity", "activity_ar", "attention_pct", "fatigue_signal_pct",
                                     "movement_m", "on_site")}
            row["time_in_zone_s"] = round((tick - p["since_tick"]) * self.tick_seconds, 1)
            row["present"] = p["zone"] is not None
            out.append(row)
        return out

    def readings(self, tick: int) -> list[tuple[str, str, dict]]:
        """(device, entity, values) for every person on site: the record the agent points at."""
        rows = []
        for p in self.people:
            if p["zone"] is None:
                continue
            rows.append((p["device"], p["id"], {
                "zone": p["zone"],
                "presence": "in_zone",
                "time_in_zone_s": round((tick - p["since_tick"]) * self.tick_seconds, 1),
                "movement_m": p["movement_m"],
                "attention_pct": p["attention_pct"],
                "fatigue_signal_pct": p["fatigue_signal_pct"],
            }))
        return rows

    def zone_counts(self, tick: int) -> list[dict]:
        people = self.snapshot(tick)
        rows = []
        for z in ZONES:
            here = [p for p in people if p["zone"] == z["id"]]
            rows.append({"id": z["id"], "ar": z["ar"], "en": z["en"], "count": len(here),
                         "people": [p["id"] for p in here]})
        return rows

    def roster_status(self, tick: int) -> dict:
        people = self.snapshot(tick)
        on = [p for p in people if p["present"]]
        off = [p for p in people if not p["present"]]
        return {"on_site": len(on), "off_site": len(off),
                "shift_a": [p["id"] for p in people if p["shift"] == "A"],
                "shift_b": [p["id"] for p in people if p["shift"] == "B"],
                "missing": [p["id"] for p in off]}
