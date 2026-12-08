from __future__ import annotations

import json
import os
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from engine.simulator import FactorySimulator
from engine.agent import CiraXaiAgent
from engine.abstention import guard, guard_answer
from engine.brain import Brain
from engine.incidents import IncidentStore
from engine.task_engine import TaskEngine
from engine.audit import ApprovalGate, ApprovalRefused, AuditStore, action_digest
from engine.model_adapter import ModelAdapter
from engine.planner import PlanGate, Planner, unsafe_answer
from engine.ratelimit import GET_LIMIT, POST_LIMITS, ModelBudget, RateLimiter, post_class
from engine.session import SessionStore, demo_sessions_allowed
from engine.scope import in_scope, refusal
from engine.lang import detect
from engine.i18n import localize_answer, UNSAFE

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
SITE = ROOT / "site"
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8080"))
SIMULATOR = FactorySimulator(seed=int(os.getenv("CIRAXAI_SIM_SEED", "42")), tick_seconds=float(os.getenv("CIRAXAI_TICK_SECONDS", "1.0")))
AGENT = CiraXaiAgent(SIMULATOR)
AUDIT = AuditStore()
GATE = ApprovalGate(AUDIT)
# The multi-step engine and the record it writes. Both are read-only with respect to the plant.
TASKS = TaskEngine(SIMULATOR, AGENT)
INCIDENTS = IncidentStore(os.getenv("CIRAXAI_INCIDENTS_DB", "data/incidents.db"))

# One neutral adapter, configured from the environment. With nothing configured it is None and the
# deterministic planner answers, so the demo, the tests and the replay run with no network and no key.
ADAPTER = ModelAdapter.from_env()
MODEL_CALL, MODEL_NAME = (ADAPTER.call, "assisted-planner") if ADAPTER else (None, "unconfigured")
if ADAPTER:
    print("[ciraXai] model adapter configured; the deterministic planner remains the fallback")
PLANNER = Planner(AGENT, MODEL_CALL, MODEL_NAME)

# The one door the surfaces answer through. Every question takes this path.
BRAIN = Brain(TASKS, INCIDENTS, planner=PLANNER, agent=AGENT, audit=AUDIT)
SESSIONS = SessionStore()


# ---- public boundary -------------------------------------------------------------------------
# The engine's source is internal; a response is public. Anything that leaves this process to a
# browser is scrubbed of the provider and the model that answered, and of any error text that
# names them. The console may show which planner ran and how long it took, never what ran it.
_PROVIDER = re.compile(r"(?i)\b(openai|anthropic|groq|gemini|google|mistral|deepseek|qwen|llama|"
                       r"ollama|cohere|azure|bedrock|vertex|replicate|huggingface|gpt[\w.\-]*)\b")
_PUBLIC_MODEL = {"model": "assisted-planner", "deterministic-fallback": "deterministic-planner"}


def public_view(value):
    """Recursively remove provider and model identity from a payload on its way to the browser."""
    if isinstance(value, dict):
        mode = value.get("mode")
        out = {}
        for key, item in value.items():
            if key == "model":
                out[key] = _PUBLIC_MODEL.get(str(mode), "deterministic-planner")
            elif key == "error" and isinstance(item, str):
                out[key] = "planner-unavailable"
            else:
                out[key] = public_view(item)
        return out
    if isinstance(value, list):
        return [public_view(item) for item in value]
    if isinstance(value, str):
        return _PROVIDER.sub("planner", value)
    return value


# The public page is a static site on another origin. This is the one origin allowed to ask the
# agent a question from a browser, so the question box on the public page is the real agent.
SITE_ORIGIN = os.getenv("CIRAXAI_SITE_ORIGIN", "https://zitxai.github.io")


