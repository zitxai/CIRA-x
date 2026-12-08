"""The brain: the one path from a surface to the evidence graph, the validator and the record.

Every surface that answers a question enters here, and the same sequence runs inside: scope, resolve,
gather, plan, validate, answer or abstain, record. The pieces already existed; this class is the
single door in front of them, so a surface cannot reach the graph or the incident store around it.

The validator is inside the sequence, not beside it: the task engine runs the abstention guard on
every answer it produces, and the brain records what came back, abstention included.

    result = BRAIN.answer("What is happening at the press?", surface="task")

`surface` names the door the question came through, so the record says which one it was.

Three doors exist, and each one closes the same way:

- `answer` runs the multi-step task engine, for the surface that asks a question in the console.
- `chat` runs the single-turn agent, then the abstention guard, then the language pass, then the
  unsafe-report check, and records the result, so the chat surface cannot answer unguarded.
- `analyze` returns the validator-checked reading of the current snapshot. It asks no question and
  writes no incident: the record belongs to the questions asked of that snapshot.
- `tool` runs one read-only tool, with the plan gate and the operator-session check inside the door
  rather than in the route, so a tool call cannot reach a tool around the gate.
"""
from __future__ import annotations

import time
from typing import Any

from engine.abstention import guard, guard_answer
from engine.audit import action_digest
from engine import history
from engine.i18n import UNSAFE, draft_text, localize_analysis, localize_answer
from engine.incidents import IncidentStore
from engine.lang import detect
from engine.planner import PlanGate, unsafe_answer
from engine.scope import in_scope, refusal
from engine.task_engine import TaskEngine
from engine.value import METER


