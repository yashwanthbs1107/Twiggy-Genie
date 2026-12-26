
from typing import Optional

from fastapi import APIRouter, Depends

from server.middleware import require_auth
from server.services.cart import (
    view_cart,
    add_to_cart,
    clear_cart,
    set_item_quantity,
)


cart_router = APIRouter()


# ---------------------------------------------------------
# GET /api/cart
# ---------------------------------------------------------

@cart_router.get("")
def get_cart(
    user=Depends(require_auth),
):
    return view_cart(user)


# ---------------------------------------------------------
# POST /api/cart/items
# ---------------------------------------------------------

@cart_router.post("/items")
def add_cart_item(
    body: dict,
    user=Depends(require_auth),
):
    dish_id = body.get("dish_id")
    qty = body.get("qty", 1)

    return add_to_cart(
        user,
        {
            "dish_id": dish_id,
            "qty": qty,
        },
    )


# ---------------------------------------------------------
# PATCH /api/cart/items/{id}
# ---------------------------------------------------------

@cart_router.patch("/items/{cart_item_id}")
def change_cart_item(
    cart_item_id: str,
    body: dict,
    user=Depends(require_auth),
):
    return set_item_quantity(user, cart_item_id, body.get("qty"))


# ---------------------------------------------------------
# DELETE /api/cart
# ---------------------------------------------------------

@cart_router.delete("")
def delete_cart(
    user=Depends(require_auth),
):
    return clear_cart(user)


# JavaScript compatibility alias
