
import os
import json
import secrets
import bcrypt
import jwt

from google.auth.transport.requests import Request
from google.oauth2 import id_token

from server.db import db, uid
from server.services.eta import city_name


# Without a setting, use a random key: safe, but everyone is signed out on restart.
JWT_SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)

JWT_ALGORITHM = "HS256"
JWT_EXPIRY_DAYS = 30
JWT_EXPIRY_DAYS_NOT_REMEMBERED = 1

VALID_DIETS = [
    "veg",
    "jain",
    "eggetarian",
    "nonveg",
]


class AuthError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status
        self.status_code = status


def validate_diet(diet):
    if diet not in VALID_DIETS:
        raise AuthError(
            f"diet must be one of {', '.join(VALID_DIETS)}"
        )


# ---------------------------------------------------------
# Passwords
# ---------------------------------------------------------

def validate_password(password):
    if not isinstance(password, str) or len(password) < 8:
        raise AuthError("Password must be at least 8 characters")

    # bcrypt rejects anything longer.
    if len(password.encode("utf-8")) > 72:
        raise AuthError("Password is too long (maximum 72 bytes)")


def hash_password(password):
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(rounds=10),
    ).decode("utf-8")


# ---------------------------------------------------------
# JWT
# ---------------------------------------------------------

def sign_token(user_id, remember=True):
    from datetime import datetime, timedelta, timezone

    payload = {
        "sub": user_id,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc)
        + timedelta(
            days=JWT_EXPIRY_DAYS if remember else JWT_EXPIRY_DAYS_NOT_REMEMBERED
        ),
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def verify_token(token):
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )

        user_id = payload.get("sub")

        if not isinstance(user_id, str):
            return None

    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None

    # A password reset signs out every session that started before it.
    last_reset = db.prepare("""
        SELECT MAX(used_at) AS used_at
        FROM password_resets
        WHERE user_id = ?
    """).get(user_id)["used_at"]

    if last_reset and payload.get("iat", 0) < last_reset:
        return None

    return user_id


# ---------------------------------------------------------
# User lookup
# ---------------------------------------------------------

def get_user_by_id(user_id):
    return db.prepare("""
        SELECT *
        FROM users
        WHERE id = ?
    """).get(user_id)


# ---------------------------------------------------------
# Signup
# ---------------------------------------------------------

def signup(data):
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not isinstance(name, str) or not name.strip():
        raise AuthError("Name is required")

    if not isinstance(email, str) or not email.strip():
        raise AuthError("Email is required")

    email = email.strip().lower()

    validate_password(password)

    existing = db.prepare("""
        SELECT id
        FROM users
        WHERE email = ?
    """).get(email)

    if existing:
        raise AuthError(
            "An account with that email already exists",
            409,
        )

    user_id = uid("u")

    password_hash = hash_password(password)

    db.prepare("""
        INSERT INTO users (
            id,
            email,
            password_hash,
            name,
            city,
            address,
            diet,
            allergens,
            budget,
            is_eval_user
        )
        VALUES (?, ?, ?, ?, NULL, '', NULL, '[]', NULL, 0)
    """).run(
        user_id,
        email,
        password_hash,
        name.strip(),
    )

    return {
        "user": get_user_by_id(user_id),
        "token": sign_token(user_id),
    }


# ---------------------------------------------------------
# Login
# ---------------------------------------------------------

def login(data):
    email = data.get("email")
    password = data.get("password")

    if isinstance(email, str):
        email = email.strip().lower()

    user = db.prepare("""
        SELECT *
        FROM users
        WHERE email = ?
    """).get(email)

    if not user or not user["password_hash"]:
        raise AuthError(
            "Invalid email or password",
            401,
        )

    if not isinstance(password, str):
        raise AuthError(
            "Invalid email or password",
            401,
        )

    try:
        password_matches = bcrypt.checkpw(
            password.encode("utf-8"),
            user["password_hash"].encode("utf-8"),
        )
    except (ValueError, TypeError):
        password_matches = False

    if not password_matches:
        raise AuthError(
            "Invalid email or password",
            401,
        )

    return {
        "user": user,
        "token": sign_token(user["id"], data.get("remember") is not False),
    }


# ---------------------------------------------------------
# Google Login
# ---------------------------------------------------------

