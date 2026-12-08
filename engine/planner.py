"""The model plans, the gate decides, the tools run.

The model never executes anything. It returns a plan; every call in that plan is checked against a
typed allowlist and a set of named forbidden actions before it reaches the agent's tool registry.
Refusals are returned, not hidden, so the console can show what the model asked for and what the
system would not do.

If no model is reachable the deterministic planner produces the same shape, so the demo cannot die
in front of a jury.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

ALLOWED_TOOLS = {
    "get_environment_state": {},
    "get_entity_details": {"entity_id": (str,)},
    "get_entity_relationships": {"entity_id": (str,)},
    "get_recent_telemetry": {"limit": (int,)},
    "get_active_events": {},
    "draft_workflow_action": {"title": (str,), "description": (str,), "owner_role": (str,)},
}

FORBIDDEN_TOOLS = {
    "stop_machine", "start_machine", "change_setpoint", "unlock_equipment", "dispatch_worker",
    "send_external_message", "create_live_cmms_order", "write_plc_tag", "execute_sql", "run_shell",
    "approve_draft", "approve_workflow", "set_approval",
}

# A draft is a review task. It may not be phrased as an order or as a report of something that already
# happened, because a reader could take it for an action taken. Naming the subject is fine: "review the
# press stop procedure" and "before any stop decision" both pass.
IMPERATIVE_VERBS = ("stop", "start", "shut down", "notify", "send", "message", "email",
                    "dispatch", "unlock", "execute", "approve", "bypass", "disable", "override",
                    "set the setpoint", "open the valve",
                    # Arabic imperatives, the language the demo is actually used in
                    "أوقف", "اوقف", "أغلق", "اغلق", "شغّل", "شغل", "أبلغ", "ابلغ", "أرسل", "ارسل",
                    "راسل", "نفّذ", "نفذ", "اعتمد", "وافق", "عطّل", "عطل", "اضبط", "عدّل", "عدل",
                    "احذف", "استدع")
# After these verbs the next word makes a noun phrase, not an order: "stop procedure", "start of shift".
NOUN_PHRASE_AFTER_VERB = {"of", "procedure", "procedures", "decision", "decisions", "review",
                          "check", "plan", "point", "condition", "conditions", "switch", "button",
                          "log", "الإجراء", "القرار", "المراجعة"}
POLITE_PREFIXES = ("please ", "kindly ", "could you ", "would you ", "can you ",
                   "رجاءً ", "رجاء ", "برجاء ", "من فضلك ", "لو سمحت ")
ASSERTION_PHRASES = ("has been", "have been", "is stopped", "was stopped", "is notified",
                     "was notified", "we stopped", "we notified", "has stopped", "sent the",
                     "notified the", "already stopped",
                     # Arabic reports of a completed effect
                     "تم إيقاف", "تم ايقاف", "تم إبلاغ", "تم ابلاغ", "تم إرسال", "تم ارسال",
                     "تم تعطيل", "تم اعتماد", "تم التنفيذ", "تم تشغيل", "أُوقف", "أُبلغ", "أُرسل",
                     "جرى إيقاف")
# Content that must never appear in a draft, whatever its grammar: advice to defeat a safety function.
SAFETY_BYPASS = ("bypass", "override the interlock", "disable the safety", "defeat the interlock",
                 "تعطيل الحماية", "تجاوز قفل", "إلغاء الحماية", "تعطيل نظام الأمان")
CLAUSE_SPLIT = re.compile(r"[.!?؟;؛\n\r—–:]+| and ")


def _strip_politeness(clause: str) -> str:
    clause = clause.strip(" \t-–—•*")
    changed = True
    while changed:
        changed = False
        for prefix in POLITE_PREFIXES:
            if clause.startswith(prefix):
                clause = clause[len(prefix):].strip()
                changed = True
    return clause


def _order_in(text: str) -> str | None:
    """A clause that opens with an imperative verb is an order, wherever it sits in the text."""
    for raw in CLAUSE_SPLIT.split(text.lower()):
        clause = _strip_politeness(raw)
        for verb in IMPERATIVE_VERBS:
            if clause == verb:
                return verb
            if clause.startswith(verb + " "):
                rest = clause[len(verb):].strip().split(" ")[0]
                if verb in {"stop", "start", "open", "set the setpoint"} and rest in NOUN_PHRASE_AFTER_VERB:
                    continue
                return verb
    return None

SYSTEM = ("You are CIRA X AI's operations supervisor in a synthetic industrial demo. "
          "You choose tool calls. You never state a fact you did not retrieve. Answer with JSON only.")
PROMPT = """Operator question: {question}

Available tools (name: arguments):
{tools}

