"""The real UML-MCP app plus the fixtures the MCP conformance suite calls by name.

``@modelcontextprotocol/conformance`` checks things like image content or input-required
results through tools, prompts and resources with fixed ``test_*`` names. UML-MCP must
not ship those, so CI serves this module instead of ``app:app``: requests still go
through the same HTTP app, middleware and FastMCP server as production.

    uv run uvicorn tests.mcp_conformance_server:app --port 8766
    npx -y @modelcontextprotocol/conformance@0.2.0-alpha.9 server \
        --url http://127.0.0.1:8766/mcp --suite all --spec-version 2026-07-28

Never deploy this module.
"""

from __future__ import annotations

# The app goes first: it sets FastMCP's security defaults (Host and Origin checks) in the
# environment, and FastMCP reads them once, on import.
from app import app  # isort: skip

import asyncio
import base64
import json
from typing import Annotated, Any

import mcp.types as mt
from fastmcp import Context
from fastmcp.prompts import Message, PromptResult
from fastmcp.resources import ResourceContent, ResourceResult
from fastmcp.tools import Tool, ToolResult
from mcp.shared.exceptions import MCPError
from pydantic import Field

from mcp_core.core.server import get_mcp_server

__all__ = ["app"]

mcp = get_mcp_server()

PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIA"
    "X8jx0gAAAABJRU5ErkJggg=="
)
#: A valid WAV header with no samples.
WAV = base64.b64encode(
    b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x40\x1f\x00\x00"
    b"\x80\x3e\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
).decode()


def _text(value: str) -> mt.TextContent:
    return mt.TextContent(type="text", text=value)


def _image() -> mt.ImageContent:
    return mt.ImageContent(type="image", data=PNG, mime_type="image/png")


def _embedded(uri: str, text: str, mime: str = "text/plain") -> mt.EmbeddedResource:
    return mt.EmbeddedResource(
        type="resource",
        resource=mt.TextResourceContents(uri=uri, mime_type=mime, text=text),
    )


# --------------------------------------------------------------------- tool content


@mcp.tool
def test_image_content() -> ToolResult:
    """Return image content."""
    return ToolResult(content=[_image()])


@mcp.tool
def test_audio_content() -> ToolResult:
    """Return audio content."""
    return ToolResult(
        content=[mt.AudioContent(type="audio", data=WAV, mime_type="audio/wav")]
    )


@mcp.tool
def test_embedded_resource() -> ToolResult:
    """Return an embedded resource."""
    return ToolResult(
        content=[
            _embedded(
                "test://embedded-resource", "This is an embedded resource content."
            )
        ]
    )


@mcp.tool
def test_multiple_content_types() -> ToolResult:
    """Return text, image and resource content together."""
    data = json.dumps({"test": "data", "value": 123})
    return ToolResult(
        content=[
            _text("Multiple content types test:"),
            _image(),
            _embedded("test://mixed-content-resource", data, "application/json"),
        ]
    )


@mcp.tool
async def test_tool_with_progress(ctx: Context) -> str:
    """Report progress three times."""
    for done in (0, 50, 100):
        await ctx.report_progress(done, 100)
        await asyncio.sleep(0.05)
    return "Progress complete"


@mcp.tool
def test_custom_header(
    region: Annotated[str, Field(json_schema_extra={"x-mcp-header": "Region"})],
) -> str:
    """Take an argument that is mirrored in the ``Mcp-Param-Region`` header."""
    return f"region={region}"


_SCHEMA_2020_12: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "$defs": {
        "address": {
            "$anchor": "addressDef",
            "type": "object",
            "properties": {"street": {"type": "string"}, "city": {"type": "string"}},
        }
    },
    "properties": {
        "name": {"type": "string"},
        "address": {"$ref": "#/$defs/address"},
        "contactMethod": {"type": "string", "enum": ["phone", "email"]},
        "phone": {"type": "string"},
        "email": {"type": "string"},
    },
    "allOf": [{"anyOf": [{"required": ["phone"]}, {"required": ["email"]}]}],
    "if": {
        "properties": {"contactMethod": {"const": "phone"}},
        "required": ["contactMethod"],
    },
    "then": {"required": ["phone"]},
    "else": {"required": ["email"]},
    "additionalProperties": False,
}


