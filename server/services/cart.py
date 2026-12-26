
from server.db import db, uid
from server.services.catalog import (
    get_dish_raw,
    get_restaurant_raw,
    row_to_dish,
)
from server.services.profile import check_dish_safety


# ---------------------------------------------------------
# Guardrail exception
# ---------------------------------------------------------

class GuardrailError(Exception):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


def get_or_create_cart(user_id):
    cart = db.prepare(
        "SELECT * FROM carts WHERE user_id = ?"
    ).get(user_id)

    if not cart:
        cart_id = uid("cart")

        db.prepare(
            "INSERT INTO carts (id, user_id) VALUES (?, ?)"
        ).run(cart_id, user_id)

        cart = db.prepare(
            "SELECT * FROM carts WHERE id = ?"
        ).get(cart_id)

    return cart


# ---------------------------------------------------------
# View cart
# ---------------------------------------------------------

def view_cart(user):
    cart = get_or_create_cart(user["id"])

    items = db.prepare("""
        SELECT
            ci.id AS cart_item_id,
            ci.qty,
            d.*
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        WHERE ci.cart_id = ?
        ORDER BY d.name, d.id
    """).all(cart["id"])

    line_items = []

    for row in items:
        dish = row_to_dish(row)

        line_items.append({
            "cart_item_id": row["cart_item_id"],
            "dish": dish,
            "qty": row["qty"],
            "line_total": dish["price"] * row["qty"],
        })

    total = sum(
        item["line_total"] for item in line_items
    )

    restaurant = (
        db.prepare(
            "SELECT * FROM restaurants WHERE id = ?"
        ).get(cart["restaurant_id"])
        if cart["restaurant_id"]
        else None
    )

    return {
        "cart_id": cart["id"],
        "restaurant_id": cart["restaurant_id"],
        "restaurant_name": (
            restaurant["name"] if restaurant else None
        ),
        "items": line_items,
        "total": total,
        "item_count": sum(
            item["qty"] for item in line_items
        ),
    }


# ---------------------------------------------------------
# Add to cart
# ---------------------------------------------------------

def add_to_cart(user, args):
    dish_id = args.get("dish_id")
    qty = args.get("qty", 1)

    if not dish_id:
        raise GuardrailError(
            "BAD_INPUT",
            "dish_id is required",
        )

    if (
        isinstance(qty, bool)
        or not isinstance(qty, int)
        or qty < 1
        or qty > 50
    ):
        raise GuardrailError(
            "BAD_INPUT",
            "qty must be an integer between 1 and 50",
        )

    dish_raw = get_dish_raw(dish_id)

    if not dish_raw:
        raise GuardrailError(
            "NOT_FOUND",
            f"No dish with id {dish_id}",
        )

    dish = row_to_dish(dish_raw)

    restaurant = get_restaurant_raw(
        dish_raw["restaurant_id"]
    )

    if not restaurant:
        raise GuardrailError(
            "NOT_FOUND",
            "Restaurant not found",
        )

    if not restaurant["is_open"]:
        raise GuardrailError(
            "RESTAURANT_CLOSED",
            f"{restaurant['name']} is currently closed "
            "and cannot take orders.",
        )

    if restaurant["city"] != user["city"]:
        raise GuardrailError(
            "WRONG_CITY",
            f"{restaurant['name']} is in {restaurant['city']}, "
            f"but your delivery city is {user['city']} — "
            "Twiggy can't deliver across cities.",
        )

    # Mandatory safety verification.
    # This check cannot be bypassed by the AI agent.
    safety = check_dish_safety(user, dish)

    if not safety["safe"]:
        raise GuardrailError(
            "UNSAFE_DISH",
            f'"{dish["name"]}" cannot be added: '
            f'{", ".join(safety["reasons"])}. '
            "This is blocked by Twiggy's safety rules, "
            "not a suggestion — pick a different dish.",
            {
                "dish": dish,
                "reasons": safety["reasons"],
            },
        )

    cart = get_or_create_cart(user["id"])

    # Single-restaurant cart:
    # Switching restaurants clears the previous restaurant's items.
    if (
        cart["restaurant_id"]
        and cart["restaurant_id"] != restaurant["id"]
    ):
        db.prepare(
            "DELETE FROM cart_items WHERE cart_id = ?"
        ).run(cart["id"])

        db.prepare("""
            UPDATE carts
            SET restaurant_id = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """).run(restaurant["id"], cart["id"])

    elif not cart["restaurant_id"]:
        db.prepare("""
            UPDATE carts
            SET restaurant_id = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """).run(restaurant["id"], cart["id"])

    existing = db.prepare("""
        SELECT *
        FROM cart_items
        WHERE cart_id = ? AND dish_id = ?
    """).get(cart["id"], dish_id)

    if existing:
        db.prepare("""
            UPDATE cart_items
            SET qty = qty + ?
            WHERE id = ?
        """).run(qty, existing["id"])

    else:
        db.prepare("""
            INSERT INTO cart_items
                (id, cart_id, dish_id, qty)
            VALUES (?, ?, ?, ?)
        """).run(
            uid("ci"),
            cart["id"],
            dish_id,
            qty,
        )

    db.prepare("""
        UPDATE carts
        SET updated_at = datetime('now')
        WHERE id = ?
    """).run(cart["id"])

    return view_cart(user)


# ---------------------------------------------------------
# Change quantity
# ---------------------------------------------------------

def set_item_quantity(user, cart_item_id, qty):
    """Set how many of a cart item there are; 0 removes it."""
    if not isinstance(qty, int) or isinstance(qty, bool) or not 0 <= qty <= 50:
        raise GuardrailError(
            "BAD_INPUT",
            "Please choose a quantity between 0 and 50.",
        )

    cart = get_or_create_cart(user["id"])

    if qty == 0:
        db.prepare(
            "DELETE FROM cart_items WHERE id = ? AND cart_id = ?"
        ).run(cart_item_id, cart["id"])
    else:
        db.prepare(
            "UPDATE cart_items SET qty = ? WHERE id = ? AND cart_id = ?"
        ).run(qty, cart_item_id, cart["id"])

    updated = view_cart(user)

    # An empty cart belongs to no restaurant.
    return updated if updated["items"] else clear_cart(user)


def set_dish_quantity(user, dish_id, qty):
    """The same, for Genie, which knows dishes but not cart item ids."""
    item = next(
        (i for i in view_cart(user)["items"] if i["dish"]["id"] == dish_id), None
    )

    if not item:
        raise GuardrailError(
            "NOT_IN_CART",
            "That dish is not in the cart. Use add_to_cart to add it.",
        )

    return set_item_quantity(user, item["cart_item_id"], qty)


# ---------------------------------------------------------
# Clear cart
# ---------------------------------------------------------

def clear_cart(user):
    cart = get_or_create_cart(user["id"])

    db.prepare(
        "DELETE FROM cart_items WHERE cart_id = ?"
    ).run(cart["id"])

    db.prepare("""
        UPDATE carts
        SET restaurant_id = NULL
        WHERE id = ?
    """).run(cart["id"])

    return view_cart(user)


CartGuardrailError = GuardrailError