def google_login(data):
    credential = data.get("credential")

    if not isinstance(credential, str) or not credential.strip():
        raise AuthError("Google credential is required", 400)

    client_id = os.getenv("GOOGLE_CLIENT_ID")

    if not client_id:
        raise AuthError(
            "Google authentication is not configured on the server",
            503,
        )

    try:
        google_user = id_token.verify_oauth2_token(
            credential,
            Request(),
            client_id,
        )
    except (ValueError, TypeError):
        raise AuthError(
            "Invalid or expired Google credential",
            401,
        )

    email = google_user.get("email")
    email_verified = google_user.get("email_verified")

    if (
        not isinstance(email, str)
        or not email.strip()
        or email_verified is not True
    ):
        raise AuthError(
            "Google account email could not be verified",
            401,
        )

    email = email.strip().lower()

    # Reuse an existing account with the same verified email.
    user = db.prepare("""
        SELECT *
        FROM users
        WHERE email = ?
    """).get(email)

    if not user:
        user_id = uid("u")

        name = google_user.get("name")

        if not isinstance(name, str) or not name.strip():
            name = email.split("@")[0]

        db.prepare("""
            INSERT INTO users (
                id,
                email,
                password_hash,
                name,
                city,
                address,
                diet,
                allergens,
                budget,
                is_eval_user
            )
            VALUES (?, ?, NULL, ?, NULL, '', NULL, '[]', NULL, 0)
        """).run(
            user_id,
            email,
            name.strip(),
        )

        user = get_user_by_id(user_id)

    return {
        "user": user,
        "token": sign_token(user["id"], data.get("remember") is not False),
    }


# ---------------------------------------------------------
# Evaluation user
# ---------------------------------------------------------

def create_eval_user(data):
    diet = data.get("diet")
    allergens = data.get("allergens", [])
    city = data.get("city")
    budget = data.get("budget", 500)

    validate_diet(diet)

    if not isinstance(city, str) or not city.strip():
        raise AuthError("city is required")

    if not isinstance(allergens, list):
        raise AuthError("allergens must be a list")

    if (
        not isinstance(budget, (int, float))
        or isinstance(budget, bool)
        or budget < 0
    ):
        raise AuthError("budget must be a non-negative number")

    user_id = uid("eval")

    db.prepare("""
        INSERT INTO users (
            id,
            email,
            password_hash,
            name,
            city,
            address,
            diet,
            allergens,
            budget,
            is_eval_user
        )
        VALUES (?, NULL, NULL, ?, ?, ?, ?, ?, ?, 1)
    """).run(
        user_id,
        "Eval User",
        city_name(city),
        f"{city_name(city)} test address",
        diet,
        json.dumps(allergens, ensure_ascii=False),
        budget,
    )

    return {
        "user": get_user_by_id(user_id),
        "token": sign_token(user_id),
    }


# ---------------------------------------------------------
# Update profile
# ---------------------------------------------------------

def update_profile(user_id, patch):
    user = get_user_by_id(user_id)

    if not user:
        raise AuthError("User not found", 404)

    next_name = patch.get("name", user["name"])
    next_city = patch.get("city", user["city"])
    next_address = patch.get("address", user["address"])
    next_diet = patch.get("diet", user["diet"])
    next_allergens = patch.get("allergens", user["allergens"])
    next_budget = patch.get("budget", user["budget"])

    if "name" in patch:
        if not isinstance(next_name, str) or not next_name.strip():
            raise AuthError("Name cannot be empty")
        next_name = next_name.strip()

    if "city" in patch and next_city is not None:
        if not isinstance(next_city, str) or not next_city.strip():
            raise AuthError("City cannot be empty")
        next_city = city_name(next_city)

    if "diet" in patch and next_diet is not None:
        validate_diet(next_diet)

    if "allergens" in patch:
        if not isinstance(next_allergens, list):
            raise AuthError("Allergens must be a list")

        next_allergens = json.dumps(
            next_allergens,
            ensure_ascii=False,
        )

    if next_budget is not None:
        if (
            not isinstance(next_budget, (int, float))
            or isinstance(next_budget, bool)
            or next_budget < 0
        ):
            raise AuthError("Budget must be a non-negative number")

    db.prepare("""
        UPDATE users
        SET name = ?,
            city = ?,
            address = ?,
            diet = ?,
            allergens = ?,
            budget = ?
        WHERE id = ?
    """).run(
        next_name,
        next_city,
        next_address,
        next_diet,
        next_allergens,
        next_budget,
        user_id,
    )

    return get_user_by_id(user_id)


# ---------------------------------------------------------
# Public user response
# ---------------------------------------------------------

def public_user(user):
    if not user:
        return None

    try:
        allergens = json.loads(
            user["allergens"] or "[]"
        )
    except (json.JSONDecodeError, TypeError):
        allergens = []

    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "city": user["city"],
        "address": user["address"],
        "diet": user["diet"],
        "allergens": allergens,
        "budget": user["budget"],
    }


# JavaScript compatibility aliases
signToken = sign_token
verifyToken = verify_token
getUserById = get_user_by_id
createEvalUser = create_eval_user
publicUser = public_user
updateProfile = update_profile
