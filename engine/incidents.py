"""The incident record: what the agent knew, when, on which graph, what it said, who decided.

A demo shows a refusal once. A plant has to answer "what did the system tell the night shift on
the 14th, what did it base that on, and who signed it off" months later. This module is that
record, in SQLite, append-only from the caller's side: an incident is written once with everything
it stood on, and the only later change allowed is the human decision and its author.

Nothing here decides anything. It records.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    question TEXT NOT NULL,
    surface TEXT,                -- the door the question came through, so the record names it
    entity TEXT,
    snapshot_id TEXT,
    graph_version TEXT,
    readings TEXT NOT NULL,      -- the citations the answer stood on, verbatim
    steps TEXT NOT NULL,         -- every gated read, in order, with its verdict
    answer TEXT,
    abstained INTEGER NOT NULL,
    stopped_because TEXT,
    blocking TEXT NOT NULL,
    decision TEXT NOT NULL,
    decided_by TEXT,
    decided_at TEXT,
    digest TEXT NOT NULL
)
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def graph_version(site_model: dict[str, Any] | None) -> str:
    """A stable fingerprint of the graph the answer was built on."""
    blob = json.dumps(site_model or {}, sort_keys=True, ensure_ascii=False).encode()
    return "graph-" + hashlib.sha256(blob).hexdigest()[:12]


class IncidentStore:
    def __init__(self, path: str | Path = "data/incidents.db") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # the demo server answers on a thread per request, so the connection is shared under a lock
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(SCHEMA)
        # a database written before the surface column existed keeps its rows and gains the column
        columns = {row["name"] for row in self._conn.execute("PRAGMA table_info(incidents)")}
        if "surface" not in columns:
            self._conn.execute("ALTER TABLE incidents ADD COLUMN surface TEXT")
        self._conn.commit()

    # ---- write ----------------------------------------------------------------------------
    def record(self, result: dict[str, Any], snapshot: dict[str, Any],
               site_model: dict[str, Any] | None = None) -> dict[str, Any]:
        incident_id = "INC-" + uuid.uuid4().hex[:10].upper()
        row = {
            "id": incident_id,
            "created_at": _now(),
            "question": result.get("question", ""),
            "surface": result.get("surface"),
            "entity": result.get("entity"),
            "snapshot_id": snapshot.get("snapshot_id"),
            "graph_version": graph_version(site_model if site_model is not None
                                           else snapshot.get("site")),
            "readings": json.dumps(result.get("citations") or [], ensure_ascii=False),
            "steps": json.dumps(result.get("steps") or [], ensure_ascii=False),
            "answer": result.get("answer"),
            "abstained": 1 if result.get("abstained") else 0,
            "stopped_because": result.get("stopped_because"),
            "blocking": json.dumps(result.get("blocking") or [], ensure_ascii=False),
            "decision": "pending",
            "decided_by": None,
            "decided_at": None,
        }
        body = json.dumps({k: v for k, v in row.items() if k != "digest"}, sort_keys=True,
                          ensure_ascii=False).encode()
        row["digest"] = "sha256:" + hashlib.sha256(body).hexdigest()
        with self._lock:
            self._conn.execute(
                "INSERT INTO incidents (%s) VALUES (%s)" % (", ".join(row), ", ".join("?" * len(row))),
                tuple(row.values()))
            self._conn.commit()
        return self.get(incident_id) or {}

    def decide(self, incident_id: str, decision: str, actor: str) -> dict[str, Any]:
        if decision not in ("approved", "refused"):
            raise ValueError("a decision is 'approved' or 'refused'")
        if not str(actor or "").strip():
            raise ValueError("a decision needs a named person")
        with self._lock:
            self._conn.execute(
                "UPDATE incidents SET decision = ?, decided_by = ?, decided_at = ? WHERE id = ?",
                (decision, str(actor).strip(), _now(), incident_id))
            self._conn.commit()
        return self.get(incident_id) or {}

    # ---- read -----------------------------------------------------------------------------
    def get(self, incident_id: str) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,))
            row = cur.fetchone()
        return self._decode(row) if row else None

    def query(self, entity: str | None = None, since: str | None = None,
              limit: int = 50) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM incidents", []
        clauses = []
        if entity:
            clauses.append("entity = ?")
            args.append(entity)
        if since:
            clauses.append("created_at >= ?")
            args.append(since)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at DESC LIMIT ?"
        args.append(max(1, min(limit, 500)))
        with self._lock:
            rows = self._conn.execute(sql, args).fetchall()
        return [self._decode(r) for r in rows]

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        out = dict(row)
        for key in ("readings", "steps", "blocking"):
            out[key] = json.loads(out[key]) if out.get(key) else []
        out["abstained"] = bool(out["abstained"])
        return out

    def close(self) -> None:
        self._conn.close()
