"""Sends Genie's requests to a model.

The keys in .env are tried in this order until one answers:
OPENROUTER_API_KEY, OPENROUTER_API_KEY_1, _2, ... and then GEMINI_API_KEY.
"""

import asyncio
import json
import logging
import os
import re
import time

import httpx

logger = logging.getLogger(__name__)

OPENROUTER_BASE_URL = os.getenv(
    "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
).rstrip("/")
GEMINI_BASE_URL = os.getenv(
    "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"
).rstrip("/")

GEMINI_KEY = "GEMINI_API_KEY"

# Used when the model in GEMINI_MODEL is overloaded, which happens at busy times.
GEMINI_BACKUP_MODEL = "gemini-3.5-flash-lite"

# Seconds to wait for one answer before trying the next model.
REQUEST_TIMEOUT = 45
GEMINI_TIMEOUT = 25
MODELS_CACHE_SECONDS = 300

# Every attempt can count towards a key's daily limit, so try only the best few
# free models with one key before going to the next key.
MODELS_PER_KEY = 3

# A key or model that failed is tried last for this long.
PAUSE_SECONDS = 300
MAX_PAUSE_SECONDS = 3600

# If every key is at its limit but one is free again this soon, wait for it.
MAX_WAIT_SECONDS = 60

_paused_until: dict[str, float] = {}
_models_cache: list[dict] = []
_models_cache_time = 0.0
_models_lock = asyncio.Lock()
_last_working_model = None


class ModelError(RuntimeError):
    """A model or key could not answer."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class FreeLimitReached(ModelError):
    """The key's allowance is used up, whichever model is asked."""

    def __init__(self, reset_at_ms: int | None = None):
        super().__init__("request limit reached", 429)
        self.reset_at_ms = reset_at_ms


def model_keys() -> list[tuple[str, str]]:
    """The (name, key) pairs from .env, in the order they are tried."""
    names = [
        "OPENROUTER_API_KEY",
        *(f"OPENROUTER_API_KEY_{number}" for number in range(1, 10)),
        GEMINI_KEY,
    ]
    keys = {}

    for name in names:
        key = os.getenv(name, "").strip()

        if key and key not in keys.values():
            keys[name] = key

    return list(keys.items())


def _pause(name: str, reset_at_ms: int | None = None) -> None:
    seconds = PAUSE_SECONDS

    if reset_at_ms:
        seconds = min(max(reset_at_ms / 1000 - time.time(), 0), MAX_PAUSE_SECONDS)

    _paused_until[name] = time.monotonic() + seconds


def _is_paused(name: str) -> bool:
    return time.monotonic() < _paused_until.get(name, 0)


async def ask_model(
    client: httpx.AsyncClient,
    messages: list,
    tools: list,
    tool_choice: str = "auto",
    on_text=None,
) -> tuple[dict, str]:
    """Return the first answer any key gives, and the model that gave it.

    While an answer arrives, on_text is called with all of its text so far. If a
    model fails halfway, the next one starts again from the beginning.

    Only the request to the model is repeated, never a tool call.
    """
    for is_last_try in (False, True):
        # Keys that failed a moment ago go last. Sorting keeps the rest in order.
        keys = sorted(model_keys(), key=lambda item: _is_paused(item[0]))
        errors = {}

        for name, key in keys:
            ask = _ask_gemini if name == GEMINI_KEY else _ask_openrouter

            try:
                result, model_id = await ask(
                    client, key, messages, tools, tool_choice, on_text
                )
            except (ModelError, httpx.HTTPError) as error:
                errors[name] = error
                _pause(name, getattr(error, "reset_at_ms", None))
                logger.warning(
                    "%s did not answer, trying the next key: %s",
                    name,
                    str(error) or type(error).__name__,
                )
                continue

            _paused_until.pop(name, None)
            logger.info("%s answered with model: %s", name, model_id)
            return result, model_id

        resets = [getattr(error, "reset_at_ms", None) for error in errors.values()]
        wait = min(filter(None, resets), default=float("inf")) / 1000 - time.time()

        if is_last_try or wait > MAX_WAIT_SECONDS:
            break

        logger.info("Every key is at its limit, trying again in %d seconds", wait)
        await asyncio.sleep(max(wait, 0) + 1)

    if errors and all(isinstance(e, FreeLimitReached) for e in errors.values()):
        resets = [error.reset_at_ms for error in errors.values()]
        raise FreeLimitReached(None if None in resets else min(resets))

    raise ModelError(f"No key could answer. Tried: {', '.join(errors) or 'none'}")


