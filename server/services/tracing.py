"""Persistent, privacy-conscious application tracing."""

import json
import logging
from typing import Any

from server.db import db, uid

logger = logging.getLogger(__name__)


_ALLOWED_DETAIL_TYPES = (str, int, float, bool, type(None))


def _safe_details(details: dict[str, Any] | None) -> str:
    """Store only explicitly supplied metadata; never raw payloads."""
    safe: dict[str, Any] = {}
    for key, value in (details or {}).items():
        normalized = str(key)[:64]
        if any(word in normalized.lower() for word in (
            "token", "password", "secret", "authorization", "email",
            "address", "allergen", "message", "prompt", "content",
            "arguments", "payload", "result_data",
        )):
            continue
        if isinstance(value, _ALLOWED_DETAIL_TYPES):
            safe[normalized] = value[:300] if isinstance(value, str) else value
        elif isinstance(value, (list, tuple)):
            safe[normalized] = [
                item[:100] if isinstance(item, str) else item
                for item in value[:20]
                if isinstance(item, _ALLOWED_DETAIL_TYPES)
            ]
    return json.dumps(safe, ensure_ascii=False, default=str)


def log_trace_event(
    trace_id: str,
    *,
    component: str,
    event_type: str,
    event_name: str,
    session_id: str | None = None,
    user_id: str | None = None,
    details: dict[str, Any] | None = None,
    status: str = "info",
    duration_ms: int | None = None,
) -> None:
    try:
        db.prepare("""
            INSERT INTO trace_logs (
                id, trace_id, session_id, user_id, component,
                event_type, event_name, details, status, duration_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """).run(
            uid("trace"), trace_id, session_id, user_id, component,
            event_type, event_name, _safe_details(details), status,
            duration_ms,
        )
    except Exception:
        # Observability must never break the user's food-ordering request.
        logger.exception("Could not persist trace event")
