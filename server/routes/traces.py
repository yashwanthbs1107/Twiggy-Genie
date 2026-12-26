import json

from fastapi import APIRouter, Depends, HTTPException, Query

from server.db import db
from server.middleware import require_auth

traces_router = APIRouter()


def _decode(row):
    row["details"] = json.loads(row.get("details") or "{}")
    return row


@traces_router.get("")
def list_traces(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    trace_id: str | None = None,
    user=Depends(require_auth),
):
    if trace_id:
        rows = db.prepare("""
            SELECT * FROM trace_logs
            WHERE user_id = ? AND trace_id = ?
            ORDER BY created_at ASC, rowid ASC
            LIMIT ?
        """).all(user["id"], trace_id, limit)
    else:
        rows = db.prepare("""
            SELECT * FROM trace_logs
            WHERE user_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ? OFFSET ?
        """).all(user["id"], limit, offset)
    return {"items": [_decode(row) for row in rows], "limit": limit, "offset": offset}


@traces_router.get("/{trace_id}")
def get_trace(trace_id: str, user=Depends(require_auth)):
    rows = db.prepare("""
        SELECT * FROM trace_logs
        WHERE user_id = ? AND trace_id = ?
        ORDER BY created_at ASC, rowid ASC
    """).all(user["id"], trace_id)
    if not rows:
        raise HTTPException(status_code=404, detail="Trace not found")
    return {"trace_id": trace_id, "items": [_decode(row) for row in rows]}
