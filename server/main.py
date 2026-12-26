
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Load environment variables before importing application services.
PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")

if os.getenv("VERCEL"):
    # Every request there can reach another server, so nothing may be kept on one.
    missing = [name for name in ("DATABASE_URL", "JWT_SECRET") if not os.getenv(name)]

    if missing:
        raise RuntimeError(f"Add {' and '.join(missing)} to the Vercel project's settings.")

# Database seeding
from server.seed import seed_if_needed

# API routers
from server.routes.conversations import conversations_router
from server.routes.auth import auth_router, eval_router
from server.routes.restaurants import restaurants_router
from server.routes.cart import cart_router
from server.routes.orders import orders_router
from server.routes.traces import traces_router

# Middleware and errors
from server.middleware import (
    guardrail_error_handler,
    auth_error_handler,
    generic_error_handler,
)
from server.services.cart import GuardrailError
from server.services.auth import AuthError, verify_token
from server.services.tracing import log_trace_event
import time
import uuid

# MCP and Gemini chat
from server.mcp.mount import mount_mcp
from server.services.catalog import ensure_search_indexes
from server.services.conversations import ensure_conversation_tables
from agent.chat_route import chat_router


# ---------------------------------------------------------
# Application initialization
# ---------------------------------------------------------

seed_if_needed()
ensure_search_indexes()
ensure_conversation_tables()

app = FastAPI(
    title="Twiggy Genie",
    description="AI-powered food ordering using MCP and Gemini",
    version="1.0.0",
)


@app.middleware("http")
async def trace_api_requests(request, call_next):
    path = request.url.path
    if not path.startswith("/api/") or path.startswith("/api/traces") or path == "/api/chat":
        return await call_next(request)

    started = time.time()
    trace_id = uuid.uuid4().hex
    auth_header = request.headers.get("authorization", "")
    token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
    user_id = verify_token(token) if token else None

    try:
        response = await call_next(request)
        status_code = response.status_code
        log_trace_event(
            trace_id,
            component="backend",
            event_type="http_request",
            event_name="api.request",
            user_id=user_id,
            details={"method": request.method, "path": path, "status_code": status_code},
            status="success" if status_code < 400 else "error",
            duration_ms=int((time.time() - started) * 1000),
        )
        response.headers["X-Trace-ID"] = trace_id
        return response
    except Exception as error:
        log_trace_event(
            trace_id,
            component="backend",
            event_type="http_request",
            event_name="api.request_failed",
            user_id=user_id,
            details={"method": request.method, "path": path, "error_type": type(error).__name__},
            status="error",
            duration_ms=int((time.time() - started) * 1000),
        )
        raise


# ---------------------------------------------------------
# CORS
# ---------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------

app.add_exception_handler(
    GuardrailError,
    guardrail_error_handler,
)

app.add_exception_handler(
    AuthError,
    auth_error_handler,
)

app.add_exception_handler(
    Exception,
    generic_error_handler,
)


# ---------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------

@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "service": "twiggy-genie",
    }


# ---------------------------------------------------------
# REST API routes
# ---------------------------------------------------------

app.include_router(
    auth_router,
    prefix="/api/auth",
    tags=["Authentication"],
)
app.include_router(conversations_router, prefix="/api")

app.include_router(
    eval_router,
    prefix="/api/eval",
    tags=["Evaluation"],
)

app.include_router(
    restaurants_router,
    prefix="/api/restaurants",
    tags=["Restaurants"],
)

app.include_router(
    cart_router,
    prefix="/api/cart",
    tags=["Cart"],
)

app.include_router(
    orders_router,
    prefix="/api/orders",
    tags=["Orders"],
)

app.include_router(
    traces_router,
    prefix="/api/traces",
    tags=["Trace Logs"],
)


# ---------------------------------------------------------
# MCP server
# ---------------------------------------------------------

mount_mcp(app)


# ---------------------------------------------------------
# Gemini chat / Genie
# ---------------------------------------------------------

app.include_router(chat_router)


# ---------------------------------------------------------
# Static Genie web application
# ---------------------------------------------------------

# "npm run build" creates it. Page addresses such as /cart are answered with index.html.
# On Vercel the website is a separate service, see vercel.json.
BUILT_WEBSITE = PROJECT_DIR / "frontend" / "dist"
SIMPLE_WEBSITE = PROJECT_DIR / "web"

if BUILT_WEBSITE.exists():
    app.frontend("/", directory=str(BUILT_WEBSITE), fallback="index.html")
elif SIMPLE_WEBSITE.exists():
    app.mount("/", StaticFiles(directory=str(SIMPLE_WEBSITE), html=True), name="web")


# ---------------------------------------------------------
# Startup
# ---------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "3000"))

    print(
        f"Twiggy Genie listening on http://localhost:{port}"
    )
    print(
        f"  REST API:   http://localhost:{port}/api"
    )
    print(
        f"  MCP server: http://localhost:{port}/mcp"
    )
    print(
        f"  Genie web:  http://localhost:{port}/"
    )

    uvicorn.run(
        "server.main:app",
        host="0.0.0.0",
        port=port,
        reload=False,
    )
