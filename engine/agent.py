from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from engine import workforce
from engine.lang import detect
from engine.evidence import parse_evidence


class CiraXaiAgent:
    """Bounded local tool-agent runtime. All tools are read-only or draft-only."""

    def __init__(self, simulator):
        self.simulator = simulator
        self.tool_registry = {
            "get_environment_state": self.tool_get_environment_state,
            "get_entity_details": self.tool_get_entity_details,
            "get_entity_relationships": self.tool_get_entity_relationships,
            "get_recent_telemetry": self.tool_get_recent_telemetry,
            "get_active_events": self.tool_get_active_events,
            "get_workforce_state": self.tool_get_workforce_state,
            "draft_workflow_action": self.tool_draft_workflow_action,
        }

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

    def tool_get_environment_state(self) -> dict:
        s = self.simulator.snapshot()
        return {k:s.get(k) for k in ["snapshot_id","timestamp","scenario","site","gateway","machines","people","assets","environment","alerts"]}

    def tool_get_entity_details(self, entity_id: str) -> dict:
        item = self.simulator.get_entity(entity_id)
        return {"found":bool(item),"entity":item}

    def tool_get_entity_relationships(self, entity_id: str = "") -> dict:
        return {"relationships":self.simulator.get_relationships(entity_id or None)}

    def tool_get_recent_telemetry(self, limit: int = 15) -> dict:
        s = self.simulator.snapshot()
        return {"snapshot_id":s.get("snapshot_id"),"history":s.get("history",[])[-max(1,min(int(limit),60)):],"latest_telemetry":s.get("telemetry",[])}

    def tool_get_workforce_state(self) -> dict:
        """The people view: the roster, the zones, each person's tag row, and the machines they are near."""
        s = self.simulator.snapshot()
        people = s.get("workforce", [])
        devices = {p["device"] for p in people}
        return {"snapshot_id": s.get("snapshot_id"), "timestamp": s.get("timestamp"),
                "workforce": people, "zones": s.get("zones", []), "roster": s.get("roster", {}),
                "machines": s.get("machines", []), "alerts": s.get("alerts", []),
                "quality": s.get("quality") or {},
                "telemetry": [r for r in s.get("telemetry", []) if r.get("source_id") in devices]}

    def tool_get_active_events(self) -> dict:
        return {"alerts":self.simulator.snapshot().get("alerts",[])}

    def tool_draft_workflow_action(self, title: str, description: str, owner_role: str = "Operations Supervisor") -> dict:
        item = {"id":f"ACT-{uuid.uuid4().hex[:10].upper()}","title":title[:160],"description":description[:1200],"owner_role":owner_role[:100],"status":"awaiting_human_approval","created_at":self._now(),"scope":"simulation_only","side_effects_executed":False}
        return self.simulator.add_action(item)

    def analyze(self, state: dict | None = None) -> dict:
        state = state or self.simulator.snapshot()
        alerts = state.get("alerts",[])
        evidence = []
        recommendations = []
        rules = []
        relationships_used = []
        priority = "low"
        if not alerts:
            rules = ["MECH-TEMP-VIB-COMBINATION","WORKER-MACHINE-PROXIMITY","ENV-AMBIENT-TEMP","EDGE-CONNECTIVITY"]
            summary = "Nothing on this simulated site is above its demonstration thresholds right now. No intervention is proposed."
        else:
            priority = "high" if any(a.get("severity")=="high" for a in alerts) else "medium"
            for event in alerts:
                evidence.extend(event.get("evidence",[]))
                relationships_used.extend(event.get("relationships_used",[]))
                rules.append(event.get("event_key","UNKNOWN-RULE"))
            if any(a.get("event_key")=="mechanical_condition_review" for a in alerts):
                recommendations += ["Have the maintenance supervisor review PRESS-01 condition readings and compare them with approved OEM/site limits.","Draft a maintenance inspection work item containing the sensor IDs, readings, timestamps and linked production line."]
            if any(a.get("event_key")=="worker_proximity_review" for a in alerts):
                recommendations += ["Ask the shift supervisor to verify the site exclusion-zone procedure for WORKER-07 and PRESS-01.","Do not issue a stop command; any operational change must be decided by authorized site personnel."]
            if any(a.get("event_key")=="environmental_stress_review" for a in alerts):
                recommendations += ["Ask the responsible site role to verify the environmental reading against calibrated instruments and site procedure."]
            if any(a.get("event_key")=="data_source_connectivity_review" for a in alerts):
                recommendations += ["Check the simulated gateway's last-seen state and verify upstream data availability before relying on absent readings."]
            names = {m.get("id"): m.get("name") for m in state.get("machines", [])}
            names.update({x.get("id"): x.get("name") for x in state.get("people", [])})
            names.update({x.get("id"): x.get("name") for x in state.get("assets", [])})
            plain = []
            for event in alerts:
                who = names.get(event.get("entity_id")) or event.get("entity_id")
                plain.append(f"{who}: {str(event.get('title','')).lower()}, reported by {event.get('source_id')}.")
            summary = " ".join(plain)
        report = {
            "analysis_id":f"ANL-{uuid.uuid4().hex[:10].upper()}","snapshot_id":state.get("snapshot_id"),
            "agent":"ciraXai Context & Operations Agent","mode":"LOCAL TOOL-DRIVEN DEMO AGENT",
            "priority":priority,"summary":summary,"rules_evaluated":rules,
            "evidence":evidence,"evidence_detail":parse_evidence(evidence),"event_refs":[a.get("event_id") for a in alerts],
            "evidence_entities":sorted({a.get("entity_id") for a in alerts if a.get("evidence") and a.get("entity_id")}),
            "relationships_used":list(dict.fromkeys(relationships_used)),"recommendations":recommendations,
            "proposed_action":None,
            "confidence_basis":"Qualitative evidence basis only. Rule matches are deterministic checks over synthetic measurements and declared demonstration thresholds; no calibrated probability or predictive accuracy is claimed.",
            "guardrail":"Nothing here can start, stop or change a machine. Anything proposed is a draft until a named person approves it.",
            "data_mode":"synthetic_simulation","simulation_only":True,
            "disclaimer":"This is a research prototype. Thresholds are illustrative, not site-approved. No predictive accuracy, safety certification or real-world impact is claimed."
        }
        # Draft only; no external effect. Avoid duplicating an equivalent pending action.
        if any(a.get("event_key")=="mechanical_condition_review" for a in alerts):
            report["proposed_action"] = self._draft_if_new("Review machine condition — PRESS-01","Proposed inspection task based on synthetic vibration, temperature and current readings.","Maintenance Supervisor")
        elif any(a.get("event_key")=="worker_proximity_review" for a in alerts):
            report["proposed_action"] = self._draft_if_new("Review worker proximity event — WORKER-07","Proposed supervisor review based on synthetic wearable distance and machine-running state.","Shift Supervisor")
        elif any(a.get("event_key")=="environmental_stress_review" for a in alerts):
            report["proposed_action"] = self._draft_if_new("Verify environmental condition — SITE-ALPHA","Proposed verification task based on a synthetic ambient temperature reading.","EHS Supervisor")
        elif any(a.get("event_key")=="data_source_connectivity_review" for a in alerts):
            report["proposed_action"] = self._draft_if_new("Check edge data connectivity — EDGE-01","Proposed technical review of simulated gateway connectivity.","OT / IT Support")
        if report["proposed_action"]:
            pinned = self.simulator.attach_evidence(report["proposed_action"].get("id"), evidence,
                                                    state.get("snapshot_id"))
            if pinned:
                report["proposed_action"] = pinned
        trace = {"trace_id":f"TRC-{uuid.uuid4().hex[:10].upper()}","timestamp":self._now(),"analysis_id":report["analysis_id"],"snapshot_id":report["snapshot_id"],"tools_available":list(self.tool_registry.keys()),"rules_evaluated":rules,"evidence_selected":evidence,"event_refs":report["event_refs"],"recommendation_count":len(recommendations),"action_draft_id":(report["proposed_action"] or {}).get("id"),"approval_outcome":"pending_or_not_required","simulation_only":True}
        self.simulator.add_trace(trace)
        report["trace_id"] = trace["trace_id"]
        return report

    def _draft_if_new(self, title: str, description: str, owner: str) -> dict:
        s = self.simulator.snapshot()
        existing = next((x for x in s.get("actions",[]) if x.get("title")==title and x.get("status")=="awaiting_human_approval"),None)
        if existing:
            return existing
        return self.tool_draft_workflow_action(title,description,owner)

    ENTITY_ALIASES = {
        "PRESS-01": ("press", "مكبس", "المكبس"),
        "PUMP-204": ("pump", "مضخة", "المضخة"),
        "WORKER-07": ("worker", "operator", "عامل", "العامل", "موظف"),
        "ENV-01": ("ambient", "environment", "بيئة", "البيئة"),
        "ASSET-17": ("asset", "line", "خط", "الخط"),
        "EDGE-01": ("gateway", "edge", "بوابة", "الاتصال"),
    }

    def resolve_entities(self, question: str, state: dict) -> list[str]:
        """Which entities is this question about? Explicit IDs first, then the words people use."""
        q = question.lower()
        found: list[str] = []
        for collection in ("machines", "people", "assets"):
            for item in state.get(collection, []):
                if str(item.get("id", "")).lower() in q and item["id"] not in found:
                    found.append(item["id"])
        for entity_id, words in self.ENTITY_ALIASES.items():
            if entity_id not in found and any(word in q for word in words):
                found.append(entity_id)
        return found

    def answer(self, question: str, state: dict | None = None, language: str = "") -> dict:
        s = state or self.simulator.snapshot()
        people_view = self.tool_get_workforce_state()
        resolved = language if str(language) in ("ar", "en") else detect(question)
        people_answer = workforce.answer(question, people_view, resolved)
        if people_answer:
            trace = {"trace_id": f"TRC-{uuid.uuid4().hex[:10].upper()}", "timestamp": self._now(),
                     "snapshot_id": people_view.get("snapshot_id"), "intent": people_answer["intent"],
                     "tools_available": list(self.tool_registry.keys()),
                     "tools_used": ["get_workforce_state"],
                     "evidence_selected": people_answer["evidence"],
                     "recommendation_count": 0, "action_draft_id": None,
                     "approval_outcome": "pending_or_not_required", "simulation_only": True}
            self.simulator.add_trace(trace)
            people_answer["trace_id"] = trace["trace_id"]
            people_answer["snapshot_id"] = people_view.get("snapshot_id")
            people_answer["tool_calls"] = [{"tool": "get_workforce_state",
                                            "result": {"workforce": len(people_view["workforce"]),
                                                       "zones": people_view["zones"],
                                                       "roster": people_view["roster"]}}]
            people_answer["quality_issues"] = (people_view.get("quality") or {}).get("issues", [])
            people_answer["evidence_detail"] = []
            return people_answer
        calls = []
        entities = self.resolve_entities(question, s)
        for entity_id in entities:
            calls.append({"tool": "get_entity_details", "result": self.tool_get_entity_details(entity_id)})
            calls.append({"tool": "get_entity_relationships",
                          "result": self.tool_get_entity_relationships(entity_id)})
        report = self.analyze(s)
        evidence = report["evidence"]
        quality = s.get("quality") or {}
        unknowns = []
        for issue in quality.get("issues", []):
            unknowns.append(f"{issue['type']}: {issue.get('detail', '')}")
        if (s.get("gateway") or {}).get("status") not in (None, "connected"):
            unknowns.append(f"the gateway reports {s['gateway'].get('status')}: absent readings are not evidence of calm")
        if not evidence:
            unknowns.append("no demonstration-threshold event is visible in this window")
        cited = set(report.get("evidence_entities") or [])
        missing = [e for e in entities if e not in cited]
        if missing:
            unknowns.append("no reading for " + ", ".join(missing) + " is cited in the current evidence")

        lines = [report["summary"]]
        for entity_id in entities:
            detail = self.tool_get_entity_details(entity_id)
            entity = detail.get("entity") or {}
            if entity:
                shown = ", ".join(f"{k}={v}" for k, v in entity.items()
                                  if isinstance(v, (int, float, str)) and k not in {"id", "name"})
                lines.append(f"{entity_id}: {shown}")
        if evidence:
            lines.append("Evidence:")
            lines.extend("- " + item for item in evidence)
        if report["recommendations"]:
            lines.append("Recommended review:")
            lines.extend("- " + item for item in report["recommendations"])
        if unknowns:
            lines.append("What I do not know:")
            lines.extend("- " + item for item in unknowns)
        lines.append(report["guardrail"])

        return {"answer": "\n".join(lines), "mode": "LOCAL TOOL-DRIVEN DEMO AGENT",
                "evidence": evidence, "evidence_detail": report.get("evidence_detail", []),
                "entities": entities, "unknowns": unknowns,
                "quality_issues": quality.get("issues", []),
                "tool_calls": calls, "trace_id": report["trace_id"],
                "snapshot_id": report.get("snapshot_id"),
                "guardrail": report["guardrail"], "simulation_only": True}
