
import json
from pathlib import Path

from server.db import db
from server.services.auth import signup, update_profile


SERVER_DIR = Path(__file__).resolve().parent
DATA_DIR = SERVER_DIR.parent / "data"


def load_json(filename):
    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset file not found: {file_path}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


# For trying the website without signing up. The README lists them.
DEMO_PASSWORD = "twiggy-demo"
DEMO_USERS = [
    {
        "name": "Asha Demo", "email": "veg@twiggy.example", "city": "Bengaluru",
        "address": "12 Church Street", "diet": "veg", "allergens": ["peanut"], "budget": 500,
    },
    {
        "name": "Ravi Demo", "email": "nonveg@twiggy.example", "city": "Hyderabad",
        "address": "8 Banjara Hills", "diet": "nonveg", "allergens": [], "budget": 900,
    },
]


def add_demo_users():
    for user in DEMO_USERS:
        account = signup({**user, "password": DEMO_PASSWORD})
        update_profile(account["user"]["id"], user)


def seed_if_needed():
    """Fill an empty database from the dataset."""
    # Only one transaction runs at a time, so servers that start together don't both do it.
    with db.transaction():
        count = db.prepare("SELECT COUNT(*) AS c FROM restaurants").get()["c"]

        if count > 0:
            print(f"[seed] restaurants already present ({count}), skipping.")
            return

        restaurants = load_json("restaurants.json")
        dishes = load_json("dishes.json")

        db.prepare("""
            INSERT INTO restaurants (
                id, name, city, cuisine, description, lat, lng,
                rating, open_hours, is_open, price_band
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """).run_many([
            (
                r["id"], r["name"], r["city"], r["cuisine"], r["description"],
                r["lat"], r["lng"], r["rating"], r["open_hours"],
                int(r["is_open"]), r["price_band"],
            )
            for r in restaurants
        ])

        db.prepare("""
            INSERT INTO dishes (
                id, restaurant_id, name, veg_type, jain_friendly,
                spice_level, allergens, price, prep_minutes, rating
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """).run_many([
            (
                d["id"], d["restaurant_id"], d["name"], d["veg_type"],
                int(d["jain_friendly"]), d["spice_level"], json.dumps(d["allergens"]),
                d["price"], d["prep_minutes"], d["rating"],
            )
            for d in dishes
        ])

        add_demo_users()

    print(f"[seed] inserted {len(restaurants)} restaurants and {len(dishes)} dishes.")


if __name__ == "__main__":
    seed_if_needed()

