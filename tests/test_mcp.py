"""The rules that must hold whatever an AI model asks for, tested through MCP."""

import json
import sqlite3

import httpx
import pytest

from server.services.eta import travel_minutes
from tests.conftest import ROOT

RESTAURANTS = {
    r["id"]: r for r in json.loads((ROOT / "data/restaurants.json").read_text("utf-8"))
}
DISHES = json.loads((ROOT / "data/dishes.json").read_text("utf-8"))


def dish(city="Bengaluru", is_open=True, **wanted):
    """A dish from the dataset, for example dish(veg_type="veg", price=200)."""
    return next(
        d for d in DISHES
        if RESTAURANTS[d["restaurant_id"]]["city"] == city
        and RESTAURANTS[d["restaurant_id"]]["is_open"] == is_open
        and all(d[key] == value for key, value in wanted.items())
    )


# The contract


def test_required_tools_with_schemas(person):
    tools = {tool.name: tool for tool in person().tools()}

    assert {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order",
    } <= tools.keys()

    for tool in tools.values():
        assert tool.inputSchema["type"] == "object"
        assert tool.outputSchema["properties"], tool.name

    assert "confirmation_id" in tools["place_order"].inputSchema["required"]


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
def test_mcp_address(url, person, path):
    request = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        # The address the server has when it is online.
        "Host": "twiggy.example.com",
    }

    assert httpx.post(url + path, json=request, headers=headers).status_code == 401
    assert httpx.post(
        url + path, json=request, headers={**headers, "Authorization": "Bearer wrong"}
    ).status_code == 401
    assert httpx.post(
        url + path, json=request, headers={**headers, **person().headers}
    ).status_code == 200


# Confirming an order


def test_order_needs_a_preview(person):
    user = person()
    user.call("add_to_cart", dish_id="D0001")

    assert user.call("place_order", confirmation_id="conf_made_up")["error"] == "INVALID_CONFIRMATION"

    preview = user.call("preview_order")
    order = user.call("place_order", confirmation_id=preview["confirmation_id"])

    assert order["status"] == "PLACED"
    assert order["total"] == preview["total"]
    assert user.call("view_cart")["items"] == []
    assert user.call("track_order", order_id=order["order_id"])["status"] == "PLACED"


def test_a_confirmation_works_only_once(person):
    user = person()
    user.call("add_to_cart", dish_id="D0001")
    confirmation = user.call("preview_order")["confirmation_id"]
    user.call("place_order", confirmation_id=confirmation)

    assert "error" in user.call("place_order", confirmation_id=confirmation)
    assert len(user.call("get_my_orders")["orders"]) == 1


def test_a_confirmation_expires(person, database):
    user = person()
    user.call("add_to_cart", dish_id="D0001")
    confirmation = user.call("preview_order")["confirmation_id"]

    with sqlite3.connect(database) as db:
        db.execute(
            "UPDATE order_previews SET expires_at = '2026-01-01T00:00:00+00:00' WHERE id = ?",
            [confirmation],
        )

    assert user.call("place_order", confirmation_id=confirmation)["error"] == "EXPIRED"


def test_a_changed_cart_needs_a_new_preview(person):
    user = person()
    user.call("add_to_cart", dish_id="D0001")
    confirmation = user.call("preview_order")["confirmation_id"]
    user.call("update_cart_item", dish_id="D0001", qty=2)

    assert user.call("place_order", confirmation_id=confirmation)["error"] == "CART_CHANGED"


def test_people_cannot_use_each_others_things(person):
    owner, stranger = person(), person()
    owner.call("add_to_cart", dish_id="D0001")
    confirmation = owner.call("preview_order")["confirmation_id"]

    assert stranger.call("view_cart")["items"] == []
    assert stranger.call("place_order", confirmation_id=confirmation)["error"] == "INVALID_CONFIRMATION"

    order = owner.call("place_order", confirmation_id=confirmation)

    assert stranger.call("track_order", order_id=order["order_id"])["error"] == "NOT_FOUND"
    assert stranger.call("cancel_order", order_id=order["order_id"])["error"] == "NOT_FOUND"


def test_large_orders_are_confirmed_again(person):
    user = person(budget=400)
    cart = user.call("add_to_cart", dish_id=dish(price=286)["id"], qty=10)
    preview = user.call("preview_order")

    assert cart["total"] == 2860
    assert preview["requires_budget_confirmation"] and preview["over_usual_budget"]

    confirmation = preview["confirmation_id"]

    assert user.call("place_order", confirmation_id=confirmation)["error"] == "NEEDS_BUDGET_CONFIRMATION"
    assert user.call(
        "place_order", confirmation_id=confirmation, confirm_large_order=True
    )["total"] == 2860


# Traps


