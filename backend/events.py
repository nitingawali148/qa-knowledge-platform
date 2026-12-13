"""Append-only activity log (JSON lines), used for the dashboard, run history and audit trail."""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections import deque
from pathlib import Path

MAX_IN_MEMORY = 2000


class EventLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._events: deque[dict] = deque(maxlen=MAX_IN_MEMORY)
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    self._events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    def add(self, type_: str, summary: str, **data) -> dict:
        event = {"id": uuid.uuid4().hex[:10], "ts": time.time(), "type": type_, "summary": summary, **data}
        with self._lock:
            self._events.append(event)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def recent(self, limit: int = 50, types: set[str] | None = None) -> list[dict]:
        with self._lock:
            items = [e for e in reversed(self._events) if not types or e["type"] in types]
        return items[:limit]

    def counts(self) -> dict:
        with self._lock:
            events = list(self._events)
        evals = [e for e in events if e["type"] in ("eval.insurance", "eval.rag")]
        batches = [e for e in events if e["type"] in ("batch.insurance", "batch.rag")]
        passed = sum(1 for e in evals if e.get("success"))
        return {
            "evaluations": len(evals),
            "evaluations_passed": passed,
            "pass_rate": round(passed / len(evals), 3) if evals else None,
            "suite_runs": len(batches),
            "asks": sum(1 for e in events if e["type"] == "ask"),
            "agent_runs": sum(1 for e in events if e["type"] == "agent"),
            "ingested_files": sum(1 for e in events if e["type"] == "ingest"),
        }
