"""Allowlisted tools: model selects a name and arguments, not authority."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import Field, ValidationError

from app.modules.ai.foundation import Context, StrictModel


class ToolCall(StrictModel):
    name: str = Field(min_length=1, max_length=64)
    arguments: dict


class OfferArgs(StrictModel):
    slug: str = Field(pattern=r"^[a-z0-9-]{1,100}$")


@dataclass(frozen=True)
class Tool:
    schema: type[StrictModel]
    roles: frozenset[str]
    handler: Callable[[Context, StrictModel], dict]


class Registry:
    def __init__(self, tools: dict[str, Tool]):
        self._tools = dict(tools)

    def schemas(self, role: str) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": "Read approved branch information",
                    "parameters": tool.schema.model_json_schema(),
                },
            }
            for name, tool in self._tools.items()
            if role in tool.roles
        ]

    def execute(self, ctx: Context, role: str, call: ToolCall) -> dict:
        tool = self._tools.get(call.name)
        if tool is None or role not in tool.roles:
            raise PermissionError("Tool not allowed")
        try:
            args = tool.schema.model_validate(call.arguments)
        except ValidationError:
            raise ValueError("Invalid tool arguments") from None
        output = tool.handler(ctx, args)
        if len(json.dumps(output)) > 8000:
            raise ValueError("Tool result too large")
        return output


def decode_call(provider_data: dict) -> ToolCall:
    """Decode OpenAI-compatible function call object; never execute automatically."""
    try:
        if provider_data["type"] != "function":
            raise ValueError
        fn = provider_data["function"]
        if len(fn["arguments"]) > 4000:
            raise ValueError
        return ToolCall(name=fn["name"], arguments=json.loads(fn["arguments"]))
    except (KeyError, TypeError, ValueError, ValidationError):
        raise ValueError("Invalid provider tool call") from None


def catalogue_registry(ctx: Context, offers: dict[str, dict]) -> Registry:
    # Captured from the authenticated SQL transaction, never from prompt input.
    def lookup(current: Context, args: StrictModel):
        if ctx != current:
            raise PermissionError("Scope mismatch")
        slug = OfferArgs.model_validate(args.model_dump()).slug
        return offers.get(slug, {"status": "unknown"})

    return Registry(
        {"get_offer": Tool(OfferArgs, frozenset({"staff", "manager", "owner"}), lookup)}
    )