async def _first_answer(client, base_url, key, models, payload, **options):
    """Ask the models one by one and return the first answer, with its model."""
    errors = []

    for model_id in models:
        try:
            result = await _post(
                client, base_url, key, {"model": model_id, **payload}, **options
            )
        except (ModelError, httpx.HTTPError) as error:
            # These are about the key, so another model would not help.
            if getattr(error, "status_code", None) in (401, 402, 403) or (
                isinstance(error, FreeLimitReached) and base_url != GEMINI_BASE_URL
            ):
                raise

            _pause(model_id, getattr(error, "reset_at_ms", None))
            errors.append(error)
            continue

        _paused_until.pop(model_id, None)
        return result, model_id

    # Gemini has a separate limit for each model, so take the one that ends first.
    limits = [error for error in errors if isinstance(error, FreeLimitReached)]
    limits.sort(key=lambda error: error.reset_at_ms or float("inf"))

    if limits and (limits[0].reset_at_ms or len(limits) == len(errors)):
        raise limits[0]

    raise ModelError(
        "; ".join(str(error) or type(error).__name__ for error in errors)
        or "no free models with tool support"
    )


async def _post(
    client, base_url, key, payload, headers=None, timeout=REQUEST_TIMEOUT, on_text=None
):
    try:
        # The limit is for the whole answer. Providers send signs of life while they
        # are still waiting, so a limit on silence alone would never be reached.
        async with asyncio.timeout(timeout), client.stream(
            "POST",
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {key}", **(headers or {})},
            json={**payload, "stream": True, "stream_options": {"include_usage": True}},
            timeout=timeout,
        ) as response:
            if response.status_code >= 400:
                await response.aread()
                _check_limit(response, base_url)
                raise ModelError(
                    f"{payload['model']} returned HTTP {response.status_code}: "
                    f"{response.text[:500]}",
                    response.status_code,
                )

            if "text/event-stream" in response.headers.get("content-type", ""):
                result = await _read_stream(response, on_text)
            else:
                result = json.loads(await response.aread())
    except TimeoutError:
        raise ModelError(f"{payload['model']} took longer than {timeout} seconds")
    except ValueError:
        result = None

    # A failure can also be reported inside a successful response.
    if not isinstance(result, dict) or not result.get("choices"):
        raise ModelError(f"{payload['model']} sent no answer: {str(result)[:500]}")

    return result


async def _read_stream(response: httpx.Response, on_text) -> dict:
    """Put a streamed answer together, in the form of one that arrives at once."""
    text, calls, usage, answered = "", {}, None, False

    async for line in response.aiter_lines():
        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
            continue

        chunk = json.loads(line[5:])

        if chunk.get("error"):
            return chunk

        usage = chunk.get("usage") or usage

        for choice in chunk.get("choices") or []:
            answered = True
            delta = choice.get("delta") or {}

            for part in delta.get("tool_calls") or []:
                _add_tool_call_part(calls, part)

            if delta.get("content"):
                text += delta["content"]

                if on_text and not calls:
                    on_text(text)

    if not answered:
        return {}

    message = {"role": "assistant", "content": text}

    if calls:
        message["tool_calls"] = list(calls.values())

    return {"choices": [{"message": message}], "usage": usage}


def _add_tool_call_part(calls: dict, part: dict) -> None:
    """Add a piece of a tool call to the ones collected so far."""
    place = part.get("index", 0)

    # Gemini gives several calls the same index, but each has its own id.
    if part.get("id") and place in calls and calls[place]["id"] != part["id"]:
        place = part["id"]

    call = calls.setdefault(place, {
        "id": part.get("id"),
        "type": "function",
        "function": {"name": "", "arguments": ""},
    })
    function = part.get("function") or {}
    call["function"]["name"] += function.get("name") or ""
    call["function"]["arguments"] += function.get("arguments") or ""

    if part.get("extra_content"):
        call["extra_content"] = part["extra_content"]


