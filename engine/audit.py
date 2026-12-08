"""SQLite audit store and the authenticated approval gate.

Two gaps this closes, both found in the M0 audit:
  1. decisions were unauthenticated - any caller could approve any action with any actor name
  2. nothing survived a restart - the audit trail was in memory only

The gate is deliberately not a tool. The agent's tool registry has no approval entry, and this
module is only reachable from the HTTP route with an operator credential.

Credentials come from the environment, never from code:
    CIRAXAI_OPERATORS='{"<token>": {"actor_id": "PERSON-DEMO-01", "role": "shift_supervisor"}}'
Approver roles are plant_manager, shift_supervisor, safety_officer. If no operators are configured,
every approval is refused: an unconfigured demo is a closed door, not an open one.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APPROVER_ROLES = {"plant_manager", "shift_supervisor", "safety_officer"}
DEFAULT_DB = Path(os.getenv("CIRAXAI_AUDIT_DB", Path(__file__).resolve().parents[1] / "data" / "audit.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
  action_id TEXT PRIMARY KEY,
  decision TEXT NOT NULL CHECK (decision IN ('approved','rejected')),
  actor_id TEXT NOT NULL,
  role TEXT NOT NULL,
  decided_at TEXT NOT NULL,
  evidence_digest TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  action_id TEXT NOT NULL,
  decision TEXT NOT NULL,
  actor_id TEXT NOT NULL,
  role TEXT NOT NULL,
  decided_at TEXT NOT NULL,
  evidence_digest TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);
"""


class ApprovalRefused(Exception):
    def __init__(self, status: int, reasons: list[str]):
        self.status = status
        self.reasons = reasons
        super().__init__("; ".join(reasons))


DIGEST_FIELDS = ("id", "title", "description", "owner_role", "created_at", "scope",
                 "snapshot_id", "evidence")