class Brain:
    # The five question groups the people layer answers, asked once on this host so the two measured
    # numbers exist from the first page load instead of reading zero until someone happens to ask.
    SELF_CHECK = (
        "Where are the workers, and how many are in each zone?",
        "What are they doing right now?",
        "Machine status: which are running, the vibration readings, where is the danger?",
        "Who is on shift now, who is missing, where have people moved?",
        "What is the physical state of the worker on the press cell, and what is the device reading?",
    )

    def __init__(self, tasks: TaskEngine, incidents: IncidentStore, planner=None,
                 agent=None, audit=None) -> None:
        self.tasks = tasks
        self.incidents = incidents
        self.planner = planner
        self.agent = agent
        self.audit = audit
        self._self_checked = False

    def answer(self, question: str, *, surface: str, entity_id: str | None = None) -> dict[str, Any]:
        """Answer one question and record it. The only supported way in."""
        t0 = time.perf_counter()
        question = (question or "").strip()
        allowed, why = in_scope(question)
        if not allowed:
            result = {
                "question": question,
                "steps": [],
                "citations": [],
                "answer": refusal("en"),
                "abstained": True,
                "stopped_because": "out_of_scope",
                "refusal": why,
                "surface": surface,
                "simulation_only": True,
            }
        else:
            result = self.tasks.answer(question, entity_id, lang=detect(question))
            result["surface"] = surface
        incident = self.incidents.record(result, self.tasks.simulator.snapshot(),
                                         self.tasks.simulator.site_model())
        self._meter(result, t0, surface)
        return {"result": result, "incident": incident, "simulation_only": True}

    def chat(self, question: str, *, surface: str = "chat") -> dict[str, Any]:
        """Answer one turn of conversation, guarded, in the asker's language, and record it."""
        t0 = time.perf_counter()
        question = (question or "").strip()[:1200]
        language = detect(question)
        allowed, why = in_scope(question)
        if not allowed:
            # a refusal is an answer the plant may have to explain later, so both doors record it
            result = {"question": question, "answer": refusal(language), "mode": "out-of-scope",
                      "language": language, "evidence": [], "guardrail": why, "trace_id": "",
                      "abstained": True, "stopped_because": "out_of_scope",
                      "surface": surface, "simulation_only": True}
            incident = self.incidents.record(result, self.tasks.simulator.snapshot(),
                                             self.tasks.simulator.site_model())
            result["incident_id"] = incident.get("id")
            self._meter(result, t0, surface)
            return {"result": result, "incident": incident, "simulation_only": True}
        if self.agent is None:
            raise RuntimeError("the brain has no agent wired; chat() cannot run")
        snapshot = self.tasks.simulator.snapshot()
        if history.matches(question):
            # a question about the past is answered from the record written at the time, not from the
            # plant as it stands now
            result = history.answer(question, self.incidents.query(), language=language)
            result["question"] = question
            result["surface"] = surface
            incident = self.incidents.record(result, snapshot, self.tasks.simulator.site_model())
            result["incident_id"] = incident.get("id")
            self._meter(result, t0, surface)
            return {"result": result, "incident": incident, "simulation_only": True}
        raw = self.agent.answer(question, language=language)
        # an answer that already refuses in this state says more than the generic guard: it names both
        # numbers and the rule, so it keeps its own text instead of being replaced by the one-liner
        explicit = raw.get("intent") in ("conflict", "risk", "next") and \
            bool((snapshot.get("quality") or {}).get("abstain"))
        result = localize_answer(raw if explicit else guard_answer(raw, snapshot.get("quality")), language)
        result["language"] = language
        result["question"] = question
        # an answer from the people layer carries its readings under its own key; the record keeps
        # them, so a question asked in the box has the same evidence behind it as one asked anywhere
        if not result.get("citations") and raw.get("citations"):
            result["citations"] = raw["citations"]
        refusals = unsafe_answer(str(result.get("answer", "")))
        if refusals:
            result["answer"] = UNSAFE.get(language, UNSAFE["en"]).format(reasons="; ".join(refusals))
            result["answer_refused"] = refusals
        result["surface"] = surface
        incident = self.incidents.record(result, snapshot, self.tasks.simulator.site_model())
        result["incident_id"] = incident.get("id")
        self._meter(result, t0, surface)
        return {"result": result, "incident": incident, "simulation_only": True}

    @staticmethod
    def _meter(result: dict[str, Any], t0: float, surface: str) -> None:
        """Record one answered question: how long it took, and whether the answer names evidence."""
        METER.record(surface=surface, language=str(result.get("language") or "en"),
                     elapsed_ms=(time.perf_counter() - t0) * 1000,
                     evidence_count=len(result.get("evidence") or []),
                     refused=bool(result.get("abstained") or result.get("answer_refused")
                                  or result.get("mode") == "out-of-scope"),
                     intent=result.get("intent"))

    def value(self) -> dict[str, Any]:
        """The two numbers, measured on this host. The five groups are asked once so they are real."""
        if not self._self_checked and self.agent is not None:
            self._self_checked = True
            for question in self.SELF_CHECK:
                try:
                    self.chat(question, surface="self-check")
                except Exception:  # a self-check must never stop the page from opening
                    continue
        return {**METER.summary(),
                "source": "measured on this host by the same chat path this page uses",
                "groups": list(self.SELF_CHECK), "simulation_only": True}

    def reason(self, question: str, *, surface: str, allow_model: bool = True) -> dict[str, Any]:
        """Answer through the planner, which is the model-facing path. Same door, different organ.

        The scope check runs here too, so a refusal reads the same whichever surface asked.
        """
        question = (question or "").strip()[:1200] or \
            "What is happening at the press, and what needs a human review?"
        language = detect(question)
        allowed, why = in_scope(question)
        if not allowed:
            return {"question": question, "mode": "out-of-scope", "model": None,
                    "language": language, "calls": [], "steps": [], "refused": 0,
                    "answer": refusal(language), "refusal": why, "surface": surface,
                    "simulation_only": True}
        if self.planner is None:
            raise RuntimeError("the brain has no planner wired; reason() cannot run")
        return self.planner.run(question, allow_model=allow_model)

    def analyze(self, *, surface: str = "analyze", language: str = "en") -> dict[str, Any]:
        """The reading of the current snapshot, through the same validator, for the console view.

        `language` is the reader's language. The draft keeps its stored English text, because that is
        the record an approval points at; the display copy travels beside it under `title_localized`
        and `description_localized`, from the same table the answers are translated from.
        """
        if self.agent is None:
            raise RuntimeError("the brain has no agent wired; analyze() cannot run")
        snapshot = self.tasks.simulator.snapshot()
        analysis = guard(self.agent.analyze(snapshot), snapshot.get("quality"))
        analysis = localize_analysis(analysis, language)
        analysis["surface"] = surface
        action = analysis.get("proposed_action")
        if isinstance(action, dict):
            shown = draft_text(str(action.get("title", "")), str(action.get("description", "")),
                               language)
            if shown:
                analysis["proposed_action"] = {**action,
                                               "title_localized": shown.get("title", ""),
                                               "description_localized": shown.get("description", "")}
        return analysis

    # ---- read: the console's read surfaces, through the same door ----------------------------
    # These answer no question and write nothing. They exist so the console cannot read the plant,
    # the audit chain or the record by holding its own reference to them: one door in, one door out.
    def state(self) -> dict[str, Any]:
        return self.tasks.simulator.snapshot()

    def site_model(self) -> dict[str, Any]:
        return self.tasks.simulator.site_model()

    def events(self) -> dict[str, Any]:
        snapshot = self.tasks.simulator.snapshot()
        return {"events": snapshot.get("events", []), "active_alerts": snapshot.get("alerts", [])}

    def traces(self) -> dict[str, Any]:
        return {"traces": self.tasks.simulator.get_traces()}

    def actions(self) -> dict[str, Any]:
        return {"actions": self.tasks.simulator.snapshot().get("actions", [])}

    def scenarios(self) -> dict[str, Any]:
        return {"scenarios": sorted(self.tasks.simulator.SCENARIOS),
                "current": self.tasks.simulator.snapshot().get("scenario"),
                "simulation_only": True}

    def metrics(self) -> dict[str, Any]:
        snapshot = self.tasks.simulator.snapshot()
        summary = snapshot.get("summary", {})
        return {"snapshot_id": snapshot.get("snapshot_id"), "tick": snapshot.get("tick"),
                "connected_sources": summary.get("connected_sources"),
                "monitored_entities": summary.get("monitored_entities"),
                "active_alerts": len(snapshot.get("alerts", [])),
                "history_samples": len(snapshot.get("history", [])),
                "agent_traces": len(self.tasks.simulator.get_traces()),
                "workflow_actions": len(snapshot.get("actions", [])),
                "mode": "synthetic_simulation"}

    def audit_state(self) -> dict[str, Any]:
        if self.audit is None:
            raise RuntimeError("the brain has no audit store wired; audit_state() cannot run")
        ok, message = self.audit.verify_chain()
        actions = self.tasks.simulator.snapshot().get("actions", [])
        log = self.audit.log()
        return {"chain": {"ok": ok, "message": message, "anchor": self.audit.anchor(),
                          "keyed": self.audit.keyed},
                "decisions": log,
                "pending": [{"action_id": a.get("id"), "title": a.get("title"),
                             "status": a.get("status"), "evidence_digest": action_digest(a)}
                            for a in actions],
                "approvers": sorted({d["actor_id"] for d in log}),
                "simulation_only": True}

    def incident_list(self, entity: str | None = None) -> dict[str, Any]:
        return {"incidents": self.incidents.query(entity=entity, limit=50),
                "simulation_only": True}

    def incident_get(self, incident_id: str) -> dict[str, Any] | None:
        return self.incidents.get(incident_id)

    def tool(self, name: str, arguments: Any, *, session=None,
             surface: str = "tool") -> tuple[dict[str, Any], int]:
        """Run one tool behind the plan gate. Returns the payload and the status to send."""
        if self.agent is None:
            raise RuntimeError("the brain has no agent wired; tool() cannot run")
        if name not in self.agent.tool_registry:
            return {"error": "Tool is not available."}, 400
        if not isinstance(arguments, dict):
            return {"error": "Tool arguments must be an object."}, 400
        refusals = PlanGate.check(name, arguments)
        if refusals:
            return {"error": "refused", "reasons": refusals, "tool": name,
                    "simulation_only": True}, 403
        if name == "draft_workflow_action" and session is None:
            return {"error": "refused",
                    "reasons": ["drafting a workflow item needs a live operator session; "
                                "the tool route is not a back door around the gate"],
                    "simulation_only": True}, 401
        try:
            result = self.agent.tool_registry[name](**arguments)
        except TypeError as exc:
            return {"error": f"Invalid tool arguments: {exc}"}, 400
        return {"tool": name, "result": result, "surface": surface, "simulation_only": True}, 200
