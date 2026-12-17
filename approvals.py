"""
Human-in-the-loop guardrail.

The agent can only CREATE drafts. No tool exposed to the model can send anything.
Sending ("approve") is reachable only from the CLI, i.e. triggered by a human.
For this project, "sending" is simulated by writing a line to logs/sent_emails.jsonl.
"""
import json
import uuid
from datetime import datetime, timezone

from config import DATA_DIR, LOG_DIR
from logger import log_event

DRAFTS_FILE = DATA_DIR / "pending_drafts.json"
SENT_LOG = LOG_DIR / "sent_emails.jsonl"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load() -> dict:
    if not DRAFTS_FILE.exists():
        return {}
    with open(DRAFTS_FILE, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save(drafts: dict) -> None:
    with open(DRAFTS_FILE, "w", encoding="utf-8") as fh:
        json.dump(drafts, fh, indent=2, ensure_ascii=False)


def create_draft(customer_index: int, subject: str, body: str, meta: dict | None = None) -> str:
    drafts = _load()
    draft_id = uuid.uuid4().hex[:8]
    drafts[draft_id] = {
        "draft_id": draft_id,
        "customer_index": customer_index,
        "subject": subject,
        "body": body,
        "meta": meta or {},
        "status": "pending",
        "created_at": _now(),
    }
    _save(drafts)
    log_event("draft_created", draft_id=draft_id, customer_index=customer_index)
    return draft_id


def get_draft(draft_id: str) -> dict | None:
    return _load().get(draft_id)


def list_drafts(status: str | None = "pending") -> list[dict]:
    drafts = list(_load().values())
    if status:
        drafts = [d for d in drafts if d["status"] == status]
    return drafts


def count_pending() -> int:
    return len(list_drafts("pending"))


def count_sent() -> int:
    if not SENT_LOG.exists():
        return 0
    with open(SENT_LOG, "r", encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def approve(draft_id: str) -> dict:
    """Mark a pending draft as approved and record a simulated send."""
    drafts = _load()
    draft = drafts.get(draft_id)
    if draft is None:
        raise KeyError(f"No draft with id {draft_id}")
    if draft["status"] != "pending":
        raise ValueError(f"Draft {draft_id} is already {draft['status']}")
    draft["status"] = "approved_sent_simulated"
    draft["approved_at"] = _now()
    _save(drafts)
    with open(SENT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "ts": draft["approved_at"],
            "draft_id": draft_id,
            "customer_index": draft["customer_index"],
            "subject": draft["subject"],
        }, ensure_ascii=False) + "\n")
    log_event("draft_approved", draft_id=draft_id, customer_index=draft["customer_index"])
    return draft


def reject(draft_id: str) -> dict:
    drafts = _load()
    draft = drafts.get(draft_id)
    if draft is None:
        raise KeyError(f"No draft with id {draft_id}")
    if draft["status"] != "pending":
        raise ValueError(f"Draft {draft_id} is already {draft['status']}")
    draft["status"] = "rejected"
    draft["rejected_at"] = _now()
    _save(drafts)
    log_event("draft_rejected", draft_id=draft_id)
    return draft