def _check_limit(response: httpx.Response, base_url: str) -> None:
    """Raise FreeLimitReached if a 429 means the allowance is used up."""
    if response.status_code != 429:
        return

    if base_url == GEMINI_BASE_URL:
        # For a limit per minute, Gemini says how long to wait, for example "48s".
        delay = re.search(r'"retryDelay":\s*"(\d+)', response.text)
        per_minute = delay and "PerMinute" in response.text
        raise FreeLimitReached(
            int((time.time() + int(delay[1])) * 1000) if per_minute else None
        )

    # OpenRouter names these limits free-models-per-day and free-models-per-min.
    if "free-models-per-" in response.text:
        reset_at = response.headers.get("X-RateLimit-Reset", "")
        raise FreeLimitReached(int(reset_at) if reset_at.isdigit() else None)


# OpenRouter


async def _ask_openrouter(client, key, messages, tools, tool_choice, on_text):
    global _last_working_model

    # Models that just failed go last, and the one that answered last goes first.
    models = sorted(
        await _free_models(client, key),
        key=lambda model_id: (_is_paused(model_id), model_id != _last_working_model),
    )

    result, _last_working_model = await _first_answer(
        client,
        OPENROUTER_BASE_URL,
        key,
        models[:MODELS_PER_KEY],
        {
            "messages": [_for_openrouter(message) for message in messages],
            "tools": tools,
            "tool_choice": tool_choice,
            "parallel_tool_calls": False,
            "temperature": 0.4,
        },
        headers={
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "http://localhost:8000"),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "Twiggy Genie"),
        },
        on_text=on_text,
    )

    return result, _last_working_model


async def _free_models(client, key: str) -> list[str]:
    """The ids of OpenRouter's free models that can use tools."""
    global _models_cache, _models_cache_time

    async with _models_lock:
        now = time.monotonic()

        if not _models_cache or now - _models_cache_time >= MODELS_CACHE_SECONDS:
            response = await client.get(
                f"{OPENROUTER_BASE_URL}/models",
                headers={"Authorization": f"Bearer {key}"},
                timeout=30,
            )
            response.raise_for_status()

            # Larger context first, then by id so the order never changes.
            _models_cache = sorted(
                (model for model in response.json()["data"] if _is_usable(model)),
                key=lambda model: (-(model.get("context_length") or 0), model["id"]),
            )
            _models_cache_time = now
            logger.info("Found %s free OpenRouter models", len(_models_cache))

        return [model["id"] for model in _models_cache]


def _is_usable(model: dict) -> bool:
    """Whether a model is free, can use tools and answers in text."""
    pricing = model.get("pricing") or {}

    try:
        is_free = float(pricing["prompt"]) == 0 and float(pricing["completion"]) == 0
    except (KeyError, TypeError, ValueError):
        return False

    supported = model.get("supported_parameters") or []
    outputs = (model.get("architecture") or {}).get("output_modalities") or ["text"]

    return (
        is_free
        and bool(model.get("id"))
        and ("tools" in supported or "tool_choice" in supported)
        and "text" in outputs
    )


def _for_openrouter(message: dict) -> dict:
    """Leave out what Gemini added to its tool calls."""
    if not message.get("tool_calls"):
        return message

    return {
        **message,
        "tool_calls": [
            {field: value for field, value in call.items() if field != "extra_content"}
            for call in message["tool_calls"]
        ],
    }


# Gemini, through its OpenAI-compatible address


async def _ask_gemini(client, key, messages, tools, tool_choice, on_text):
    chosen = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.8-flash"
    models = dict.fromkeys([chosen, GEMINI_BACKUP_MODEL])

    return await _first_answer(
        client,
        GEMINI_BASE_URL,
        key,
        sorted(models, key=_is_paused),
        {
            "messages": [_for_gemini(message) for message in messages],
            "tools": tools,
            "tool_choice": tool_choice,
        },
        timeout=GEMINI_TIMEOUT,
        on_text=on_text,
    )


def _for_gemini(message: dict) -> dict:
    """Keep only the fields Gemini knows, and sign tool calls of other models."""
    clean = {
        field: message[field]
        for field in ("role", "content", "tool_call_id")
        if message.get(field)
    }

    if message.get("tool_calls"):
        clean["tool_calls"] = [
            {
                field: call[field]
                for field in ("id", "type", "function", "extra_content")
                if call.get(field)
            }
            for call in message["tool_calls"]
        ]
        # Gemini refuses a tool call without its signature. This value is the one
        # Google gives for calls that another model made.
        clean["tool_calls"][0].setdefault("extra_content", {
            "google": {"thought_signature": "skip_thought_signature_validator"},
        })

    return clean
