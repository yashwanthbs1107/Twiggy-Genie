"""Authenticated conversation history API."""

from fastapi import APIRouter, Depends, HTTPException

from server.middleware import require_auth
from server.services import conversations as conv_svc

conversations_router = APIRouter(prefix="/conversations", tags=["conversations"])


@conversations_router.get("")
def list_conversations(user=Depends(require_auth)):
    return {"conversations": conv_svc.list_conversations(user["id"])}


@conversations_router.post("", status_code=201)
def create_conversation(body: dict = None, user=Depends(require_auth)):
    body = body or {}
    title = (body.get("title") or "New chat")[:120]
    return conv_svc.create_conversation(user["id"], title)


@conversations_router.get("/{conversation_id}")
def get_conversation(conversation_id: str, user=Depends(require_auth)):
    conv = conv_svc.get_conversation(user["id"], conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = conv_svc.get_messages(user["id"], conversation_id)
    return {"conversation": conv, "messages": messages}


@conversations_router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, user=Depends(require_auth)):
    ok = conv_svc.delete_conversation(user["id"], conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}


@conversations_router.post("/{conversation_id}/messages")
def add_message(conversation_id: str, body: dict = None, user=Depends(require_auth)):
    body = body or {}
    role = body.get("role") or "user"
    content = body.get("content") or ""
    if role not in ("user", "assistant", "system", "tool"):
        raise HTTPException(status_code=400, detail="Invalid role")
    msg = conv_svc.add_message(user["id"], conversation_id, role, content)
    if not msg:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"message": msg}
