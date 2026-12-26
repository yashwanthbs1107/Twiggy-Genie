
import math
from datetime import datetime, timezone


# City coordinates used for delivery distance calculations.
CITY_CENTROIDS = {
    "Bengaluru": {"lat": 12.9716, "lng": 77.5946},
    "Mumbai": {"lat": 19.076, "lng": 72.8777},
    "Delhi": {"lat": 28.7041, "lng": 77.1025},
    "Hyderabad": {"lat": 17.385, "lng": 78.4867},
    "Chennai": {"lat": 13.0827, "lng": 80.2707},
    "Pune": {"lat": 18.5204, "lng": 73.8567},
}

OTHER_CITY_NAMES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "madras": "Chennai",
    "new delhi": "Delhi",
}

AVG_SPEED_KMH = 22
MIN_TRAVEL_MINUTES = 8


def city_name(text: str) -> str:
    """The name used in the data, for example "Bengaluru" for "bangalore"."""
    name = text.strip()
    known = {city.lower(): city for city in CITY_CENTROIDS} | OTHER_CITY_NAMES
    return known.get(name.lower(), name)


def to_rad(deg: float) -> float:
    return (deg * math.pi) / 180


def haversine_km(lat1, lng1, lat2, lng2):
    earth_radius = 6371

    d_lat = to_rad(lat2 - lat1)
    d_lng = to_rad(lng2 - lng1)

    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(to_rad(lat1))
        * math.cos(to_rad(lat2))
        * math.sin(d_lng / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius * c


def travel_minutes(restaurant, user_city):
    centroid = CITY_CENTROIDS.get(user_city)

    if not centroid:
        return MIN_TRAVEL_MINUTES

    km = haversine_km(
        restaurant["lat"],
        restaurant["lng"],
        centroid["lat"],
        centroid["lng"],
    )

    minutes = (km / AVG_SPEED_KMH) * 60

    return max(MIN_TRAVEL_MINUTES, round(minutes))


def delivery_eta_minutes(restaurant, prep_minutes, user_city):
    return prep_minutes + travel_minutes(restaurant, user_city)


# ---------------------------------------------------------
# Order lifecycle simulator
# ---------------------------------------------------------

STAGE_FRACTIONS = [
    {"status": "ACCEPTED", "at": 0.08},
    {"status": "PREPARING", "at": 0.25},
    {"status": "OUT_FOR_DELIVERY", "at": 0.65},
    {"status": "DELIVERED", "at": 1.0},
]


def compute_order_status(order, now=None):
    if order["status"] == "CANCELLED":
        return "CANCELLED"

    if now is None:
        now = datetime.now(timezone.utc)

    placed_at_value = order["placed_at"]

    # JavaScript originally appends Z to SQLite's UTC datetime.
    if placed_at_value.endswith("Z"):
        placed_at_value = placed_at_value[:-1]

    placed_at = datetime.fromisoformat(
        placed_at_value
    ).replace(tzinfo=timezone.utc)

    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    elapsed_seconds = (now - placed_at).total_seconds()
    total_seconds = order["eta_minutes"] * 60

    fraction = (
        elapsed_seconds / total_seconds
        if total_seconds > 0
        else 1
    )

    status = "PLACED"

    for stage in STAGE_FRACTIONS:
        if fraction >= stage["at"]:
            status = stage["status"]

    return status
