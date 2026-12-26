
import json
import asyncio
import logging
import time
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse, JSONResponse

from agent.gemini_agent import run_agent_turn
from agent.models import FreeLimitReached, model_keys
from server.services import conversations
from server.services.auth import verify_token
from server.services.tracing import log_trace_event

logger = logging.getLogger(__name__)

chat_router = APIRouter()
router = chat_router


def authenticate(body):
    token = body.get("token")

    if not isinstance(token, str) or not token.strip():
        return None, JSONResponse(
            status_code=401,
            content={"error": "Missing Twiggy auth token."},
        )

    user_id = verify_token(token)

    if not user_id:
        return None, JSONResponse(
            status_code=401,
            content={"error": "Invalid or expired authentication token."},
        )

    return (token, user_id), None


@chat_router.post("/api/chat")
async def chat(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid JSON request."},
        )

    if not isinstance(body, dict):
        return JSONResponse(
            status_code=400,
            content={"error": "Request body must be a JSON object."},
        )

    auth, error = authenticate(body)
    if error:
        return error

    token, user_id = auth

    message = body.get("message")
    session_id = body.get("session_id")

    if not isinstance(message, str) or not message.strip():
        return JSONResponse(
            status_code=400,
            content={"error": "Empty message."},
        )

    if session_id is not None and (
        not isinstance(session_id, str) or not session_id.strip()
    ):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid session ID."},
        )

    if not model_keys():
        return JSONResponse(
            status_code=500,
            content={"error": "Server is missing a key for the AI model."},
        )

    message = message.strip()

    # A chat without a session ID is new: save it and tell the client its ID.
    # Sessions that are not saved conversations still work, but are not stored.
    is_new_conversation = session_id is None

    if is_new_conversation:
        session_id = conversations.create_conversation(user_id)["id"]

    current_session = f"{user_id}:{session_id}"
    history = conversations.load_memory(user_id, session_id)

    if not history:
        # Chats from before Genie's memory was saved still have their messages.
        history = [
            {"role": saved["role"], "content": saved["content"]}
            for saved in conversations.get_messages(user_id, session_id)[-20:]
            if saved["role"] in ("user", "assistant")
        ]

    conversations.add_message(user_id, session_id, "user", message)

    trace_id = uuid.uuid4().hex
    request_started = time.time()

    log_trace_event(
        trace_id,
        component="backend",
        event_type="request",
        event_name="chat.started",
        session_id=current_session,
        user_id=user_id,
        details={"input_chars": len(message)},
        status="started",
    )

    async def event_stream():
        queue = asyncio.Queue()

        if is_new_conversation:
            queue.put_nowait({"type": "conversation", "id": session_id})

        async def produce_events():
            try:
                def handle_agent_event(event):
                    event_type = str(event.get("type", "unknown"))

                    # A reply arrives in many small pieces, so they are not logged.
                    if event_type in ("text", "text_reset"):
                        queue.put_nowait({**event, "trace_id": trace_id})
                        return

                    details = {}
                    status = "info"

                    if event_type == "model_selected":
                        details["model"] = event.get("model", "")

                    elif event_type == "model_status":
                        details["status_text_chars"] = len(
                            str(event.get("message", ""))
                        )

                    elif event_type == "tool_call":
                        details["tool_name"] = event.get("name", "")
                        args = event.get("args") or {}
                        details["argument_keys"] = (
                            list(args.keys()) if isinstance(args, dict) else []
                        )
                        status = "started"

                    elif event_type == "tool_result":
                        details["tool_name"] = event.get("name", "")
                        details["is_error"] = bool(event.get("isError"))
                        result_data = event.get("data") or {}
                        details["result_keys"] = (
                            list(result_data.keys())
                            if isinstance(result_data, dict)
                            else []
                        )
                        status = "error" if event.get("isError") else "success"

                    elif event_type == "done":
                        details["text_length"] = len(str(event.get("text", "")))
                        details["tool_calls"] = int(
                            event.get("toolCalls", 0) or 0
                        )
                        details["elapsed_ms"] = int(
                            event.get("elapsedMs", 0) or 0
                        )
                        status = "success"

                    log_trace_event(
                        trace_id,
                        component="agent",
                        event_type=event_type,
                        event_name=f"agent.{event_type}",
                        session_id=current_session,
                        user_id=user_id,
                        details=details,
                        status=status,
                        duration_ms=details.get("elapsed_ms"),
                    )

                    safe_event = dict(event)
                    safe_event["trace_id"] = trace_id
                    queue.put_nowait(safe_event)

                result = await run_agent_turn(
                    token=token,
                    history=history,
                    user_message=message,
                    on_event=handle_agent_event,
                )

                conversations.save_memory(user_id, session_id, result["messages"])
                conversations.add_message(
                    user_id, session_id, "assistant", result["text"]
                )

                log_trace_event(
                    trace_id,
                    component="backend",
                    event_type="request",
                    event_name="chat.completed",
                    session_id=current_session,
                    user_id=user_id,
                    status="success",
                    duration_ms=int(
                        (time.time() - request_started) * 1000
                    ),
                )

            except Exception as err:
                error_event = {
                    "type": "error",
                    "message": (
                        "Genie is having trouble answering right now. "
                        "Please try again in a moment."
                    ),
                    "trace_id": trace_id,
                }

                if isinstance(err, FreeLimitReached):
                    logger.warning("%s", err)
                    error_event["message"] = (
                        "Genie has reached its limit for now. "
                        "Please try again later."
                    )
                    error_event["retry_at"] = err.reset_at_ms
                else:
                    logger.exception("Agent error")

                log_trace_event(
                    trace_id,
                    component="agent",
                    event_type="error",
                    event_name="chat.failed",
                    session_id=current_session,
                    user_id=user_id,
                    details={"error_type": type(err).__name__},
                    status="error",
                    duration_ms=int(
                        (time.time() - request_started) * 1000
                    ),
                )

                queue.put_nowait(error_event)

            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(produce_events())

        try:
            while True:
                event = await queue.get()

                if event is None:
                    break

                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        finally:
            if not task.done():
                task.cancel()

            try:
                await task
            except asyncio.CancelledError:
                pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@chat_router.post("/api/chat/reset")
async def reset_chat(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid JSON request."},
        )

    if not isinstance(body, dict):
        return JSONResponse(
            status_code=400,
            content={"error": "Request body must be a JSON object."},
        )

    auth, error = authenticate(body)
    if error:
        return error

    _, user_id = auth
    session_id = body.get("session_id")

    if not isinstance(session_id, str) or not session_id.strip():
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid session ID."},
        )

    conversations.clear_memory(user_id, session_id)

    return JSONResponse({"ok": True})
