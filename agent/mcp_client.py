
import json
import logging
import os

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.shared._httpx_utils import create_mcp_http_client

logger = logging.getLogger(__name__)

# Genie uses the MCP server like any other assistant. Without MCP_URL it calls the one
# in this same program directly, which needs no address and no network.
MCP_URL = os.getenv("MCP_URL")


def _same_program(headers=None, timeout=None, auth=None) -> httpx.AsyncClient:
    from server.mcp.mount import mcp_app

    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app),
        headers=headers,
        timeout=timeout,
        auth=auth,
    )


async def open_mcp_client(token: str):
    headers = {"Authorization": f"Bearer {token}"}

    transport_context = streamablehttp_client(
        MCP_URL or "http://twiggy/mcp",
        headers=headers,
        timeout=30,
        httpx_client_factory=create_mcp_http_client if MCP_URL else _same_program,
    )

    read_stream, write_stream, _ = await transport_context.__aenter__()

    session = ClientSession(read_stream, write_stream)

    try:
        await session.__aenter__()
        await session.initialize()
    except Exception:
        await transport_context.__aexit__(None, None, None)
        raise

    return MCPClientWrapper(session, transport_context)


class MCPClientWrapper:
    def __init__(self, session, transport_context):
        self.session = session
        self.transport_context = transport_context

    async def close(self):
        try:
            await self.session.__aexit__(None, None, None)
        finally:
            await self.transport_context.__aexit__(None, None, None)


def sanitize_schema(schema):
    """
    Preserve the MCP JSON Schema while removing unsupported values.
    OpenRouter uses OpenAI-compatible JSON Schema tool definitions.
    """
    if not isinstance(schema, dict):
        return {
            "type": "object",
            "properties": {},
        }

    allowed = {
        "type",
        "description",
        "properties",
        "required",
        "items",
        "enum",
        "minimum",
        "maximum",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "additionalProperties",
        "format",
        "default",
        "nullable",
        "anyOf",
        "oneOf",
        "allOf",
    }

    def clean(node):
        if isinstance(node, list):
            return [clean(item) for item in node]

        if not isinstance(node, dict):
            return node

        result = {}

        for key, value in node.items():
            if key not in allowed:
                continue

            if key == "properties" and isinstance(value, dict):
                result[key] = {
                    name: clean(definition)
                    for name, definition in value.items()
                }

            elif key in ("items", "anyOf", "oneOf", "allOf"):
                result[key] = clean(value)

            elif key == "additionalProperties" and isinstance(value, dict):
                result[key] = clean(value)

            else:
                result[key] = value

        return result

    cleaned = clean(schema)

    if cleaned.get("type") == "object":
        cleaned.setdefault("properties", {})

    return cleaned


async def list_tools_for_openrouter(client):
    result = await client.session.list_tools()

    declarations = []

    for tool in result.tools:
        parameters = sanitize_schema(tool.inputSchema)

        declarations.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": parameters,
            },
        })

    return declarations


async def call_tool(client, name: str, args: dict):
    result = await client.session.call_tool(
        name,
        arguments=args or {},
    )

    text_parts = []

    for content in result.content or []:
        if getattr(content, "type", None) == "text":
            text_parts.append(content.text)

    raw_text = "\n".join(text_parts)

    if result.isError:
        # MCP puts "Error executing tool ...: " in front of our JSON.
        raw_text = raw_text[max(raw_text.find("{"), 0):]

    try:
        parsed = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        parsed = {"raw": raw_text}

    return {
        "isError": bool(result.isError),
        "data": parsed,
    }
