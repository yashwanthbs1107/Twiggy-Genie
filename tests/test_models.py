"""How Genie moves on to the next key and model, tested with a stand-in for the AI services."""

import asyncio
import json
import time

import httpx
import pytest

from agent import models

FREE_MODELS = {"data": [{
    "id": "free/model",
    "pricing": {"prompt": "0", "completion": "0"},
    "supported_parameters": ["tools"],
    "context_length": 1000,
}]}
ANSWER = {"choices": [{"message": {"role": "assistant", "content": "Hello!"}}]}
MINUTE_LIMIT = {"error": {"details": [
    {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"},
    {"retryDelay": "0s"},
]}}
DAILY_LIMIT = {"error": {"details": [
    {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"},
    {"retryDelay": "9s"},
]}}


@pytest.fixture
def ask(monkeypatch):
    """ask({"KEY": "value"}, answer) asks once; answer(key, number) gives (status, data)."""
    for name, _ in models.model_keys():
        monkeypatch.delenv(name)
    models._paused_until.clear()
    models._models_cache.clear()

    def ask(keys, answer, on_text=None):
        asked = []

        def respond(request):
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json=FREE_MODELS)
            asked.append(request.headers["authorization"].removeprefix("Bearer "))
            status, data = answer(asked[-1], len(asked))
            if isinstance(data, str):
                return httpx.Response(status, text=data, headers={"content-type": "text/event-stream"})
            return httpx.Response(status, json=data)

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                messages = [{"role": "user", "content": "hi"}]
                return await models.ask_model(client, messages, [], on_text=on_text)

        for name, key in keys.items():
            monkeypatch.setenv(name, key)
        return asyncio.run(run()), asked

    return ask


def test_the_next_key_is_used_when_one_fails(ask):
    keys = {"OPENROUTER_API_KEY_1": "one", "OPENROUTER_API_KEY_2": "two", "GEMINI_API_KEY": "last"}
    (result, _), asked = ask(
        keys, lambda key, number: (200, ANSWER) if key == "last" else (401, {"error": "no"})
    )

    assert asked == ["one", "two", "last"]
    assert result["choices"][0]["message"]["content"] == "Hello!"


def test_a_limit_that_ends_soon_is_waited_for(ask):
    limited = 2  # both Gemini models
    (result, _), asked = ask(
        {"GEMINI_API_KEY": "only"},
        lambda key, number: (429, MINUTE_LIMIT) if number <= limited else (200, ANSWER),
    )

    assert len(asked) == limited + 1
    assert result["choices"]


def test_a_daily_limit_is_not_waited_for(ask):
    started = time.time()

    with pytest.raises(models.FreeLimitReached):
        ask({"GEMINI_API_KEY": "only"}, lambda key, number: (429, DAILY_LIMIT))

    assert time.time() - started < 1


def test_a_streamed_answer_is_put_together(ask):
    parts = [
        {"content": "Let me "}, {"content": "look."},
        {"tool_calls": [{"index": 0, "id": "a", "function": {"name": "search_dishes", "arguments": '{"query"'}}]},
        {"tool_calls": [{"index": 0, "function": {"arguments": ': "dosa"}'}}]},
        # Gemini gives a second call the same index.
        {"tool_calls": [{"index": 0, "id": "b", "function": {"name": "view_cart", "arguments": "{}"}}]},
    ]
    stream = "".join(f"data: {json.dumps({'choices': [{'delta': part}]})}\n\n" for part in parts)
    shown = []
    (result, _), _ = ask(
        {"GEMINI_API_KEY": "only"},
        lambda key, number: (200, ": waiting\n\n" + stream + "data: [DONE]\n\n"),
        on_text=shown.append,
    )
    calls = [call["function"] for call in result["choices"][0]["message"]["tool_calls"]]

    assert shown == ["Let me ", "Let me look."]
    assert calls == [
        {"name": "search_dishes", "arguments": '{"query": "dosa"}'},
        {"name": "view_cart", "arguments": "{}"},
    ]
