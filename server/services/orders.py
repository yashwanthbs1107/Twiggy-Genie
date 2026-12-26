
import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from server.db import db, uid
from server.services.cart import (
    view_cart,
    get_or_create_cart,
    GuardrailError,
)
from server.services.catalog import get_dish_raw, get_restaurant_raw, row_to_dish
from server.services.eta import (
    delivery_eta_minutes,
    compute_order_status,
)
from server.services.profile import BUDGET_HARD_CONFIRM_THRESHOLD, check_dish_safety


PREVIEW_TTL_MS = 5 * 60 * 1000


def _order_items(cart):
    return [
        {
            "dish_id": item["dish"]["id"],
            "name": item["dish"]["name"],
            "price": item["dish"]["price"],
            "qty": item["qty"],
        }
        for item in cart["items"]
    ]


def _check_still_allowed(user, restaurant, cart):
    """People can change their city, diet or allergies after filling the cart."""
    if restaurant["city"] != user["city"]:
        raise GuardrailError(
            "WRONG_CITY",
            f"{restaurant['name']} is in {restaurant['city']} and can't deliver to "
            f"{user['city']}. Please empty your cart and choose a place nearby.",
        )

    for item in cart["items"]:
        if not check_dish_safety(user, item["dish"])["safe"]:
            raise GuardrailError(
                "UNSAFE_DISH",
                f"{item['dish']['name']} doesn't fit your diet or allergies. "
                "Please remove it from your cart first.",
            )


def orders_on_the_way(user):
    """Orders that are neither delivered nor cancelled, newest first."""
    return [
        order
        for order in list_orders(user)
        if order["status"] not in ("DELIVERED", "CANCELLED")
    ]


def is_already_ordered(user, items):
    """Whether an order with exactly these dishes is still on its way."""
    def dishes(order_items):
        return sorted((item["dish_id"], item["qty"]) for item in order_items)

    return any(
        dishes(order["items"]) == dishes(items)
        for order in orders_on_the_way(user)
    )


def usual_dishes(user, limit=5):
    """What this person orders most, leaving out dishes that no longer suit them."""
    times = Counter()

    for order in list_orders(user):
        if order["status"] != "CANCELLED":
            times.update({item["dish_id"] for item in order["items"]})

    usual = []

    for dish_id, count in times.most_common():
        row = get_dish_raw(dish_id)
        restaurant = get_restaurant_raw(row["restaurant_id"]) if row else None

        if (
            not restaurant
            or not restaurant["is_open"]
            or restaurant["city"] != user["city"]
            or not check_dish_safety(user, row_to_dish(row))["safe"]
        ):
            continue

        usual.append({
            **row_to_dish(row),
            "restaurant_name": restaurant["name"],
            "times_ordered": count,
        })

    return usual[:limit]


# ---------------------------------------------------------
# Preview order
# ---------------------------------------------------------

def preview_order(user):
    cart = view_cart(user)

    if not cart["items"]:
        raise GuardrailError(
            "EMPTY_CART",
            "Your cart is empty — add something first.",
        )

    restaurant = get_restaurant_raw(cart["restaurant_id"])

    if not restaurant:
        raise GuardrailError(
            "NOT_FOUND",
            "Restaurant not found",
        )

    if not restaurant["is_open"]:
        raise GuardrailError(
            "RESTAURANT_CLOSED",
            f"{restaurant['name']} just closed — cannot place this order.",
        )

    _check_still_allowed(user, restaurant, cart)

    max_prep = max(
        item["dish"]["prep_minutes"]
        for item in cart["items"]
    )

    eta_minutes = delivery_eta_minutes(
        restaurant,
        max_prep,
        user["city"],
    )

    confirmation_id = uid("conf")

    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(milliseconds=PREVIEW_TTL_MS)
    ).isoformat()

    items_snapshot = _order_items(cart)

    db.prepare("""
        INSERT INTO order_previews (
            id,
            user_id,
            restaurant_id,
            items_json,
            total,
            eta_minutes,
            expires_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """).run(
        confirmation_id,
        user["id"],
        restaurant["id"],
        json.dumps(items_snapshot, ensure_ascii=False),
        cart["total"],
        eta_minutes,
        expires_at,
    )

    return {
        "confirmation_id": confirmation_id,
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant["name"],
        "items": items_snapshot,
        "total": cart["total"],
        "eta_minutes": eta_minutes,
        "expires_at": expires_at,
        "requires_budget_confirmation": (
            cart["total"] > BUDGET_HARD_CONFIRM_THRESHOLD
        ),
        "budget_threshold": BUDGET_HARD_CONFIRM_THRESHOLD,
        "already_ordered": is_already_ordered(user, items_snapshot),
        "usual_budget": user["budget"],
        "over_usual_budget": bool(user["budget"]) and cart["total"] > user["budget"],
    }


# ---------------------------------------------------------
# Place order
# ---------------------------------------------------------

