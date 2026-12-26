
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse

from server.services.auth import (
    verify_token,
    get_user_by_id,
    AuthError,
)
from server.services.cart import GuardrailError


# ---------------------------------------------------------
# Authentication dependency
# ---------------------------------------------------------

async def require_auth(request: Request):
    header = request.headers.get("authorization", "")

    if not header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail={"error": "Missing bearer token"},
        )

    token = header[7:].strip()

    if not token:
        raise HTTPException(
            status_code=401,
            detail={"error": "Missing bearer token"},
        )

    user_id = verify_token(token)

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail={"error": "Invalid or expired token"},
        )

    user = get_user_by_id(user_id)

    if not user:
        raise HTTPException(
            status_code=401,
            detail={"error": "User not found"},
        )

    return user


# ---------------------------------------------------------
# Guardrail error handler
# ---------------------------------------------------------

async def guardrail_error_handler(
    request: Request,
    exc: GuardrailError,
):
    return JSONResponse(
        status_code=422,
        content={
            "error": exc.code,
            "message": str(exc),
            "details": exc.details or {},
        },
    )


# ---------------------------------------------------------
# Authentication error handler
# ---------------------------------------------------------

async def auth_error_handler(
    request: Request,
    exc: AuthError,
):
    return JSONResponse(
        status_code=exc.status,
        content={
            "error": str(exc),
        },
    )


# ---------------------------------------------------------
# Generic error handler
# ---------------------------------------------------------

async def generic_error_handler(
    request: Request,
    exc: Exception,
):
    print(
        f"Internal server error: {type(exc).__name__}: {exc}"
    )

    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_error",
            "message": "Something went wrong on our side. Please try again.",
        },
    )