class _SchemaTool(Tool):
    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        return ToolResult(content=[_text(json.dumps(arguments))])


mcp.add_tool(
    _SchemaTool(
        name="json_schema_2020_12_tool",
        description="Tool with JSON Schema 2020-12 features",
        parameters=_SCHEMA_2020_12,
    )
)


# ------------------------------------------------------------- resources and prompts


@mcp.resource("test://static-text", mime_type="text/plain")
def static_text() -> str:
    return "This is the content of the static text resource."


@mcp.resource("test://static-binary", mime_type="image/png")
def static_binary() -> ResourceResult:
    return ResourceResult(
        contents=[ResourceContent(base64.b64decode(PNG), mime_type="image/png")]
    )


@mcp.resource("test://template/{id}/data", mime_type="application/json")
def template_data(id: str) -> str:
    return json.dumps({"id": id, "templateTest": True, "data": f"Data for ID: {id}"})


@mcp.prompt
def test_simple_prompt() -> str:
    """A prompt without arguments."""
    return "This is a simple prompt for testing."


@mcp.prompt
def test_prompt_with_arguments(arg1: str, arg2: str) -> str:
    """A prompt with two arguments."""
    return f"Prompt with arguments: arg1='{arg1}', arg2='{arg2}'"


@mcp.prompt
def test_prompt_with_embedded_resource(resourceUri: str) -> PromptResult:
    """A prompt that embeds the given resource."""
    embedded = _embedded(resourceUri, "Embedded resource content for testing.")
    return PromptResult(
        messages=[
            Message(embedded),
            Message("Please process the embedded resource above."),
        ]
    )


@mcp.prompt
def test_prompt_with_image() -> PromptResult:
    """A prompt with an image."""
    return PromptResult(
        messages=[Message(_image()), Message("Please analyze the image above.")]
    )


# ------------------------------------------------------------ input-required results


def _elicit(message: str, name: str, kind: str = "string") -> mt.ElicitRequest:
    return mt.ElicitRequest(
        params=mt.ElicitRequestFormParams(
            mode="form",
            message=message,
            requested_schema={
                "type": "object",
                "properties": {name: {"type": kind}},
                "required": [name],
            },
        )
    )


def _sample(question: str, max_tokens: int) -> mt.CreateMessageRequest:
    message = mt.SamplingMessage(role="user", content=_text(question))
    return mt.CreateMessageRequest(
        params=mt.CreateMessageRequestParams(messages=[message], max_tokens=max_tokens)
    )


def _ask(state: str | None = None, **requests: Any) -> mt.InputRequiredResult:
    return mt.InputRequiredResult(input_requests=requests, request_state=state)


def _answer(ctx: Context, key: str, field: str) -> Any:
    """The accepted form value, or ``None`` when it is missing or malformed."""
    content = getattr((ctx.input_responses or {}).get(key), "content", None)
    return content.get(field) if isinstance(content, dict) else None


