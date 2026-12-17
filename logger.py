"""Append-only JSONL logging of tool calls, goals, answers, and approvals."""
import json
from datetime import datetime, timezone

from config import LOG_DIR

AGENT_LOG = LOG_DIR / "agent_log.jsonl"


def log_event(kind: str, **fields) -> None:
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind, **fields}
    with open(AGENT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str, ensure_ascii=False) + "\n")