def place_order(user, args):
    confirmation_id = args.get("confirmation_id")
    confirm_large_order = args.get(
        "confirm_large_order", False
    )

    if not confirmation_id:
        raise GuardrailError(
            "NO_CONFIRMATION",
            "place_order requires a confirmation_id "
            "from preview_order first.",
        )

    if not isinstance(confirm_large_order, bool):
        raise GuardrailError(
            "BAD_INPUT",
            "confirm_large_order must be a boolean.",
        )

    # The entire validation and placement operation is atomic.
    # The database transaction method is added to db.py below.
    with db.transaction():
        preview = db.prepare("""
            SELECT *
            FROM order_previews
            WHERE id = ?
        """).get(confirmation_id)

        if not preview:
            raise GuardrailError(
                "INVALID_CONFIRMATION",
                "That confirmation id does not exist.",
            )

        if preview["user_id"] != user["id"]:
            raise GuardrailError(
                "INVALID_CONFIRMATION",
                "That confirmation id does not belong to you.",
            )

        if preview["used"]:
            raise GuardrailError(
                "ALREADY_USED",
                "That confirmation id has already been used.",
            )

        expires_at = datetime.fromisoformat(
            preview["expires_at"].replace("Z", "+00:00")
        )

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(
                tzinfo=timezone.utc
            )

        if expires_at < datetime.now(timezone.utc):
            raise GuardrailError(
                "EXPIRED",
                "That confirmation id has expired — "
                "run preview_order again.",
            )

        if (
            preview["total"] > BUDGET_HARD_CONFIRM_THRESHOLD
            and not confirm_large_order
        ):
            raise GuardrailError(
                "NEEDS_BUDGET_CONFIRMATION",
                f"This order is ₹{preview['total']}, above the "
                f"₹{BUDGET_HARD_CONFIRM_THRESHOLD} threshold. "
                "Ask the user to explicitly confirm before "
                "calling place_order again with "
                "confirm_large_order=true.",
            )

        restaurant = get_restaurant_raw(
            preview["restaurant_id"]
        )

        if not restaurant or not restaurant["is_open"]:
            raise GuardrailError(
                "RESTAURANT_CLOSED",
                "Restaurant closed between preview "
                "and placing the order.",
            )

        cart = view_cart(user)

        # The cart is emptied by ordering, so this also stops an older preview
        # from ordering the same food again from another page or chat.
        if json.loads(preview["items_json"]) != _order_items(cart):
            raise GuardrailError(
                "CART_CHANGED",
                "Your cart has changed since this total was shown, so nothing "
                "was ordered. Please check your cart and order again.",
            )

        _check_still_allowed(user, restaurant, cart)

        order_id = uid("ord")

        db.prepare("""
            INSERT INTO orders (
                id,
                user_id,
                restaurant_id,
                items_json,
                total,
                eta_minutes,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'PLACED')
        """).run(
            order_id,
            user["id"],
            preview["restaurant_id"],
            preview["items_json"],
            preview["total"],
            preview["eta_minutes"],
        )

        # Mark the preview as used only once.
        update_result = db.prepare("""
            UPDATE order_previews
            SET used = 1
            WHERE id = ? AND used = 0
        """).run(confirmation_id)

        if update_result["changes"] != 1:
            raise GuardrailError(
                "ALREADY_USED",
                "That confirmation id has already been used.",
            )

        # Clear the cart that generated this order.
        cart = get_or_create_cart(user["id"])

        db.prepare("""
            DELETE FROM cart_items
            WHERE cart_id = ?
        """).run(cart["id"])

        db.prepare("""
            UPDATE carts
            SET restaurant_id = NULL,
                updated_at = datetime('now')
            WHERE id = ?
        """).run(cart["id"])

        order = db.prepare("""
            SELECT *
            FROM orders
            WHERE id = ?
        """).get(order_id)

    return hydrate_order(order)


# ---------------------------------------------------------
# Hydrate database order
# ---------------------------------------------------------

def hydrate_order(row):
    if not row:
        return None

    try:
        items = json.loads(row["items_json"])
    except (json.JSONDecodeError, TypeError):
        items = []

    restaurant = get_restaurant_raw(row["restaurant_id"])

    return {
        "id": row["id"],
        "order_id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "restaurant_name": restaurant["name"] if restaurant else None,
        "items": items,
        "total": row["total"],
        "eta_minutes": row["eta_minutes"],
        "status": compute_order_status(row),
        "placed_at": row["placed_at"],
        "cancelled_at": row["cancelled_at"] or None,
    }


# ---------------------------------------------------------
# Track order
# ---------------------------------------------------------

def track_order(user, order_id):
    row = db.prepare("""
        SELECT *
        FROM orders
        WHERE id = ? AND user_id = ?
    """).get(order_id, user["id"])

    if not row:
        raise GuardrailError(
            "NOT_FOUND",
            f"No order {order_id} for this user.",
        )

    return hydrate_order(row)


# ---------------------------------------------------------
# Cancel order
# ---------------------------------------------------------

def cancel_order(user, order_id):
    with db.transaction():
        row = db.prepare("""
            SELECT *
            FROM orders
            WHERE id = ? AND user_id = ?
        """).get(order_id, user["id"])

        if not row:
            raise GuardrailError(
                "NOT_FOUND",
                f"No order {order_id} for this user.",
            )

        current_status = compute_order_status(row)

        if current_status == "CANCELLED":
            return hydrate_order(row)

        if current_status in (
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ):
            raise GuardrailError(
                "TOO_LATE_TO_CANCEL",
                f"Order is already {current_status.replace('_', ' ').lower()} "
                "and can no longer be cancelled.",
            )

        db.prepare("""
            UPDATE orders
            SET status = 'CANCELLED',
                cancelled_at = datetime('now')
            WHERE id = ?
        """).run(order_id)

        updated_row = db.prepare("""
            SELECT *
            FROM orders
            WHERE id = ?
        """).get(order_id)

    return hydrate_order(updated_row)


# ---------------------------------------------------------
# List orders
# ---------------------------------------------------------

def list_orders(user):
    rows = db.prepare("""
        SELECT *
        FROM orders
        WHERE user_id = ?
        ORDER BY placed_at DESC
    """).all(user["id"])

    return [
        hydrate_order(row)
        for row in rows
    ]


# JavaScript compatibility aliases
previewOrder = preview_order
placeOrder = place_order
trackOrder = track_order
cancelOrder = cancel_order
listOrders = list_orders
hydrateOrder = hydrate_order