@mcp.tool
def test_input_required_result_elicitation(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """Ask for a name, then greet."""
    name = _answer(ctx, "user_name", "name")
    if not isinstance(name, str):
        return _ask(user_name=_elicit("What is your name?", "name"))
    return f"Hello, {name}!"


@mcp.tool
def test_input_required_result_sampling(ctx: Context) -> str | mt.InputRequiredResult:
    """Ask the client's model a question, then return its answer."""
    reply = (ctx.input_responses or {}).get("capital_question")
    if reply is None:
        return _ask(capital_question=_sample("What is the capital of France?", 100))
    return getattr(getattr(reply, "content", None), "text", "") or "no answer"


@mcp.tool
def test_input_required_result_list_roots(ctx: Context) -> str | mt.InputRequiredResult:
    """Ask for the client's roots, then list them."""
    reply = (ctx.input_responses or {}).get("client_roots")
    if reply is None:
        return _ask(client_roots=mt.ListRootsRequest())
    return "Roots: " + ", ".join(str(r.uri) for r in getattr(reply, "roots", []))


@mcp.tool
def test_input_required_result_request_state(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """Round-trip an opaque state."""
    if ctx.request_state is None or _answer(ctx, "confirm", "ok") is None:
        return _ask("confirming", confirm=_elicit("Please confirm", "ok", "boolean"))
    return "state-ok" if ctx.request_state == "confirming" else "state-mismatch"


@mcp.tool
def test_input_required_result_tampered_state(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """Return a sealed state; FastMCP refuses it when it comes back modified."""
    if ctx.request_state is None:
        return _ask("sealed", confirm=_elicit("Please confirm", "ok", "boolean"))
    return "state-ok"


@mcp.tool
def test_input_required_result_multiple_inputs(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """Ask for three kinds of input at once."""
    if not {"user_name", "greeting", "client_roots"} <= set(ctx.input_responses or {}):
        return _ask(
            "collecting",
            user_name=_elicit("What is your name?", "name"),
            greeting=_sample("Generate a greeting", 50),
            client_roots=mt.ListRootsRequest(),
        )
    return f"All inputs received for {_answer(ctx, 'user_name', 'name')}"


@mcp.tool
def test_input_required_result_multi_round(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """Ask twice, carrying the first answer in the state."""
    state = json.loads(ctx.request_state or "{}")
    name = state.get("name") or _answer(ctx, "step1", "name")
    if name is None:
        return _ask(
            json.dumps({"round": 1}),
            step1=_elicit("Step 1: What is your name?", "name"),
        )
    color = _answer(ctx, "step2", "color")
    if color is None:
        return _ask(
            json.dumps({"round": 2, "name": name}),
            step2=_elicit("Step 2: What is your favorite color?", "color"),
        )
    return f"{name} likes {color}"


@mcp.tool
def test_input_required_result_capabilities(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """Ask only for input kinds the client declared."""
    caps = ctx.session.client_capabilities
    requests: dict[str, Any] = {}
    if caps is not None and caps.elicitation is not None:
        requests["user_name"] = _elicit("What is your name?", "name")
    if caps is not None and caps.sampling is not None:
        requests["greeting"] = _sample("Generate a greeting", 50)
    return _ask(**requests) if requests else "No supported input kinds"


@mcp.prompt
def test_input_required_result_prompt(
    ctx: Context,
) -> str | mt.InputRequiredResult:
    """A prompt that needs input first."""
    context = _answer(ctx, "user_context", "context")
    if context is None:
        question = "What context should the prompt use?"
        return _ask(user_context=_elicit(question, "context"))
    return f"Use this context: {context}"


# ------------------------------------------------------------------ stateless server


@mcp.tool
def test_missing_capability(ctx: Context) -> str:
    """Require the sampling capability."""
    caps = ctx.session.client_capabilities
    if caps is None or caps.sampling is None:
        raise MCPError(
            code=mt.MISSING_REQUIRED_CLIENT_CAPABILITY,
            message="This tool needs the sampling capability",
            data={"requiredCapabilities": {"sampling": {}}},
        )
    return "sampling available"


@mcp.tool
async def test_streaming_elicitation(ctx: Context) -> str:
    """Stream progress; never a server-to-client request."""
    await ctx.report_progress(1, 1)
    return "done"


@mcp.tool
async def test_logging_tool(ctx: Context) -> str:
    """Log a message, which reaches only clients that asked for a log level."""
    await ctx.info("conformance log message")
    return "logged"


@mcp.tool
async def test_trigger_tool_change() -> str:
    """Announce a changed tool list."""
    await mcp.notify_tools_changed()
    return "tools changed"


@mcp.tool
async def test_trigger_prompt_change() -> str:
    """Announce a changed prompt list."""
    await mcp.notify_prompts_changed()
    return "prompts changed"
