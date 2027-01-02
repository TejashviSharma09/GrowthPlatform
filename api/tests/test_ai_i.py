import asyncio
import json
from uuid import uuid4

import httpx
from mcp.shared.memory import create_connected_server_and_client_session

from app.modules.ai.foundation import Context
from app.modules.ai.protocols import AgentClient, agent_card, handle_message, mcp_server
from app.modules.ai.tools import catalogue_registry


def test_mcp_tools_resources_prompts():
    ctx = Context(uuid4(), uuid4(), uuid4(), 1)
    server = mcp_server(ctx, "staff", catalogue_registry(ctx, {"haircut": {"status": "available"}}))

    async def exercise():
        async with create_connected_server_and_client_session(server._mcp_server) as client:
            assert (await client.list_tools()).tools[0].name == "get_offer"
            result = await client.call_tool("get_offer", {"slug": "haircut"})
            assert not result.isError
            assert (await client.list_resources()).resources
            assert (await client.list_prompts()).prompts

    asyncio.run(exercise())


def test_local_agent_discovery_and_message():
    endpoint = "http://127.0.0.1:8765"

    def mock(request):
        if request.method == "GET":
            return httpx.Response(200, json=agent_card(endpoint))
        return httpx.Response(200, json=handle_message(json.loads(request.content)))

    client = AgentClient(endpoint, httpx.MockTransport(mock))
    try:
        assert client.discover()["skills"][0]["id"] == "review"
        assert client.message("test")["role"] == "agent"
    finally:
        client.close()
