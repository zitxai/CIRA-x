"""A small fixed-window rate limiter.

One process, one dictionary, no dependencies. Enough to stop a script from hammering the sign-in
route, the two routes that spend money on a model call, and the mutation routes.
"""
from __future__ import annotations

import threading
import time


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0, now: float | None = None) -> bool:
        stamp = time.time() if now is None else now
        with self._lock:
            bucket = [t for t in self._hits.get(key, []) if stamp - t < window]
            if len(bucket) >= limit:
                self._hits[key] = bucket
                return False
            bucket.append(stamp)
            self._hits[key] = bucket
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


POST_LIMITS = {"login": 10, "model": 30, "mutate": 120, "default": 240}
GET_LIMIT = 600


def post_class(path: str) -> str:
    """Which budget a POST route draws on."""
    if path == "/api/auth/login":
        return "login"
    if path in {"/api/agent/reason", "/api/agent/chat", "/api/task/answer"}:
        return "model"
    if path in {"/api/agent/tool", "/api/demo/reset", "/api/scenario", "/api/auth/logout",
                "/api/agent/approve", "/api/actions/approve", "/api/agent/reject",
                "/api/actions/reject"}:
        return "mutate"
    return "default"


class ModelBudget:
    """A hard ceiling on paid model calls per hour, so a stranger with curl cannot spend the account."""

    def __init__(self, cap: int = 200) -> None:
        self.cap = cap
        self._count = 0
        self._window_start = 0.0
        self._lock = threading.Lock()

    def take(self, now: float | None = None) -> bool:
        stamp = time.time() if now is None else now
        with self._lock:
            if stamp - self._window_start >= 3600:
                self._window_start = stamp
                self._count = 0
            if self._count >= self.cap:
                return False
            self._count += 1
            return True

    @property
    def spent(self) -> int:
        return self._count
