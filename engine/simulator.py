from __future__ import annotations

import json
import math
import random
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone

from engine.people import PeopleModel
from engine.quality import DEFECTS, inject, validate
from engine.signals import Drivers, SignalModel, wear_ramp
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


class FactorySimulator:
    """Config-driven synthetic factory simulator. It never connects to real equipment."""

    SCENARIOS = {
        "normal", "machine_condition_anomaly", "worker_proximity_event",
        "environmental_stress", "combined_multi_signal", "edge_disconnect",
        # telemetry defect scenarios: the plant is fine, the data is not
        "quality_stale", "quality_out_of_order", "quality_duplicate", "quality_invalid_unit",
        "quality_unknown_entity", "quality_source_conflict", "quality_prompt_injection",
    }
    SCENARIO_ALIASES = {"bearing_wear": "machine_condition_anomaly", "worker_proximity": "worker_proximity_event"}

    def __init__(self, seed: int = 42, tick_seconds: float = 1.0, autostart: bool = True):
        self.lock = threading.RLock()
        self.rng = random.Random(seed)
        self.seed = seed
        self.tick_seconds = tick_seconds
        self.scenario = "normal"
        self.started_at = time.time()
        self.tick_no = 0
        self.history = deque(maxlen=180)
        self.events = deque(maxlen=100)
        self.actions: list[dict] = []
        self.traces = deque(maxlen=200)
        self._latest: dict[str, Any] = {}
        self._active_alert_keys: set[str] = set()
        self._site_model = json.loads((ROOT / "data" / "demo_site.json").read_text(encoding="utf-8"))
        self.signals = SignalModel(seed=seed)
        self.people_model = PeopleModel(seed=seed, tick_seconds=tick_seconds)
        self.ramp_seconds = 0.0        # 0 = settle at once; >0 = develop the fault in real time
        self._scenario_t = 0.0
        self._thread = None
        self.tick()
        if autostart:
            self._thread = threading.Thread(target=self._run, daemon=True, name="ciraXai-simulator")
            self._thread.start()

    def _known_entities(self) -> set[str]:
        """Every id the validator may see: the dataset, the site root, and the people layer."""
        known = {e["id"] for e in self._site_model["entities"]} | {self._site_model["site"]["id"]}
        known |= {p["id"] for p in self.people_model.people}
        known |= {p["device"] for p in self.people_model.people}
        return known

    @staticmethod
    def _iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _run(self) -> None:
        while True:
            time.sleep(self.tick_seconds)
            self.tick()

    def tick(self) -> dict:
        with self.lock:
            self.tick_no += 1
            t = self.tick_no
            r = self.rng
            scenario = self.scenario
            d = self._drivers()
            self.signals.step(self._scenario_t, self.tick_seconds, d)
            self._scenario_t += self.tick_seconds
            samples = self.signals.sample(self._scenario_t, d)
            truth = self.signals.state
            ts = self._iso()

            press_vib = truth["SENSOR-VIB-01|vibration_mm_s"]
            press_temp = truth["SENSOR-VIB-01|temperature_c"]
            press_current = truth["SENSOR-VIB-01|current_a"]
            pump_vib = truth["SENSOR-PUMP-02|vibration_mm_s"]
            pump_temp = truth["SENSOR-PUMP-02|temperature_c"]
            conv_vib = truth["SENSOR-CONV-03|vibration_mm_s"]
            conv_current = truth["SENSOR-CONV-03|current_a"]
            conv_temp = truth["SENSOR-CONV-03|temperature_c"]
            conv_speed = truth["SENSOR-CONV-03|speed_mps"]
            comp_pressure = truth["SENSOR-COMP-04|pressure_bar"]
            comp_temp = truth["SENSOR-COMP-04|temperature_c"]
            comp_current = truth["SENSOR-COMP-04|current_a"]
            cell_noise = truth["NOISE-01|noise_db"]
            worker_distance = truth["WORK-TAG-07|distance_to_press_m"]
            ambient = truth["ENV-01|ambient_temperature_c"]
            humidity = truth["ENV-01|humidity_pct"]
            aqi = truth["ENV-01|air_quality_index"]

            machine_press = {"id":"PRESS-01","name":"Hydraulic Press 01","line":"LINE-A","status":"running","temperature_c":round(press_temp,1),"vibration_mm_s":round(press_vib,2),"current_a":round(press_current,1),"thresholds":self._site_model["demonstration_thresholds"]["PRESS-01"]}
            machine_pump = {"id":"PUMP-204","name":"Cooling Pump 204","line":"UTILITIES","status":"running","temperature_c":round(pump_temp,1),"vibration_mm_s":round(pump_vib,2),"current_a":round(truth["SENSOR-PUMP-02|current_a"],1),"thresholds":self._site_model["demonstration_thresholds"]["PUMP-204"]}
            machine_conveyor = {"id":"CONVEYOR-01","name":"Outfeed Conveyor 01","line":"LINE-B","status":"running","speed_mps":round(conv_speed,2),"vibration_mm_s":round(conv_vib,2),"temperature_c":round(conv_temp,1),"current_a":round(conv_current,1),"thresholds":self._site_model["demonstration_thresholds"]["CONVEYOR-01"]}
            machine_compressor = {"id":"COMPRESSOR-01","name":"Air Compressor 01","line":"UTILITIES","status":"running","pressure_bar":round(comp_pressure,2),"temperature_c":round(comp_temp,1),"current_a":round(comp_current,1),"thresholds":self._site_model["demonstration_thresholds"]["COMPRESSOR-01"]}
            # one person, one record: the roster is the only source, and this view of it carries
            # the fields the older panels read, so nothing sees two versions of the same worker
            self.people_model.step(t)
            workforce = self.people_model.snapshot(t)
            zones = self.people_model.zone_counts(t)
            roster = self.people_model.roster_status(t)
            now_dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            people = []
            for w in workforce:
                since = None
                if w["present"]:
                    since = (now_dt - timedelta(seconds=w["time_in_zone_s"])).isoformat(timespec="seconds").replace("+00:00", "Z")
                rec = {"id":w["id"],"name":w["name"],"ar":w["ar"],"role":w["role"],"role_ar":w["role_ar"],
                       "shift":w["shift"],"assignment":w["zone"] or "off site","wearable":w["device"],
                       "zone":w["zone"],"activity":w["activity"],"activity_ar":w["activity_ar"],
                       "present":w["present"],"on_site":w["on_site"],"since":since,
                       "time_in_zone_s":w["time_in_zone_s"],"attention_pct":w["attention_pct"],
                       "fatigue_signal_pct":w["fatigue_signal_pct"],"movement_m":w["movement_m"],
                       "motion_state":"moving between zones" if w["movement_m"] >= 2 else "stationary",
                       "sos":False}
                if w["id"] == "WORKER-07":
                    rec["distance_to_press_m"] = round(worker_distance, 2)
                people.append(rec)
            person = next(r for r in people if r["id"] == "WORKER-07")
            asset = {"id":"ASSET-17","name":"Tooling Cart 17","zone":"LINE-A","tracker_status":"visible","linked_machine":"PRESS-01"}
            environment = {"ambient_temperature_c":round(ambient,1),"humidity_pct":round(humidity,1),"air_quality_index":round(aqi,0),"noise_db":round(cell_noise,1)}
            gateway = {"id":"EDGE-01","name":"ciraXai Edge Intelligence Node","status":"disconnected" if not d.gateway_up else "connected","last_seen":ts,"mode":"simulated"}

            by_metric = {}
            for smp in samples:
                by_metric.setdefault(smp["sensor_id"], {})[smp["metric"]] = smp["value"]
            telemetry = [
                self._record("SENSOR-VIB-01","PRESS-01",ts,{"vibration_mm_s":machine_press["vibration_mm_s"],"temperature_c":machine_press["temperature_c"],"current_a":machine_press["current_a"]}),
                self._record("SENSOR-PUMP-02","PUMP-204",ts,{"vibration_mm_s":machine_pump["vibration_mm_s"],"temperature_c":machine_pump["temperature_c"],"current_a":machine_pump["current_a"]}),
                self._record("WORK-TAG-07","WORKER-07",ts,{"zone":person["zone"],"distance_to_press_m":person["distance_to_press_m"],"motion_state":person["motion_state"],"sos":person["sos"]}),
                self._record("ASSET-TAG-17","ASSET-17",ts,{"zone":asset["zone"],"location_status":asset["tracker_status"]}),
                self._record("ENV-01","SITE-ALPHA",ts,environment),
                self._record("SENSOR-CONV-03","CONVEYOR-01",ts,{"vibration_mm_s":machine_conveyor["vibration_mm_s"],"current_a":machine_conveyor["current_a"],"temperature_c":machine_conveyor["temperature_c"],"speed_mps":machine_conveyor["speed_mps"]}),
                self._record("SENSOR-COMP-04","COMPRESSOR-01",ts,{"pressure_bar":machine_compressor["pressure_bar"],"temperature_c":machine_compressor["temperature_c"],"current_a":machine_compressor["current_a"]}),
                self._record("NOISE-01","SITE-ALPHA",ts,{"noise_db":environment["noise_db"]}),
            ]
            # every person on site reports through their own device; the press-cell tag is already
            # recorded for its distance reading, so its other readings join that row
            for device, entity, values in self.people_model.readings(t):
                row = next((r for r in telemetry if r["source_id"] == device), None)
                if row:
                    row["measurements"].update(values)
                else:
                    telemetry.append(self._record(device, entity, ts, values))
            self._latest = {
                "snapshot_id": f"SNAP-{t:06d}", "timestamp":ts,"tick":t,"scenario":scenario,
                "mode":"SYNTHETIC SIMULATION","simulation_only":True,
                "site":{"id":"SITE-ALPHA","name":"Alpha Manufacturing Facility","status":"operational"},
                "gateway":gateway,"machines":[machine_press,machine_pump,machine_conveyor,machine_compressor],
                "people":people,"assets":[asset],
                "workforce":workforce,"zones":zones,"roster":roster,
                "environment":environment,"telemetry":telemetry,"alerts":[],"history":list(self.history),
                "freshness":self.signals.freshness(self._scenario_t),
                "events":list(self.events),"actions":list(self.actions),
            }
            defect = self._defect()
            if defect:
                known = self._known_entities()
                self._latest["quality"] = validate(inject(telemetry, defect, seed=self.seed), known,
                                                   now=self._quality_clock())
            else:
                self._latest["quality"] = validate(telemetry, self._known_entities(), now=self._quality_clock())
            alerts = self._derive_alerts(self._latest)
            self._latest["alerts"] = alerts
            self._emit_transition_events(alerts, ts)
            self.history.append({"timestamp":ts,"tick":t,"press_vibration_mm_s":machine_press["vibration_mm_s"],"press_temperature_c":machine_press["temperature_c"],"press_current_a":machine_press["current_a"],"worker_distance_m":person["distance_to_press_m"],"ambient_temperature_c":environment["ambient_temperature_c"],"conveyor_vibration_mm_s":machine_conveyor["vibration_mm_s"],"compressor_pressure_bar":machine_compressor["pressure_bar"],"noise_db":environment["noise_db"],"scenario":scenario})
            self._latest["history"] = list(self.history)
            self._latest["events"] = list(self.events)
            self._latest["actions"] = list(self.actions)
            self._latest["summary"] = {"connected_sources":0 if not d.gateway_up else len(telemetry),"monitored_entities":len(self._site_model["entities"])+1,"active_assets":sum(1 for entity in self._site_model["entities"] if entity.get("type") == "asset"),"open_alerts":len(alerts),"agent_status":"LOCAL TOOL AGENT READY"}
            return self.snapshot_unlocked()

    @staticmethod
    def _record(source_id: str, entity_id: str, ts: str, measurements: dict) -> dict:
        return {"event_id":f"TEL-{uuid.uuid4().hex[:10].upper()}","source_id":source_id,"entity_id":entity_id,"timestamp":ts,"measurements":measurements,"simulation_only":True}

    def _derive_alerts(self, state: dict) -> list[dict]:
        p = state["machines"][0]; env = state["environment"]
        w = next(x for x in state["people"] if x["id"] == "WORKER-07")
        limits = self._site_model["demonstration_thresholds"]
        alerts = []
        if p["vibration_mm_s"] > limits["PRESS-01"]["vibration_mm_s"] and p["temperature_c"] > limits["PRESS-01"]["temperature_c"]:
            alerts.append(self._event("mechanical_condition_review","high","Combined machine-condition threshold event","PRESS-01","SENSOR-VIB-01",state,[
                {"source_id":"SENSOR-VIB-01","entity_id":"PRESS-01","metric":"vibration_mm_s","value":p["vibration_mm_s"],"unit":"mm/s","threshold":limits["PRESS-01"]["vibration_mm_s"]},
                {"source_id":"SENSOR-VIB-01","entity_id":"PRESS-01","metric":"temperature_c","value":p["temperature_c"],"unit":"°C","threshold":limits["PRESS-01"]["temperature_c"]}],
                ["SENSOR-VIB-01 monitors PRESS-01","PRESS-01 belongs to LINE-A","ASSET-17 supports PRESS-01"]))
        if w["distance_to_press_m"] < limits["WORK-TAG-07"]["distance_to_press_m"] and p["status"] == "running":
            alerts.append(self._event("worker_proximity_review","high","Worker proximity to an operating machine","WORKER-07","WORK-TAG-07",state,[
                {"source_id":"WORK-TAG-07","entity_id":"WORKER-07","metric":"distance_to_press_m","value":w["distance_to_press_m"],"unit":"m","threshold":limits["WORK-TAG-07"]["distance_to_press_m"]},
                {"source_id":"PRESS-01","entity_id":"PRESS-01","metric":"status","value":p["status"],"unit":"state","threshold":"not_running"}],
                ["WORK-TAG-07 reports context for WORKER-07","WORKER-07 assigned to LINE-A","LINE-A contains PRESS-01"]))
        if env["ambient_temperature_c"] > limits["ENV-01"]["ambient_temperature_c"]:
            alerts.append(self._event("environmental_stress_review","medium","Ambient temperature above demo review threshold","SITE-ALPHA","ENV-01",state,[
                {"source_id":"ENV-01","entity_id":"SITE-ALPHA","metric":"ambient_temperature_c","value":env["ambient_temperature_c"],"unit":"°C","threshold":limits["ENV-01"]["ambient_temperature_c"]}],
                ["ENV-01 monitors SITE-ALPHA"]))
        if state["gateway"]["status"] == "disconnected":
            alerts.append(self._event("data_source_connectivity_review","medium","Simulated edge gateway disconnected","EDGE-01","EDGE-01",state,[
                {"source_id":"EDGE-01","entity_id":"EDGE-01","metric":"status","value":"disconnected","unit":"state","threshold":"connected"}],[]))
        return alerts

    def _event(self, key: str, severity: str, title: str, entity_id: str, source_id: str, state: dict, measurements: list, relationships: list) -> dict:
        ts = state["timestamp"]
        over = []
        for m in measurements:
            if isinstance(m.get("value"),(int,float)) and isinstance(m.get("threshold"),(int,float)):
                over.append(f"{m['metric']}={m['value']} {m['unit']} crossed demo threshold {m['threshold']} {m['unit']}")
            else:
                over.append(f"{m['metric']}={m['value']} (expected {m['threshold']})")
        return {
            "event_id":f"EVT-{uuid.uuid4().hex[:10].upper()}","event_key":key,"source_id":source_id,
            "entity_id":entity_id,"timestamp":ts,"measurements":measurements,"relationships_used":relationships,
            "evidence":over,"severity":severity,
            "confidence_basis":"Rule-based evidence only: the listed synthetic measurements crossed declared demonstration thresholds. This is not a calibrated probability.",
            "simulation_only":True,"title":title,
        }

    def _emit_transition_events(self, alerts: list[dict], ts: str) -> None:
        current = {a["event_key"] for a in alerts}
        for a in alerts:
            if a["event_key"] not in self._active_alert_keys:
                self.events.appendleft(a)
        self._active_alert_keys = current

    def set_scenario(self, scenario: str, ramp_seconds: float | None = None) -> dict:
        with self.lock:
            scenario = self.SCENARIO_ALIASES.get(scenario, scenario)
            if scenario not in self.SCENARIOS:
                raise ValueError(f"Unsupported scenario. Choose one of: {', '.join(sorted(self.SCENARIOS))}")
            self.scenario = scenario
            self._scenario_t = 0.0
            self.ramp_seconds = float(ramp_seconds if ramp_seconds is not None else self.ramp_seconds)
            if self.ramp_seconds <= 0:
                # fast-forward the plant to the scenario's steady condition so a selected scenario is
                # immediately coherent; the live ticks then carry real drift, lag and noise
                d = self._drivers(steady=True)
                for _ in range(900):
                    self.signals.step(self._scenario_t, 1.0, d)
                    self._scenario_t += 1.0
            self.tick()
            return {"ok": True, "scenario": self.scenario,
                    "message": "Scenario updated. All resulting values are synthetic.",
                    "ramp_seconds": self.ramp_seconds, "simulation_only": True}

    def _defect(self) -> str | None:
        return self.scenario[len("quality_"):] if self.scenario.startswith("quality_") else None

    def _base_scenario(self) -> str:
        return "normal" if self._defect() else self.scenario

    def _drivers(self, steady: bool = False) -> Drivers:
        wear = 1.0 if steady else (
            wear_ramp(self._scenario_t, start=0.0, ramp_s=self.ramp_seconds)
            if self.ramp_seconds > 0 else 1.0)
        base = self._base_scenario()
        fault = base in {"machine_condition_anomaly", "combined_multi_signal"}
        return Drivers(
            load=0.62,
            wear=wear if fault else 0.0,
            ambient=40.2 if base in {"environmental_stress", "combined_multi_signal"} else 27.0,
            worker_near=base in {"worker_proximity_event", "combined_multi_signal"},
            gateway_up=base != "edge_disconnect",
        )

    def reset(self) -> dict:
        """One-click reset: back to a clean, normal, freshly seeded plant."""
        with self.lock:
            self.history.clear()
            self.events.clear()
            self.actions.clear()
            self.traces.clear()
            self._active_alert_keys = set()
            self.signals = SignalModel(seed=self.seed)
            self.scenario = "normal"
            self.ramp_seconds = 0.0
            self._scenario_t = 0.0
            self.tick_no = 0
            self.tick()
            return {"ok": True, "scenario": "normal", "reset": True, "simulation_only": True}

    def snapshot_unlocked(self) -> dict:
        state = dict(self._latest)
        state["history"] = list(self.history)
        state["events"] = list(self.events)
        state["actions"] = list(self.actions)
        return state

    def snapshot(self) -> dict:
        with self.lock:
            return self.snapshot_unlocked()

    def site_model(self) -> dict:
        return self._site_model

    def get_entity(self, entity_id: str) -> dict | None:
        if entity_id == self._site_model["site"]["id"]:
            return self._site_model["site"]
        return next((e for e in self._site_model["entities"] if e["id"] == entity_id), None)

    def get_relationships(self, entity_id: str | None = None) -> list[list[str]]:
        rels = self._site_model["relationships"]
        if not entity_id:
            return rels
        return [r for r in rels if r[0] == entity_id or r[2] == entity_id]

    def get_history(self, entity_id: str = "PRESS-01", limit: int = 30) -> list[dict]:
        limit = max(1,min(int(limit),180))
        return list(self.history)[-limit:]

    def add_action(self, action: dict) -> dict:
        with self.lock:
            self.actions.insert(0,action)
            self.actions = self.actions[:30]
            self._latest["actions"] = list(self.actions)
            return action

    def _quality_clock(self):
        """The clock the age checks measure against: the simulation's own timestamp."""
        from datetime import datetime
        try:
            return datetime.fromisoformat(str(self._latest.get("timestamp", "")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return None

    def attach_evidence(self, action_id: str, evidence: list, snapshot_id: str | None) -> dict | None:
        """Pin the evidence a person is shown to the draft, so the approval digest covers it."""
        with self.lock:
            for item in self.actions:
                if item["id"] == action_id:
                    item["evidence"] = list(evidence or [])
                    item["snapshot_id"] = snapshot_id
                    self._latest["actions"] = list(self.actions)
                    return item
        return None

    def update_action(self, action_id: str, decision: str, actor: str = "DEMO-REVIEWER") -> dict:
        if decision not in {"approved_demo_only","rejected_demo_only"}:
            return {"ok":False,"message":"Unsupported decision."}
        with self.lock:
            for item in self.actions:
                if item["id"] == action_id:
                    if item["status"] != "awaiting_human_approval":
                        return {"ok":False,"message":"Action is no longer pending."}
                    item["status"] = decision
                    item["reviewed_at"] = self._iso()
                    item["reviewed_by"] = actor
                    item["decision_scope"] = "simulation_only"
                    audit = {"audit_id":f"AUD-{uuid.uuid4().hex[:10].upper()}","timestamp":item["reviewed_at"],"action_id":action_id,"decision":decision,"actor":actor,"simulation_only":True}
                    self.events.appendleft({"event_id":audit["audit_id"],"timestamp":audit["timestamp"],"severity":"info","title":f"Demo action {decision.replace('_demo_only','').replace('_',' ')}: {item['title']}","event_key":"workflow_review","simulation_only":True})
                    return {"ok":True,"action":item,"audit":audit,"message":"Recorded in simulation only. No external system was contacted."}
        return {"ok":False,"message":"Action not found."}

    def add_trace(self, trace: dict) -> dict:
        with self.lock:
            self.traces.appendleft(trace)
            return trace

    def get_traces(self) -> list[dict]:
        with self.lock:
            return list(self.traces)
