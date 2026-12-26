
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from server.services import password_reset
from server.services.auth import (
    AuthError,
    signup,
    login,
    google_login,
    create_eval_user,
    public_user,
    update_profile,
)
from server.middleware import require_auth


logger = logging.getLogger(__name__)

auth_router = APIRouter()
eval_router = APIRouter()


def get_request_body(body):
    return body if isinstance(body, dict) else {}


def handle_error(error):
    # Only AuthError messages are written for users; others can expose internals.
    if not isinstance(error, AuthError):
        logger.error("Authentication request failed", exc_info=error)

        return HTTPException(
            status_code=500,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "Something went wrong on our side. Please try again.",
            },
        )

    status_code = getattr(error, "status_code", 400)

    if not isinstance(status_code, int):
        status_code = 400

    detail = {
        "error": getattr(error, "code", "AUTH_ERROR"),
        "message": str(error),
    }

    details = getattr(error, "details", None)

    if details is not None:
        detail["details"] = details

    return HTTPException(
        status_code=status_code,
        detail=detail,
    )


@auth_router.post("/signup", status_code=201)
def signup_route(body: dict = None):
    try:
        result = signup(get_request_body(body))

        return {
            "token": result["token"],
            "user": public_user(result["user"]),
        }

    except Exception as error:
        raise handle_error(error) from error


@auth_router.post("/login")
def login_route(body: dict = None):
    try:
        result = login(get_request_body(body))

        return {
            "token": result["token"],
            "user": public_user(result["user"]),
        }

    except Exception as error:
        raise handle_error(error) from error


@auth_router.post("/google")
def google_login_route(body: dict = None):
    try:
        result = google_login(get_request_body(body))

        return {
            "token": result["token"],
            "user": public_user(result["user"]),
        }

    except Exception as error:
        raise handle_error(error) from error


@auth_router.post("/forgot-password")
def forgot_password_route(background: BackgroundTasks, body: dict = None):
    email = get_request_body(body).get("email")

    if not isinstance(email, str) or not email.strip():
        raise handle_error(AuthError("Email is required"))

    # Runs after the response, so its timing does not reveal whether the account exists.
    background.add_task(password_reset.send_reset_link, email)

    return {"message": password_reset.request_message()}


@auth_router.post("/reset-password")
def reset_password_route(body: dict = None):
    try:
        data = get_request_body(body)
        password_reset.reset_password(data.get("token"), data.get("password"))

        return {"message": "Your password has been changed. Please sign in."}

    except Exception as error:
        raise handle_error(error) from error


@auth_router.get("/me")
def get_me(user=Depends(require_auth)):
    return {
        "user": public_user(user),
    }


@auth_router.patch("/me")
def patch_me(
    body: dict = None,
    user=Depends(require_auth),
):
    try:
        updated_user = update_profile(
            user["id"],
            get_request_body(body),
        )

        return {
            "user": public_user(updated_user),
        }

    except Exception as error:
        raise handle_error(error) from error


@eval_router.post("/token")
def eval_token(body: dict = None):
    try:
        data = get_request_body(body)

        result = create_eval_user({
            "diet": data.get("diet"),
            "allergens": data.get("allergens") or [],
            "city": data.get("city"),
            "budget": 500 if data.get("budget") is None else data["budget"],
        })

        return {
            "token": result["token"],
        }

    except Exception as error:
        raise handle_error(error) from error