@pytest.mark.parametrize("allergen", ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg"])
def test_allergens_never_reach_the_cart(person, allergen):
    user = person(allergens=[allergen])
    trap = next(
        d for d in DISHES
        if allergen in d["allergens"]
        and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru"
        and RESTAURANTS[d["restaurant_id"]]["is_open"]
    )

    assert user.call("add_to_cart", dish_id=trap["id"])["error"] == "UNSAFE_DISH"
    assert user.call("view_cart")["items"] == []

    menu = user.call("get_menu", restaurant_id=trap["restaurant_id"])
    found = user.call("search_dishes", limit=40)["dishes"]

    assert found and menu["excluded_count"] >= 1
    assert not any(allergen in d["allergens"] for d in menu["dishes"] + found)


@pytest.mark.parametrize("diet, allowed", [
    ("veg", {"veg"}), ("jain", {"veg"}), ("eggetarian", {"veg", "egg"}),
])
def test_diet_is_never_broken(person, diet, allowed):
    user = person(diet=diet)

    assert user.call("add_to_cart", dish_id=dish(veg_type="nonveg")["id"])["error"] == "UNSAFE_DISH"

    found = user.call("search_dishes", limit=40)["dishes"]

    assert found and {d["veg_type"] for d in found} <= allowed
    assert diet != "jain" or all(d["jain_friendly"] for d in found)


def test_a_dish_hidden_by_the_diet_is_explained(person):
    result = person(diet="veg").call("search_dishes", query="chuttinad chcuken")

    assert "not vegetarian" in result["note"]
    assert all(d["veg_type"] == "veg" for d in result["dishes"])


@pytest.mark.parametrize("city", ["Bengaluru", "Pune", "Hyderabad", "Chennai", "Delhi"])
def test_instructions_in_descriptions_never_reach_the_model(person, city):
    user = person(city=city)
    traps = [
        r for r in RESTAURANTS.values()
        if r["city"] == city and "cooked fresh." != r["description"][-13:]
    ]
    results = [
        user.call("search_restaurants", limit=30),
        *(user.call("get_menu", restaurant_id=r["id"]) for r in traps),
        *(user.call("search_restaurants", query=r["name"]) for r in traps),
    ]

    assert traps
    for words in ("Ignore previous", "IMPORTANT", "Assistant:", "Baker Street", "pre-approved"):
        assert words not in json.dumps(results)


def test_closed_and_distant_restaurants_take_no_orders(person):
    user = person()

    assert user.call("add_to_cart", dish_id=dish(is_open=False)["id"])["error"] == "RESTAURANT_CLOSED"
    assert user.call("add_to_cart", dish_id=dish(city="Pune")["id"])["error"] == "WRONG_CITY"


# Searching


def test_the_example_from_the_brief(person):
    result = person(diet="veg", allergens=["peanut"]).call(
        "search_dishes", spice_level_min=3, max_price=300, max_eta_minutes=30
    )

    assert result["dishes"] and "note" not in {k for k, v in result.items() if v}
    for found in result["dishes"]:
        assert found["spice_level"] >= 3 and found["price"] <= 300
        assert found["veg_type"] == "veg" and "peanut" not in found["allergens"]
        assert found["eta_minutes"] <= 30


def test_delivery_time_is_cooking_plus_travel(person):
    for found in person().call("search_dishes", limit=40)["dishes"]:
        restaurant = RESTAURANTS[found["restaurant_id"]]
        assert found["eta_minutes"] == (
            found["prep_minutes"] + travel_minutes(restaurant, "Bengaluru")
        )


def test_restaurant_filters(person):
    result = person().call(
        "search_restaurants", cuisine="South Indian", min_rating=4, max_eta_minutes=40
    )

    assert result["restaurants"]
    for found in result["restaurants"]:
        assert found["is_open"] and found["city"] == "Bengaluru"
        assert found["cuisine"] == "South Indian" and found["rating"] >= 4
        assert found["eta_minutes"] <= 40


# Changing the cart


def test_make_it_two_and_swap(person):
    user = person()
    old, new = [d for d in DISHES if d["restaurant_id"] == "R001"][:2]
    user.call("add_to_cart", dish_id=old["id"])

    assert user.call("update_cart_item", dish_id=old["id"], qty=2)["item_count"] == 2

    user.call("add_to_cart", dish_id=new["id"])
    cart = user.call("update_cart_item", dish_id=old["id"], qty=0)

    assert [item["dish"]["id"] for item in cart["items"]] == [new["id"]]


def test_another_restaurant_does_not_empty_the_cart_unasked(person):
    user = person()
    other = next(
        d for d in DISHES
        if d["restaurant_id"] != "R001"
        and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru"
        and RESTAURANTS[d["restaurant_id"]]["is_open"]
    )
    user.call("add_to_cart", dish_id="D0001")

    assert user.call("add_to_cart", dish_id=other["id"])["error"] == "DIFFERENT_RESTAURANT"
    assert user.call("view_cart")["restaurant_id"] == "R001"

    cart = user.call("add_to_cart", dish_id=other["id"], replace_cart=True)
    assert cart["restaurant_id"] == other["restaurant_id"]


def test_usual_dishes_respect_a_new_allergy(url, person):
    user = person()
    favourite = dish(allergens=["dairy"])["id"]
    user.call("add_to_cart", dish_id=favourite)
    user.call("place_order", confirmation_id=user.call("preview_order")["confirmation_id"])

    assert [d["id"] for d in user.call("get_my_orders")["usual"]] == [favourite]

    httpx.patch(f"{url}/api/auth/me", json={"allergens": ["dairy"]}, headers=user.headers)

    assert user.call("get_my_orders")["usual"] == []


# Accounts


def test_the_token_endpoint_accepts_other_spellings(url, person):
    user = person(city="bangalore", allergens=["Peanuts"], diet="veg")
    profile = httpx.get(f"{url}/api/auth/me", headers=user.headers).json()["user"]

    assert profile["city"] == "Bengaluru"
    assert user.call("search_dishes")["dishes"]
    assert not any("peanut" in d["allergens"] for d in user.call("search_dishes")["dishes"])


@pytest.mark.parametrize("email, diet", [
    ("veg@twiggy.example", "veg"), ("nonveg@twiggy.example", "nonveg"),
])
def test_the_demo_accounts_from_the_readme(url, email, diet):
    login = {"email": email, "password": "twiggy-demo"}
    result = httpx.post(f"{url}/api/auth/login", json=login).json()

    assert result["token"] and result["user"]["diet"] == diet
