
import json


ALLERGEN_ALIASES = {
    "peanut": "peanut", "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "tree_nut": "tree_nut", "tree nut": "tree_nut", "tree nuts": "tree_nut", "treenut": "tree_nut",
    "cashew": "tree_nut", "almond": "tree_nut", "walnut": "tree_nut", "pistachio": "tree_nut",
    "dairy": "dairy", "milk": "dairy", "lactose": "dairy", "cheese": "dairy",
    "curd": "dairy", "yogurt": "dairy", "yoghurt": "dairy", "butter": "dairy", "ghee": "dairy",
    "gluten": "gluten", "wheat": "gluten", "egg": "egg", "eggs": "egg",
    "soy": "soy", "soya": "soy", "shellfish": "shellfish", "shrimp": "shellfish",
    "prawn": "shellfish", "fish": "fish", "sesame": "sesame", "mustard": "mustard",
}

def normalize_allergen(term: str) -> str:
    key = (term or "").strip().lower().replace("-", "_").replace(" ", "_")
    space_key = key.replace("_", " ")
    return ALLERGEN_ALIASES.get(key) or ALLERGEN_ALIASES.get(space_key) or key



BUDGET_HARD_CONFIRM_THRESHOLD = 2000


def diet_allows(user_diet, dish_veg_type, dish_jain_friendly):
    if user_diet == "veg":
        return dish_veg_type == "veg"

    if user_diet == "jain":
        return (
            dish_veg_type == "veg"
            and bool(dish_jain_friendly)
        )

    if user_diet == "eggetarian":
        return dish_veg_type in ("veg", "egg")

    if user_diet == "nonveg":
        return True

    return False


def allergen_conflict(user_allergens, dish_allergens):
    user_set = {
        normalize_allergen(str(allergen))
        for allergen in (user_allergens or [])
    }

    dish_list = [
        normalize_allergen(str(allergen))
        for allergen in (dish_allergens or [])
    ]

    for allergen in dish_list:
        if allergen in user_set:
            return allergen

    return None


def as_array(value):
    if isinstance(value, list):
        return value

    if isinstance(value, str):
        try:
            result = json.loads(value or "[]")
            return result if isinstance(result, list) else []
        except (json.JSONDecodeError, TypeError):
            return []

    return []


def check_dish_safety(user, dish):
    reasons = []

    if not diet_allows(
        user["diet"],
        dish["veg_type"],
        dish["jain_friendly"],
    ):
        reasons.append(
            f"violates_diet:{user['diet']}"
        )

    conflict = allergen_conflict(
        as_array(user.get("allergens")),
        as_array(dish.get("allergens")),
    )

    if conflict:
        reasons.append(f"allergen:{conflict}")

    return {
        "safe": len(reasons) == 0,
        "reasons": reasons,
    }
