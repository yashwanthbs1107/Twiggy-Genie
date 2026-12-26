
import asyncio
import json
import time

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from server.middleware import require_auth
from server.services.orders import (
    preview_order,
    place_order,
    track_order,
    cancel_order,
    list_orders,
)


orders_router = APIRouter()

# Hosts end long requests (Vercel after 5 minutes). The website then opens a new one.
LONGEST_STREAM_SECONDS = 4 * 60


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_large_order: bool = False


# ---------------------------------------------------------
# POST /api/orders/preview
# ---------------------------------------------------------

@orders_router.post("/preview")
def preview(
    user=Depends(require_auth),
):
    return preview_order(user)


# ---------------------------------------------------------
# POST /api/orders
# ---------------------------------------------------------

@orders_router.post("", status_code=201)
def place(
    body: PlaceOrderRequest,
    user=Depends(require_auth),
):
    return place_order(
        user,
        {
            "confirmation_id": body.confirmation_id,
            "confirm_large_order": body.confirm_large_order,
        },
    )


# ---------------------------------------------------------
# GET /api/orders
# ---------------------------------------------------------

@orders_router.get("")
def orders_list(
    user=Depends(require_auth),
):
    return {
        "orders": list_orders(user),
    }


# ---------------------------------------------------------
# GET /api/orders/{id}
# ---------------------------------------------------------

@orders_router.get("/{order_id}")
def track(
    order_id: str,
    user=Depends(require_auth),
):
    return track_order(user, order_id)


# ---------------------------------------------------------
# GET /api/orders/{id}/updates
# ---------------------------------------------------------

@orders_router.get("/{order_id}/updates")
async def updates(
    order_id: str,
    user=Depends(require_auth),
):
    """Send the order now, and again each time its status changes."""
    first = await run_in_threadpool(track_order, user, order_id)

    async def events():
        order, sent_status = first, None
        end = time.monotonic() + LONGEST_STREAM_SECONDS

        while time.monotonic() < end:
            if order["status"] != sent_status:
                sent_status = order["status"]
                yield f"data: {json.dumps(order, ensure_ascii=False)}\n\n"
            else:
                # Keeps the connection open while nothing changes.
                yield ": waiting\n\n"

            if sent_status in ("DELIVERED", "CANCELLED"):
                return

            await asyncio.sleep(3)
            order = await run_in_threadpool(track_order, user, order_id)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------
# POST /api/orders/{id}/cancel
# ---------------------------------------------------------

@orders_router.post("/{order_id}/cancel")
def cancel(
    order_id: str,
    user=Depends(require_auth),
):
    return cancel_order(user, order_id)
