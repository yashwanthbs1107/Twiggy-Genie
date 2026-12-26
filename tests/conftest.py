"""Starts the backend once for all tests: a new SQLite database and no AI keys."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def database(tmp_path_factory):
    return tmp_path_factory.mktemp("twiggy") / "test.sqlite3"


@pytest.fixture(scope="session")
def url(database):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]

    address = f"http://127.0.0.1:{port}"
    # Empty values also stop the settings in .env from being used.
    settings = {
        "DATABASE_URL": "",
        "DB_PATH": str(database),
        "JWT_SECRET": "only-for-tests-" * 3,
        "MCP_URL": "",
        "SMTP_HOST": "",
        "GEMINI_API_KEY": "",
        "OPENROUTER_API_KEY": "",
        **{f"OPENROUTER_API_KEY_{number}": "" for number in range(1, 10)},
    }

    with open(database.with_suffix(".log"), "w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server.main:app", "--port", str(port)],
            cwd=ROOT,
            env={**os.environ, **settings, "PYTHONUTF8": "1"},
            stdout=log,
            stderr=subprocess.STDOUT,
        )

        try:
            for _ in range(150):
                try:
                    httpx.get(f"{address}/api/health", timeout=1)
                    break
                except httpx.HTTPError:
                    time.sleep(0.2)
            else:
                pytest.fail(database.with_suffix(".log").read_text(encoding="utf-8"))

            yield address
        finally:
            server.terminate()
            server.wait()


class Person:
    """A new user who calls the tools through a real MCP client."""

    def __init__(self, url, **profile):
        profile = {
            "diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500, **profile,
        }
        self.url = url
        self.token = httpx.post(f"{url}/api/eval/token", json=profile).json()["token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    async def _with_session(self, action):
        async with streamablehttp_client(f"{self.url}/mcp", headers=self.headers) as (r, w, _):
            async with ClientSession(r, w) as session:
                await session.initialize()
                return await action(session)

    def tools(self):
        return asyncio.run(self._with_session(lambda s: s.list_tools())).tools

    def call(self, tool, **arguments):
        """The tool's result. A refusal is returned as {"error": code, ...}."""
        result = asyncio.run(self._with_session(lambda s: s.call_tool(tool, arguments)))

        if not result.isError:
            return result.structuredContent

        text = result.content[0].text
        return json.loads(text[text.index("{"):]) if "{" in text else {"error": text}


@pytest.fixture
def person(url):
    return lambda **profile: Person(url, **profile)
