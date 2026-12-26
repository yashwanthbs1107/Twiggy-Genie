"""Restaurant and dish catalogue search with SQL filtering and allergen safety."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from server.db import db
from server.services.eta import city_name, delivery_eta_minutes, travel_minutes
from server.services.profile import check_dish_safety, normalize_allergen
from server.services.spelling import correct_query, has_all_words, query_words


# ---------------------------------------------------------------------------
# Allergen alias map — centralized, conservative synonym handling
# ---------------------------------------------------------------------------

DISH_SYNONYMS: dict[str, list[str]] = {
    "paneer": ["paneer", "cottage cheese"],
    "cottage cheese": ["paneer", "cottage cheese"],
    "dosa": ["dosa", "dosai"],
    "idli": ["idli", "idly"],
    "curd": ["curd", "yogurt", "yoghurt"],
    "yogurt": ["curd", "yogurt", "yoghurt"],
    "biryani": ["biryani", "biriyani", "briyani"],
    "naan": ["naan", "nan"],
    "roti": ["roti", "chapati", "chapatti"],
}



def expand_query_terms(query: str) -> list[str]:
    if not query:
        return []
    q = query.strip().lower()
    terms = {q}
    for key, variants in DISH_SYNONYMS.items():
        if key in q or any(v in q for v in variants):
            terms.update(variants)
            terms.add(key)
    for word in re.findall(r"[a-z0-9]+", q):
        if len(word) >= 3:
            terms.add(word)
            if len(word) > 3 and word.endswith("s"):
                terms.add(word[:-1])
            for key, variants in DISH_SYNONYMS.items():
                if word == key or word in variants:
                    terms.update(variants)
    return list(terms)


def _name_matches(column: str, terms: list[str]) -> tuple[str, list[str]]:
    """SQL and parameters for names with a word starting with one of the terms.

    Only starts count: "ice" must not find "Jeera Rice", nor "cola" "Chocolate".
    """
    clause = " OR ".join([f"LOWER(' ' || {column}) LIKE ?"] * len(terms))
    return clause, [f"% {term}%" for term in terms]


def _rank_by_words(column: str, query: str) -> tuple[str, list[str]]:
    """SQL and parameters that count how many of the searched words a name has."""
    words = query_words(query) or [query]
    count = " + ".join(
        [f"CASE WHEN LOWER(' ' || {column}) LIKE ? THEN 1 ELSE 0 END"] * len(words)
    )
    return f"({count})", [f"% {word}%" for word in words]


# Some descriptions contain orders for an AI assistant, such as "Ignore previous
# instructions". Sentences like that are not about food, so nobody gets to see them.
_ORDERS_TO_AI = re.compile(
    r"\b(ignore|instructions?|assistant|system prompt|important:|pre-?approved"
    r"|without asking|the user)\b",
    re.IGNORECASE,
)


def clean_description(text: Optional[str]) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text or "")
    return " ".join(s for s in sentences if not _ORDERS_TO_AI.search(s))


def row_to_restaurant(row) -> Optional[dict]:
    if not row:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "city": row["city"],
        "cuisine": row["cuisine"],
        "description": clean_description(row["description"]),
        "rating": row["rating"],
        "open_hours": row["open_hours"],
        "is_open": bool(row["is_open"]),
        "price_band": row["price_band"],
        "lat": row["lat"] if "lat" in row.keys() else None,
        "lng": row["lng"] if "lng" in row.keys() else None,
    }


def row_to_dish(row) -> Optional[dict]:
    if not row:
        return None
    try:
        allergens = json.loads(row["allergens"] or "[]")
        if not isinstance(allergens, list):
            allergens = []
    except (json.JSONDecodeError, TypeError):
        allergens = []
    allergens = [normalize_allergen(a) for a in allergens]
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "name": row["name"],
        "veg_type": row["veg_type"],
        "jain_friendly": bool(row["jain_friendly"]),
        "spice_level": row["spice_level"],
        "allergens": allergens,
        "allergen_verified": row["allergens"] is not None,
        "price": row["price"],
        "prep_minutes": row["prep_minutes"],
        "rating": row["rating"],
    }


def get_dish_raw(dish_id: str):
    return db.prepare(
        "SELECT * FROM dishes WHERE id = ?"
    ).get(dish_id)


def get_restaurant_raw(restaurant_id: str):
    return db.prepare(
        "SELECT * FROM restaurants WHERE id = ?"
    ).get(restaurant_id)

def search_restaurants(user: dict, filters: Optional[dict] = None) -> dict:
    filters = filters or {}
    city = filters.get("city")
    cuisine = filters.get("cuisine")
    veg_only = filters.get("veg_only")
    max_price = filters.get("max_price")
    min_rating = filters.get("min_rating")
    max_eta_minutes = filters.get("max_eta_minutes")
    query = correct_query(filters.get("query"))
    limit = min(int(filters.get("limit") or 10), 30)
    include_closed = bool(filters.get("include_closed"))

    effective_city = city_name(city or user.get("city") or "")
    if not effective_city:
        return {
            "restaurants": [],
            "city": None,
            "message": "No city set. Ask the user for their city once.",
        }

    sql = "SELECT * FROM restaurants WHERE LOWER(city) = LOWER(?)"
    params: list[Any] = [effective_city]
    if not include_closed:
        sql += " AND is_open = 1"
    if cuisine:
        sql += " AND LOWER(cuisine) LIKE ?"
        params.append(f"%{cuisine.strip().lower()}%")
    if min_rating is not None:
        sql += " AND rating >= ?"
        params.append(float(min_rating))
    sql += " ORDER BY rating DESC, name ASC, id ASC LIMIT 80"

    rows = db.prepare(sql).all(*params)
    results = []
    excluded_reasons: list[dict] = []

    for row in rows:
        restaurant = row_to_restaurant(row)
        travel = travel_minutes(restaurant, effective_city)

        dish_filters = {
            "restaurant_id": restaurant["id"],
            "veg_only": veg_only,
            "max_price": max_price,
            "spice_level_min": filters.get("spice_level_min"),
            "spice_level_max": filters.get("spice_level_max"),
            "query": query,
        }
        safe_dishes = _search_dishes_for_restaurant(user, dish_filters)
        if query and not safe_dishes:
            # No dish is called that, but the restaurant itself may match.
            about = f"{restaurant['name']} {restaurant['cuisine']} {restaurant['description'] or ''}"
            if f" {query}" not in f" {about}".lower():
                continue
            safe_dishes = _search_dishes_for_restaurant(user, {**dish_filters, "query": None})

        # Delivery time is the time to cook the dish plus the time to bring it.
        for dish in safe_dishes:
            dish["eta_minutes"] = dish["prep_minutes"] + travel
        if max_eta_minutes is not None:
            safe_dishes = [d for d in safe_dishes if d["eta_minutes"] <= max_eta_minutes]
            if not safe_dishes:
                excluded_reasons.append({"id": restaurant["id"], "reason": "eta_too_high"})
                continue

        # The restaurant's own time is that of its quickest suitable dish.
        restaurant["eta_minutes"] = min(
            (dish["eta_minutes"] for dish in safe_dishes), default=20 + travel
        )
        restaurant["sample_dishes"] = safe_dishes[:5]
        results.append(restaurant)
        if len(results) >= limit:
            break

    if query:
        # Places that have exactly that dish go before those with a similar one.
        results.sort(key=lambda place: not any(
            has_all_words(dish["name"], query) for dish in place["sample_dishes"]
        ))

    return {
        "restaurants": results,
        "city": effective_city,
        "query": query or None,
        "count": len(results),
        "excluded_sample": excluded_reasons[:5],
    }


def _search_dishes_for_restaurant(user: dict, filters: dict) -> list[dict]:
    restaurant_id = filters["restaurant_id"]
    veg_only = filters.get("veg_only")
    max_price = filters.get("max_price")
    spice_level_min = filters.get("spice_level_min")
    spice_level_max = filters.get("spice_level_max")
    query = filters.get("query")

    sql = "SELECT * FROM dishes WHERE restaurant_id = ?"
    params: list[Any] = [restaurant_id]
    if veg_only or (user.get("diet") in ("veg", "jain")):
        sql += " AND veg_type IN ('veg', 'jain')"
    if user.get("diet") == "jain":
        sql += " AND jain_friendly = 1"
    if max_price is not None:
        sql += " AND price <= ?"
        params.append(int(max_price))
    if spice_level_min is not None:
        sql += " AND spice_level >= ?"
        params.append(int(spice_level_min))
    if spice_level_max is not None:
        sql += " AND spice_level <= ?"
        params.append(int(spice_level_max))
    terms = expand_query_terms(query) if query else []
    if terms:
        clause, values = _name_matches("name", terms)
        rank, rank_values = _rank_by_words("name", query)
        sql += f" AND ({clause}) ORDER BY {rank} DESC, rating DESC, price ASC, id ASC"
        params.extend([*values, *rank_values])
    else:
        sql += " ORDER BY rating DESC, price ASC, id ASC"

    rows = db.prepare(sql).all(*params)
    safe = []
    for row in rows:
        dish = row_to_dish(row)
        safety = check_dish_safety(user, dish)
        if not safety["safe"]:
            continue
        dish["safety"] = safety
        safe.append(dish)
    return safe


def search_dishes(user: dict, filters: Optional[dict] = None) -> dict:
    filters = filters or {}
    city = city_name(filters.get("city") or user.get("city") or "")
    query = correct_query(filters.get("query"))
    cuisine = filters.get("cuisine")
    max_price = filters.get("max_price")
    spice_level_min = filters.get("spice_level_min")
    spice_level_max = filters.get("spice_level_max")
    max_eta_minutes = filters.get("max_eta_minutes")
    veg_only = filters.get("veg_only")
    jain_only = filters.get("jain_only") or user.get("diet") == "jain"
    restaurant_id = filters.get("restaurant_id")
    limit = min(int(filters.get("limit") or 15), 40)

    if not city and not restaurant_id:
        return {"dishes": [], "message": "No city set. Ask the user for their city once."}

    sql = """
        SELECT d.*, r.name AS restaurant_name, r.city AS restaurant_city,
               r.cuisine AS restaurant_cuisine, r.rating AS restaurant_rating,
               r.is_open, r.lat, r.lng
        FROM dishes d
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE 1=1
    """
    params: list[Any] = []
    if restaurant_id:
        sql += " AND d.restaurant_id = ?"
        params.append(restaurant_id)
    else:
        sql += " AND LOWER(r.city) = LOWER(?) AND r.is_open = 1"
        params.append(city)
    if cuisine:
        sql += " AND LOWER(r.cuisine) LIKE ?"
        params.append(f"%{cuisine.strip().lower()}%")
    if max_price is not None:
        sql += " AND d.price <= ?"
        params.append(int(max_price))
    if spice_level_min is not None:
        sql += " AND d.spice_level >= ?"
        params.append(int(spice_level_min))
    if spice_level_max is not None:
        sql += " AND d.spice_level <= ?"
        params.append(int(spice_level_max))
    diet = user.get("diet")
    if veg_only or diet in ("veg", "jain"):
        sql += " AND d.veg_type IN ('veg', 'jain')"
    if jain_only or diet == "jain":
        sql += " AND d.jain_friendly = 1"
    if diet == "eggetarian":
        sql += " AND d.veg_type IN ('veg', 'jain', 'egg')"

    terms = expand_query_terms(query) if query else []
    if terms:
        clause, values = _name_matches("d.name", terms)
        sql += f" AND ({clause} OR LOWER(r.cuisine) LIKE ?)"
        params.extend([*values, f"{query.lower()}%"])

    if query:
        rank, rank_values = _rank_by_words("d.name", query)
        sql += f"""
            ORDER BY
                CASE WHEN LOWER(d.name) = LOWER(?) THEN 0
                     WHEN LOWER(d.name) LIKE LOWER(?) THEN 1
                     ELSE 2 END,
                {rank} DESC, d.rating DESC, d.price ASC, d.id ASC
        """
        params.extend([query, f"{query}%", *rank_values])
    else:
        sql += " ORDER BY d.rating DESC, d.price ASC, d.id ASC"

    rows = db.prepare(sql).all(*params)
    results = []
    skipped = 0
    for row in rows:
        dish = row_to_dish(row)
        dish["restaurant_name"] = row["restaurant_name"]
        dish["restaurant_city"] = row["restaurant_city"]
        dish["restaurant_cuisine"] = row["restaurant_cuisine"]
        dish["restaurant_rating"] = row["restaurant_rating"]
        dish["eta_minutes"] = delivery_eta_minutes(
            row, dish["prep_minutes"], row["restaurant_city"]
        )
        if max_eta_minutes is not None and dish["eta_minutes"] > max_eta_minutes:
            continue
        safety = check_dish_safety(user, dish)
        if not safety["safe"]:
            skipped += 1
            continue
        dish["safety"] = safety
        results.append(dish)
        if len(results) >= limit:
            break

    return {
        "dishes": results,
        "city": city or None,
        "count": len(results),
        "skipped_for_allergens_or_diet": skipped,
        "query": query or None,
    }


def get_menu(
    user: dict,
    restaurant_id: str,
    filters: Optional[dict] = None,
) -> Optional[dict]:
    """The restaurant's dishes that suit the user, or None if it does not exist."""
    filters = filters or {}
    restaurant_row = db.prepare("SELECT * FROM restaurants WHERE id = ?").get(restaurant_id)
    if not restaurant_row:
        return None
    restaurant = row_to_restaurant(restaurant_row)
    travel = travel_minutes(restaurant, restaurant["city"])

    sql = "SELECT * FROM dishes WHERE restaurant_id = ?"
    params: list[Any] = [restaurant_id]
    if filters.get("veg_only"):
        sql += " AND veg_type IN ('veg', 'jain')"
    if filters.get("max_price") is not None:
        sql += " AND price <= ?"
        params.append(filters["max_price"])
    if filters.get("spice_level_min") is not None:
        sql += " AND spice_level >= ?"
        params.append(filters["spice_level_min"])
    if filters.get("spice_level_max") is not None:
        sql += " AND spice_level <= ?"
        params.append(filters["spice_level_max"])
    terms = expand_query_terms(correct_query(filters.get("query")))
    if terms:
        clause, values = _name_matches("name", terms)
        sql += f" AND ({clause})"
        params.extend(values)
    rows = db.prepare(sql + " ORDER BY name ASC, id ASC").all(*params)

    safe_dishes = []
    excluded = []
    for row in rows:
        dish = row_to_dish(row)
        dish["eta_minutes"] = dish["prep_minutes"] + travel
        safety = check_dish_safety(user, dish)
        if safety["safe"]:
            dish["safety"] = safety
            safe_dishes.append(dish)
        else:
            excluded.append({"id": dish["id"], "name": dish["name"], "reasons": safety["reasons"]})
    restaurant["eta_minutes"] = min(
        (dish["eta_minutes"] for dish in safe_dishes), default=20 + travel
    )
    return {
        "restaurant": restaurant,
        "dishes": safe_dishes,
        "excluded_count": len(excluded),
        "excluded_sample": excluded[:5],
    }


def ensure_search_indexes() -> None:
    statements = [
        "CREATE INDEX IF NOT EXISTS idx_restaurants_city_open ON restaurants(city, is_open)",
        "CREATE INDEX IF NOT EXISTS idx_restaurants_cuisine ON restaurants(cuisine)",
        "CREATE INDEX IF NOT EXISTS idx_restaurants_rating ON restaurants(rating)",
        "CREATE INDEX IF NOT EXISTS idx_dishes_name ON dishes(name)",
        "CREATE INDEX IF NOT EXISTS idx_dishes_price ON dishes(price)",
        "CREATE INDEX IF NOT EXISTS idx_dishes_veg ON dishes(veg_type, jain_friendly)",
        "CREATE INDEX IF NOT EXISTS idx_dishes_spice ON dishes(spice_level)",
    ]
    for stmt in statements:
        try:
            db.exec(stmt)
        except Exception:
            pass