def action_digest(action: dict[str, Any]) -> str:
    """What the person is approving: this action and the evidence shown with it, exactly as they stand.

    `status` is deliberately excluded: deciding changes it, so including it would make an honest
    replay of the same decision look like a different action.
    """
    canonical = {k: action.get(k) for k in DIGEST_FIELDS}
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"), default=str).encode()
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class AuditStore:
    def __init__(self, path: str | Path | None = None, key: str | bytes | None = None):
        self.path = str(path or DEFAULT_DB)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        raw = key if key is not None else os.getenv("CIRAXAI_AUDIT_KEY", "")
        self.key = raw.encode() if isinstance(raw, str) else raw
        self.keyed = bool(self.key)
        self._lock = threading.Lock()

    def _hash(self, body: dict[str, Any]) -> str:
        blob = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        if self.keyed:
            return hmac.new(self.key, blob, hashlib.sha256).hexdigest()
        return hashlib.sha256(blob).hexdigest()

    def anchor(self) -> str:
        """The head of the chain: publish it somewhere the store's owner cannot edit."""
        last = self.conn.execute("SELECT hash FROM decision_log ORDER BY seq DESC LIMIT 1").fetchone()
        return last["hash"] if last else "genesis"

    def decision_for(self, action_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM decisions WHERE action_id = ?", (action_id,)).fetchone()
        return dict(row) if row else None

    def log(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM decision_log ORDER BY seq")]

    def record(self, action_id: str, decision: str, actor_id: str, role: str,
               evidence_digest: str) -> dict:
        with self._lock:
            last = self.conn.execute("SELECT hash FROM decision_log ORDER BY seq DESC LIMIT 1").fetchone()
            prev = last["hash"] if last else "genesis"
            decided_at = _now()
            body = {"action_id": action_id, "decision": decision, "actor_id": actor_id, "role": role,
                    "decided_at": decided_at, "evidence_digest": evidence_digest, "prev_hash": prev}
            digest = self._hash(body)
            return self._insert(body, digest, prev, decided_at)

    def _insert(self, body: dict[str, Any], digest: str, prev: str, decided_at: str) -> dict:
        action_id, decision = body["action_id"], body["decision"]
        actor_id, role = body["actor_id"], body["role"]
        evidence_digest = body["evidence_digest"]
        with self.conn:
            self.conn.execute("INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?)",
                              (action_id, decision, actor_id, role, decided_at, evidence_digest, prev, digest))
            self.conn.execute(
                "INSERT INTO decision_log(action_id,decision,actor_id,role,decided_at,evidence_digest,prev_hash,hash)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (action_id, decision, actor_id, role, decided_at, evidence_digest, prev, digest))
        return {**body, "hash": digest}

    def verify_chain(self) -> tuple[bool, str]:
        prev = "genesis"
        entries = self.log()
        for i, entry in enumerate(entries):
            stored = entry["hash"]
            body = {k: entry[k] for k in ("action_id", "decision", "actor_id", "role", "decided_at",
                                          "evidence_digest", "prev_hash")}
            if body["prev_hash"] != prev:
                return False, f"entry {i}: prev_hash does not match"
            if self._hash(body) != stored:
                return False, f"entry {i}: hash does not match its content"
            prev = stored
        if not self.keyed:
            return True, (f"chain intact over {len(entries)} entries (unkeyed: detects accidental edits, "
                          f"not a determined rewrite)")
        return True, f"chain intact over {len(entries)} entries (HMAC-SHA256, keyed)"


class ApprovalGate:
    """Authenticate an operator, check the digest, decide once, record it for good."""

    def __init__(self, store: AuditStore, operators: dict[str, dict[str, str]] | None = None):
        self.store = store
        self.operators = operators if operators is not None else self._from_env()

    @staticmethod
    def _from_env() -> dict[str, dict[str, str]]:
        raw = os.getenv("CIRAXAI_OPERATORS", "").strip()
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return {str(k): dict(v) for k, v in data.items() if isinstance(v, dict)}

    def _authenticate(self, token: str) -> dict[str, str]:
        if not token:
            raise ApprovalRefused(401, ["operator credential required"])
        if token.startswith("agent-"):
            raise ApprovalRefused(403, ["agent credentials cannot approve: approval is a human route"])
        if not self.operators:
            raise ApprovalRefused(503, ["no operators configured: set CIRAXAI_OPERATORS to allow decisions"])
        match = None
        for candidate, record in self.operators.items():
            if hashlib.sha256(candidate.encode()).digest() == hashlib.sha256(token.encode()).digest():
                match = record
        if match is None:
            raise ApprovalRefused(403, ["unknown credential"])
        if match.get("role") not in APPROVER_ROLES:
            raise ApprovalRefused(403, [f"role {match.get('role')!r} may not approve; "
                                        f"approvers are {sorted(APPROVER_ROLES)}"])
        return match

    def decide(self, token: str, action: dict[str, Any] | None, decision: str,
               digest: str, session_actor: dict[str, str] | None = None) -> dict[str, Any]:
        actor = session_actor if session_actor else self._authenticate(token)
        if session_actor and session_actor.get("role") not in APPROVER_ROLES:
            raise ApprovalRefused(403, ["this session's role may not approve"])
        if decision not in {"approved", "rejected"}:
            raise ApprovalRefused(400, [f"decision must be approved or rejected, got {decision!r}"])
        if not action:
            raise ApprovalRefused(404, ["unknown action"])
        current = action_digest(action)
        if digest and digest != current:
            raise ApprovalRefused(409, ["evidence digest does not match the action as it stands: "
                                        "the person would be approving something they were not shown"])
        existing = self.store.decision_for(action["id"])
        if existing:
            same = (existing["decision"] == decision and existing["actor_id"] == actor["actor_id"]
                    and existing["evidence_digest"] == current)
            if same:
                return {"ok": True, "idempotent_replay": True, "decision": existing}
            raise ApprovalRefused(409, [f"action {action['id']} was already {existing['decision']} by "
                                        f"{existing['actor_id']}; a decision is final"])
        record = self.store.record(action["id"], decision, actor["actor_id"], actor["role"], current)
        return {"ok": True, "idempotent_replay": False, "decision": record, "simulation_only": True}
