"""Operator sessions.

A credential is exchanged once for a short-lived session. The role comes from the session record, not
from anything the client sends, and the approval route accepts only a live session. An operator
credential presented directly to the approval route is refused: one exchange, one place.

Sessions live in memory: a restart signs everyone out, which is the safe direction.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from engine.audit import APPROVER_ROLES

DEFAULT_TTL_MINUTES = 30
DEMO_ACTOR = "DEMO-SHIFT-SUPERVISOR (the demo page)"
DEMO_ROLE = "shift_supervisor"


def demo_sessions_allowed(operators: dict) -> tuple[bool, str]:
    """A page may open its own supervisor session only where no operator credential exists.

    The demo has to be watchable without handing anyone a published credential. The moment a host is
    configured with real operators, the door closes: a session then comes from a credential, and the
    page cannot mint one.
    """
    if operators:
        return False, "this host has operator credentials: a session comes from one, not from the page"
    return True, ""


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Session:
    token: str
    actor_id: str
    role: str
    created_at: datetime
    expires_at: datetime

    def expired(self, now: datetime | None = None) -> bool:
        return (now or _now()) >= self.expires_at

    def public(self) -> dict:
        return {"actor_id": self.actor_id, "role": self.role,
                "expires_at": self.expires_at.isoformat().replace("+00:00", "Z")}


class SessionStore:
    def __init__(self, ttl_minutes: int = DEFAULT_TTL_MINUTES):
        self.ttl = timedelta(minutes=ttl_minutes)
        self._sessions: dict[str, Session] = {}

    # ---- credentials
    @staticmethod
    def _match(credential: str, operators: dict[str, dict[str, str]]) -> dict[str, str] | None:
        for candidate, record in operators.items():
            if hashlib.sha256(candidate.encode()).digest() == hashlib.sha256(credential.encode()).digest():
                return record
        return None

    def login(self, credential: str, operators: dict[str, dict[str, str]]) -> dict:
        """Exchange an operator credential for a session. Refusals are explicit."""
        if not credential:
            return {"ok": False, "status": 401, "reasons": ["credential required"]}
        if credential.startswith("agent-"):
            return {"ok": False, "status": 403,
                    "reasons": ["agent credentials cannot sign in: approval is a human route"]}
        if not operators:
            return {"ok": False, "status": 503,
                    "reasons": ["no operators configured: set CIRAXAI_OPERATORS"]}
        record = self._match(credential, operators)
        if record is None:
            return {"ok": False, "status": 403, "reasons": ["unknown credential"]}
        if record.get("role") not in APPROVER_ROLES:
            return {"ok": False, "status": 403,
                    "reasons": [f"role {record.get('role')!r} may not sign in to approve; "
                                f"approvers are {sorted(APPROVER_ROLES)}"]}
        token = secrets.token_urlsafe(32)
        now = _now()
        session = Session(token, record["actor_id"], record["role"], now, now + self.ttl)
        self._sessions[token] = session
        return {"ok": True, "status": 200, "session_token": token, **session.public()}

    def demo_session(self) -> dict:
        """A session the demo page opens for the visitor watching it.

        The actor name says it is the demo page, so the audit record never claims that a person
        signed. Only reached when demo_sessions_allowed() says this host has no operators.
        """
        token = secrets.token_urlsafe(32)
        now = _now()
        session = Session(token, DEMO_ACTOR, DEMO_ROLE, now, now + self.ttl)
        self._sessions[token] = session
        return {"ok": True, "status": 200, "session_token": token, **session.public()}

    # ---- sessions
    def get(self, token: str) -> Session | None:
        session = self._sessions.get(token or "")
        if session is None:
            return None
        if session.expired():
            self._sessions.pop(token, None)
            return None
        return session

    def logout(self, token: str) -> bool:
        return self._sessions.pop(token or "", None) is not None

    def purge_expired(self) -> int:
        dead = [t for t, s in self._sessions.items() if s.expired()]
        for token in dead:
            self._sessions.pop(token, None)
        return len(dead)
