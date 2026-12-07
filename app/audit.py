"""Append-only JSON-lines audit log. Query text is not stored, only who accessed which documents."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

AUDIT_LOG = Path(os.getenv("AUDIT_LOG", "audit.log"))


def log_event(event: str, username: str, role: str, **fields) -> None:
    record = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, "user": username, "role": role, **fields}
    with AUDIT_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
