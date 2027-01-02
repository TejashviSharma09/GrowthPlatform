"""Local MCP capability facade and minimal A2A JSON-RPC interoperability lab."""

from uuid import uuid4

import httpx
from mcp.server.fastmcp import FastMCP

from app.modules.ai.foundation import Context
from app.modules.ai.tools import Registry, ToolCall


def mcp_server(ctx: Context, role: str, registry: Registry) -> FastMCP:
    # Identity comes from the embedding application, never MCP tool arguments.
    server = FastMCP("growth-preview")

    @server.tool()
    def get_offer(slug: str) -> dict:
        """Read a published synthetic offer by slug."""
        return registry.execute(ctx, role, ToolCall(name="get_offer", arguments={"slug": slug}))

    @server.resource("growth://preview/policy")
    def policy() -> str:
        return "Read-only preview; staff confirms all consequential actions."

    @server.prompt()
    def draft_offer(slug: str) -> str:
        return f"Summarize approved offer {slug!r}; do not invent details."

    return server


class AgentClient:
    """Configured loopback endpoint only; untrusted discovery cannot redirect requests."""

    def __init__(self, endpoint: str, transport: httpx.BaseTransport | None = None):
        if endpoint not in {"http://127.0.0.1:8765", "http://localhost:8765"}:
            raise ValueError("Only configured local agent allowed")
        self.endpoint = endpoint
        self.client = httpx.Client(
            transport=transport, timeout=5, follow_redirects=False, trust_env=False
        )

    def discover(self) -> dict:
        response = self.client.get(self.endpoint + "/.well-known/agent-card.json")
        response.raise_for_status()
        card = response.json()
        if card.get("url") != self.endpoint or not isinstance(card.get("skills"), list):
            raise ValueError("Untrusted agent card")
        return card

    def message(self, text: str) -> dict:
        if not 1 <= len(text) <= 1000:
            raise ValueError("Invalid message length")
        id_ = str(uuid4())
        response = self.client.post(
            self.endpoint,
            json={
                "jsonrpc": "2.0",
                "id": id_,
                "method": "message/send",
                "params": {
                    "message": {
                        "kind": "message",
                        "messageId": str(uuid4()),
                        "role": "user",
                        "parts": [{"kind": "text", "text": text}],
                    }
                },
            },
        )
        response.raise_for_status()
        data = response.json()
        if data.get("id") != id_ or data.get("jsonrpc") != "2.0" or "error" in data:
            raise ValueError("Invalid agent response")
        if not isinstance(data.get("result"), dict):
            raise ValueError("Invalid agent result")
        return data["result"]

    def close(self):
        self.client.close()


def agent_card(endpoint: str) -> dict:
    return {
        "name": "Growth preview",
        "description": "Synthetic draft agent",
        "url": endpoint,
        "version": "0.1",
        "protocolVersion": "0.3.0",
        "capabilities": {},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [
            {"id": "review", "name": "Review", "description": "Staff fallback", "tags": ["preview"]}
        ],
    }


def handle_message(request: dict) -> dict:
    # Local read-only example, not an authenticated network server.
    id_ = request.get("id")
    try:
        if request["jsonrpc"] != "2.0" or request["method"] != "message/send":
            raise ValueError
        msg = request["params"]["message"]
        text = msg["parts"][0]["text"]
        if msg["role"] != "user" or not isinstance(text, str) or not 1 <= len(text) <= 1000:
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError):
        return {
            "jsonrpc": "2.0",
            "id": id_,
            "error": {"code": -32602, "message": "Invalid request"},
        }
    return {
        "jsonrpc": "2.0",
        "id": id_,
        "result": {
            "kind": "message",
            "messageId": str(uuid4()),
            "role": "agent",
            "parts": [{"kind": "text", "text": "Staff review required."}],
        },
    }