def send_json(handler: BaseHTTPRequestHandler, payload: dict, status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    origin = handler.headers.get("Origin", "")
    if origin == SITE_ORIGIN:
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
        handler.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        handler.send_header("Access-Control-Allow-Headers", "Content-Type")
        handler.send_header("Access-Control-Max-Age", "600")
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.end_headers()
    handler.wfile.write(body)


LIMITER = RateLimiter()
MODEL_BUDGET = ModelBudget(int(os.getenv("CIRAXAI_MODEL_HOURLY_CAP", "200")))


HTML_HEADERS = {
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "ciraXai-Simulation/0.3"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        origin = self.headers.get("Origin", "")
        if origin == SITE_ORIGIN:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if not LIMITER.allow("get:" + self.client_address[0], GET_LIMIT):
            return send_json(self, {"error": "too many requests", "retry_after_seconds": 60}, 429)
        if path == "/api/incidents":
            entity = (parse_qs(urlparse(self.path).query).get("entity") or [None])[0]
            return send_json(self, BRAIN.incident_list(entity=entity))
        if path.startswith("/api/incidents/"):
            incident = BRAIN.incident_get(path.rsplit("/", 1)[-1])
            if not incident:
                return send_json(self, {"error": "no such incident"}, 404)
            return send_json(self, {"incident": incident, "simulation_only": True})
        if path == "/api/health":
            return send_json(self, {"ok":True,"service":"ciraXai-simulation","version":"0.3","mode":"synthetic_simulation","simulation_only":True})
        if path == "/api/value":
            return send_json(self, BRAIN.value())
        if path == "/api/state":
            return send_json(self, BRAIN.state())
        if path == "/api/site-model":
            return send_json(self, BRAIN.site_model())
        if path == "/api/events":
            return send_json(self, BRAIN.events())
        if path == "/api/traces":
            return send_json(self, BRAIN.traces())
        if path == "/api/actions":
            return send_json(self, BRAIN.actions())
        if path == "/api/scenarios":
            return send_json(self, BRAIN.scenarios())
        if path == "/api/audit/state":
            return send_json(self, BRAIN.audit_state())
        if path == "/api/metrics":
            return send_json(self, BRAIN.metrics())
        if path == "/":
            english = SITE / "en" / "index.html"
            target = english if english.is_file() else SITE / "index.html"
        elif path in ("/ar", "/ar/"):
            target = SITE / "index.html"
        elif path in ("/en", "/en/"):
            target = SITE / "en" / "index.html"
        elif path in ("/fr", "/fr/"):
            target = SITE / "fr" / "index.html"
        elif path in ("/dashboard", "/dashboard/"):
            target = WEB / "dashboard.html"
        elif path in ("/record", "/record/"):
            target = WEB / "record.html"
        elif path == "/console":
            target = WEB / "console.html"
        elif path in ("/factory", "/factory/"):
            target = WEB / "factory.html"
        elif path in ("/story", "/story/"):
            target = WEB / "story.html"
        elif path in ("/story-ar", "/story-ar/"):
            target = WEB / "story-ar.html"
        elif path.startswith("/site/"):
            target = SITE / path.removeprefix("/site/")
        elif path.startswith("/web/"):
            target = WEB / path.removeprefix("/web/")
        else:
            self.send_error(404)
            return
        try:
            target = target.resolve()
            allowed_roots = (WEB.resolve(), SITE.resolve())
            if not target.is_file() or not any(target == r or r in target.parents for r in allowed_roots):
                self.send_error(404)
                return
            content = target.read_bytes()
        except OSError:
            self.send_error(404)
            return
        mime = {".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"application/javascript; charset=utf-8",".svg":"image/svg+xml"}.get(target.suffix,"application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-cache")
        for name, value in HTML_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def decide(self, body: dict, decision: str) -> None:
        """Authenticated approval. The agent cannot reach this: it holds no operator credential."""
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        session = SESSIONS.get(token)
        if session is None:
            return send_json(self, {"error": "refused",
                                    "reasons": ["a live operator session is required; sign in at /api/auth/login"],
                                    "simulation_only": True}, 401)
        action_id = str(body.get("action_id", ""))[:100]
        action = next((a for a in SIMULATOR.snapshot().get("actions", []) if a.get("id") == action_id), None)
        digest = str(body.get("evidence_digest", "")) or (action_digest(action) if action else "")
        try:
            result = GATE.decide("", action, decision, digest,
                                 session_actor={"actor_id": session.actor_id, "role": session.role})
        except ApprovalRefused as exc:
            return send_json(self, {"error": "refused", "reasons": exc.reasons,
                                    "simulation_only": True}, exc.status)
        if result.get("idempotent_replay"):
            return send_json(self, result)
        SIMULATOR.update_action(action_id, f"{decision}_demo_only", result["decision"]["actor_id"])
        result["action"] = next((a for a in SIMULATOR.snapshot().get("actions", [])
                                 if a.get("id") == action_id), None)
        return send_json(self, result)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        limit = POST_LIMITS.get(post_class(path), POST_LIMITS["default"])
        if not LIMITER.allow(f"post:{post_class(path)}:{self.client_address[0]}", limit):
            return send_json(self, {"error": "too many requests", "retry_after_seconds": 60,
                                    "simulation_only": True}, 429)
        try:
            self._post(path)
        except Exception as exc:  # a broken request must not take the demo down or leak a traceback
            ref = uuid.uuid4().hex[:8]
            print(f"[error {ref}] {type(exc).__name__}: {exc}")
            send_json(self, {"error": "internal error", "ref": ref, "simulation_only": True}, 500)

    def _post(self, path: str) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            return send_json(self, {"error": "Invalid Content-Length"}, 400)
        if length > 1_000_000:
            return send_json(self,{"error":"Payload too large"},413)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (json.JSONDecodeError,UnicodeDecodeError):
            return send_json(self,{"error":"Invalid JSON"},400)
        if not isinstance(body,dict):
            return send_json(self,{"error":"A JSON object is required."},400)

        if path == "/api/auth/me":
            auth = self.headers.get("Authorization", "")
            session = SESSIONS.get(auth[7:].strip() if auth.lower().startswith("bearer ") else "")
            return send_json(self, {"ok": bool(session),
                                    "session": session.public() if session else None,
                                    "simulation_only": True}, 200 if session else 401)
        if path == "/api/demo/reset":
            return send_json(self, {**SIMULATOR.reset(), "demo_only": True,
                                    "unauthenticated_demo_route": True,
                                    "note": "this route is open on purpose so a jury can reach the demo "
                                            "before signing in; it changes synthetic state only"})
        if path == "/api/scenario":
            try:
                result = SIMULATOR.set_scenario(str(body.get("scenario","normal")))
                return send_json(self, {**result, "demo_only": True,
                                        "unauthenticated_demo_route": True,
                                        "note": "this route is open on purpose so a jury can reach the demo "
                                                "before signing in; it changes synthetic state only"})
            except ValueError as exc:
                return send_json(self,{"error":str(exc)},400)
        if path == "/api/agent/analyze":
            lang = (parse_qs(urlparse(self.path).query).get("lang") or ["ar"])[0]
            return send_json(self, BRAIN.analyze(surface="analyze",
                                                 language=lang if lang in {"ar", "en"} else "en"))
        if path == "/api/task/answer":
            question = str(body.get("message", "")).strip()[:1200]
            if not question:
                return send_json(self, {"error": "Please enter a question."}, 400)
            return send_json(self, public_view(BRAIN.answer(question, surface="task")))
        if path == "/api/auth/login":
            result = SESSIONS.login(str(body.get("credential", "")).strip(), GATE.operators)
            return send_json(self, result, result.get("status", 200))
        if path == "/api/auth/demo-session":
            allowed, why = demo_sessions_allowed(GATE.operators)
            if not allowed:
                return send_json(self, {"ok": False, "status": 409, "reasons": [why]}, 409)
            opened = SESSIONS.demo_session()
            return send_json(self, {**opened, "demo_session": True, "simulation_only": True,
                                    "note": "the page opened this session so you can watch the gate work; "
                                            "the actor name says it is the demo page, and the record shows it"})
        if path == "/api/auth/logout":
            auth = self.headers.get("Authorization", "")
            token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            return send_json(self, {"ok": SESSIONS.logout(token), "simulation_only": True})
        if path == "/api/agent/reason":
            question = str(body.get("message", "")).strip()[:1200]
            return send_json(self, public_view(BRAIN.reason(question, surface="reason",
                                                           allow_model=MODEL_BUDGET.take())))
        if path == "/api/agent/chat":
            question = str(body.get("message","" )).strip()[:1200]
            if not question:
                return send_json(self,{"error":"Please enter a question."},400)
            return send_json(self, BRAIN.chat(question, surface="chat")["result"])
        if path == "/api/agent/tool":
            auth = self.headers.get("Authorization", "")
            session = SESSIONS.get(auth[7:].strip() if auth.lower().startswith("bearer ") else "")
            payload, status = BRAIN.tool(str(body.get("tool","")), body.get("arguments",{}),
                                         session=session, surface="tool")
            return send_json(self, payload, status)
        if path in {"/api/agent/approve","/api/actions/approve","/api/agent/reject","/api/actions/reject"}:
            decision = "approved" if path.endswith("approve") else "rejected"
            return self.decide(body, decision)
        self.send_error(404)


def main() -> None:
    print("=" * 64)
    print("ciraXai | Physical-World Intelligence | PROTOTYPE 0.3")
    print(f"Open http://127.0.0.1:{PORT}")
    print("Synthetic telemetry only. No real assets or external systems are connected.")
    print("=" * 64)
    server = ThreadingHTTPServer((HOST,PORT),Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ciraXai prototype...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
