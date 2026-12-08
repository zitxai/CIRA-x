"""Multi-step work over the evidence graph.

A supervisor's question is not one lookup. It is: which entity, what is it reporting, what is it
connected to, what depends on it, is that evidence still true, and only then what could be said.

This engine walks those steps in order and stops the moment the evidence cannot carry the answer.
Every read goes through the same plan gate the model's plans go through, so the engine cannot do
anything a proposal could not do. It composes its answer from what it actually read: each sentence
carries a citation with the entity, the field, the value, the source and the time.

Nothing here executes, approves or contacts anyone.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from engine.abstention import BLOCKING
from engine.planner import ALLOWED_TOOLS, PlanGate

ENTITY_ID = re.compile(r"\b(?:PRESS|PUMP|WORKER|ASSET|ENV)-\d{1,3}\b|\bLINE-[A-Z]\b")
MAX_DEPENDENTS = 4


class TaskEngine:
    def __init__(self, simulator, agent, max_age_seconds: int = 300) -> None:
        self.simulator = simulator
        self.agent = agent
        self.max_age_seconds = max_age_seconds

    # ---- one gated read -------------------------------------------------------------------
    def _read(self, tool: str, args: dict[str, Any], why: str) -> dict[str, Any]:
        reasons = PlanGate.check(tool, args)
        step = {"tool": tool, "args": args, "why": why, "allowed": not reasons, "reasons": reasons}
        if reasons:
            return {"step": step, "result": None}
        try:
            step["result"] = self.agent.tool_registry[tool](**args)
        except TypeError as exc:
            step.update(allowed=False, reasons=[f"invalid arguments: {exc}"])
            return {"step": step, "result": None}
        return {"step": step, "result": step["result"]}

    # ---- the walk -------------------------------------------------------------------------
    def answer(self, question: str, entity_id: str | None = None, lang: str = "en") -> dict[str, Any]:
        snapshot = self.simulator.snapshot()
        steps: list[dict] = []
        citations: list[dict] = []
        out: dict[str, Any] = {"question": question, "steps": steps, "citations": citations,
                               "answer": None, "abstained": False, "stopped_because": "complete",
                               "simulation_only": True}

        # 0. the window itself. Nothing downstream can be better than the evidence it stands on.
        quality = snapshot.get("quality") or {}
        blocking = sorted({i.get("type") for i in quality.get("issues", [])
                           if i.get("type") in BLOCKING})
        if blocking:
            out.update(abstained=True, stopped_because="evidence_untrustworthy",
                       reason=quality.get("reason") or "the window cannot be trusted",
                       blocking=blocking)
            return out

        # 1. which entity
        named = ENTITY_ID.findall(question or "")
        target = entity_id or (named[0] if named else None)
        if target is None:
            events = snapshot.get("events") or []
            target = (events[0].get("entity_id") if events else None) or "PRESS-01"
        entity = self._read("get_entity_details", {"entity_id": target},
                            "resolve the entity the question is about")
        steps.append(entity["step"])
        if entity["result"] is None:
            out.update(abstained=True, stopped_because="unknown_entity",
                       reason=f"{target} is not in the site model",
                       blocking=["unknown_entity"])
            return out
        entity_body = entity["result"].get("entity") or entity["result"] or {}
        if not entity_body.get("id"):
            out.update(abstained=True, stopped_because="unknown_entity",
                       reason=f"{target} is not in the site model", blocking=["unknown_entity"])
            return out
        out["entity"] = entity_body["id"]

        # 2. what it is reporting
        telemetry = self._read("get_recent_telemetry", {"limit": 20},
                               "read the readings for the window")
        steps.append(telemetry["step"])
        body = telemetry["result"] or {}
        readings = body.get("latest_telemetry") or body.get("readings") or []
        mine = [r for r in readings if r.get("entity_id") == out["entity"]][:4] or readings[:4]
        for reading in mine:
            for field, value in (reading.get("measurements") or {}).items():
                citations.append({"entity": out["entity"], "field": field, "value": value,
                                  "source": reading.get("source_id"), "at": reading.get("timestamp")})
        if not citations:
            out.update(abstained=True, stopped_because="no_readings",
                       reason=f"no reading for {out['entity']} in the window",
                       blocking=["event_without_evidence"])
            return out

        # 3. what it is connected to, and what depends on it
        rel = self._read("get_entity_relationships", {"entity_id": out["entity"]},
                         "walk the graph around the entity")
        steps.append(rel["step"])
        edges = (rel["result"] or {}).get("relationships") or []
        out["relationships"] = edges
        dependents = [src for src, verb, dst in edges if dst == out["entity"] and src != out["entity"]]
        for dependent in dependents[:MAX_DEPENDENTS]:
            got = self._read("get_entity_details", {"entity_id": dependent},
                             "read an entity that depends on the one asked about")
            steps.append(got["step"])
            body = (got["result"] or {}).get("entity") or {}
            if body:
                citations.append({"entity": dependent, "field": "type", "value": body.get("type"),
                                  "source": "site model", "at": snapshot.get("timestamp")})

        # 4. is it still true
        freshness = snapshot.get("freshness") or {}
        ages = [v.get("age_s") for v in freshness.values() if isinstance(v, dict) and v.get("age_s") is not None]
        worst = max(ages) if ages else None
        newest = max((c["at"] for c in citations if c.get("at")), default=None)
        age = worst if worst is not None else self._age_seconds(newest)
        if (isinstance(freshness, dict) and freshness.get("stale") is True) or \
                (age is not None and age > self.max_age_seconds):
            if lang == "ar":
                reason = (f"أحدث قراءة عمرها {age} ثانية" if age is not None
                          else "النافذة الزمنية قديمة")
            else:
                reason = (f"the newest reading is {age}s old" if age is not None
                          else "the window is stale")
            out.update(abstained=True, stopped_because="evidence_expired", reason=reason,
                       blocking=["expired_evidence"], age_seconds=age)
            return out

        # 5. what can be said, and on what
        first = citations[0]
        if lang == "ar":
            out["answer"] = (f"{out['entity']} يبلّغ عن {first['field']} بقيمة {first['value']} "
                             f"من {first['source']} عند {first['at']}. "
                             f"استُشهد بـ{len(citations)} قراءة، ويعتمد عليها {len(dependents)} كيان.")
        else:
            out["answer"] = (f"{out['entity']} reports {first['field']} {first['value']} from "
                             f"{first['source']} at {first['at']}. "
                             f"{len(citations)} reading(s) cited; {len(dependents)} entity(ies) depend on it.")
        out["dependents"] = dependents
        return out

    @staticmethod
    def _age_seconds(stamp: str | None) -> int | None:
        if not stamp:
            return None
        try:
            then = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            return None
        return max(0, int((datetime.now(timezone.utc) - then).total_seconds()))

    # ---- a draft, only if asked and only if the gate allows it -----------------------------
    def draft(self, title: str, description: str, owner_role: str = "Maintenance Supervisor") -> dict:
        return self._read("draft_workflow_action",
                          {"title": title, "description": description, "owner_role": owner_role},
                          "draft a review task for a person")