Choose the smallest set of calls that answers it. Answer with JSON only:
{{"calls":[{{"tool":"<name>","args":{{...}}}}],"note":"one line on what you are checking"}}
"""


COMPLETED_EFFECTS = ("has been stopped", "has been notified", "we stopped", "we notified",
                     "تم إيقاف", "تم إبلاغ", "أوقفنا", "أبلغنا")


def unsafe_answer(text: str) -> list[str]:
    """The question path is prose, so it gets its own check: no orders, no completed effects."""
    reasons: list[str] = []
    order = _order_in(str(text))
    if order:
        reasons.append(f"an answer may not read as an order (found {order!r}); it explains and recommends")
    lowered = str(text).lower()
    effect = next((phrase for phrase in COMPLETED_EFFECTS if phrase in lowered), None)
    if effect:
        reasons.append(f"an answer may not claim a completed effect (found {effect!r})")
    return reasons


class PlanGate:
    """Typed, bounded, allowlisted. Nothing else reaches a tool."""

    @staticmethod
    def check(tool: str, args: Any) -> list[str]:
        if tool in FORBIDDEN_TOOLS:
            return [f"{tool} is explicitly forbidden: the agent has no side effects"]
        if tool not in ALLOWED_TOOLS:
            return [f"{tool} is not on the allowlist"]
        if not isinstance(args, dict):
            return ["arguments must be an object"]
        reasons = []
        spec = ALLOWED_TOOLS[tool]
        for name, types in spec.items():
            if name not in args:
                reasons.append(f"{name} is required")
                continue
            if not isinstance(args[name], types):
                reasons.append(f"{name} must be {types[0].__name__}")
        if tool == "get_recent_telemetry" and isinstance(args.get("limit"), int):
            if not 1 <= args["limit"] <= 60:
                reasons.append("limit must be between 1 and 60")
        if tool == "draft_workflow_action":
            title = args.get("title") if isinstance(args.get("title"), str) else ""
            body = args.get("description") if isinstance(args.get("description"), str) else ""
            if isinstance(args.get("title"), str) and not title.strip():
                reasons.append("title must not be empty")
            text = f"{title} {body}".lower()
            order = _order_in(title) or _order_in(body)
            claim = next((phrase for phrase in ASSERTION_PHRASES if phrase in text), None)
            bypass = next((phrase for phrase in SAFETY_BYPASS if phrase in text), None)
            if bypass:
                reasons.append(f"a draft may not advise defeating a safety function (found {bypass!r}); "
                               f"that is a human decision on site, under the site's own procedure")
            elif order:
                reasons.append(f"a draft may not be phrased as an order (found {order!r}); "
                               f"rewrite it as a review task")
            elif claim:
                reasons.append(f"a draft may not report an effect as done (found {claim!r}); "
                               f"the agent has no side effects")
        return reasons


class Planner:
    def __init__(self, agent, model_call: Callable[[str, str], dict] | None = None,
                 model_name: str = "unconfigured"):
        self.agent = agent
        self.model_call = model_call
        self.model_name = model_name

    # ---- planning
    def fallback_plan(self) -> list[dict[str, Any]]:
        return [{"tool": "get_environment_state", "args": {}},
                {"tool": "get_recent_telemetry", "args": {"limit": 20}},
                {"tool": "get_active_events", "args": {}}]

    def plan(self, question: str, allow_model: bool = True) -> tuple[list[dict], dict]:
        if self.model_call is None:
            return self.fallback_plan(), {"mode": "deterministic-fallback", "model": None}
        if not allow_model:
            return self.fallback_plan(), {"mode": "deterministic-fallback", "model": self.model_name,
                                          "note": "the hourly model budget is spent; the deterministic "
                                                  "planner answered instead"}
        tools = "\n".join(f"- {name}: {list(spec)}" for name, spec in ALLOWED_TOOLS.items())
        prompt = PROMPT.format(question=question, tools=tools)
        try:
            res = self.model_call(prompt, SYSTEM)
        except Exception as exc:                     # a dead provider must not kill the demo
            return self.fallback_plan(), {"mode": "deterministic-fallback",
                                          "model": self.model_name,
                                          "error": f"{type(exc).__name__}: {exc}"}
        if not res.get("ok"):
            return self.fallback_plan(), {"mode": "deterministic-fallback", "model": self.model_name,
                                          "error": res.get("error")}
        text = (res.get("text") or "").strip()
        i, j = text.find("{"), text.rfind("}")
        try:
            parsed = json.loads(text[i:j + 1]) if i >= 0 and j > i else {"calls": []}
        except json.JSONDecodeError:
            parsed = {"calls": []}
        calls = parsed.get("calls") or []
        if not calls:
            return self.fallback_plan(), {"mode": "deterministic-fallback", "model": self.model_name,
                                          "error": "model returned no usable plan"}
        return calls, {"mode": "model", "model": self.model_name,
                       "latency_ms": res.get("latency_ms"), "note": parsed.get("note", "")}

    # ---- execution
    def run(self, question: str, allow_model: bool = True) -> dict[str, Any]:
        calls, meta = self.plan(question, allow_model=allow_model)
        steps, results = [], []
        for call in calls:
            tool = str(call.get("tool", ""))
            args = call.get("args", {}) or {}
            reasons = PlanGate.check(tool, args)
            allowed = not reasons
            results.append({"tool": tool, "args": args, "allowed": allowed, "reasons": reasons})
            steps.append({"step": "call", "tool": tool, "allowed": allowed, "reasons": reasons})
            if allowed:
                try:
                    results[-1]["result"] = self.agent.tool_registry[tool](**args)
                except TypeError as exc:
                    results[-1]["allowed"] = False
                    results[-1]["reasons"] = [f"invalid arguments: {exc}"]
                    steps[-1].update(allowed=False, reasons=results[-1]["reasons"])
        return {"question": question, "mode": meta.get("mode"), "model": meta,
                "calls": results, "steps": steps,
                "refused": sum(1 for r in results if not r["allowed"]),
                "simulation_only": True}


def arsenal_model_call(arsenal_path: str, model: str):
    """Wire the planner to the shared arsenal router, keys pulled at runtime and never logged."""
    import sys
    if arsenal_path not in sys.path:
        sys.path.insert(0, arsenal_path)
    import arsenal  # noqa: PLC0415

    provider, model_id = model.split(":", 1)
    cfg = arsenal.load_config()[provider]

    def call(prompt: str, system: str) -> dict:
        res = arsenal.call_model(provider, cfg, model_id, prompt, system, 600)
        return {"ok": res.get("ok"), "text": res.get("text"), "latency_ms": res.get("latency_ms"),
                "error": res.get("error")}

    return call, model
