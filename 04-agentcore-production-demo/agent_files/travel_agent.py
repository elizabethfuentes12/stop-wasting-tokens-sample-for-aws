"""Token-Efficient Travel Agent — AgentCore Runtime entry point.

Connects to AgentCore Gateway via MCP to access tools.
Applies three token-saving techniques from demos 01-03:
- MemoryPointerHook: Compresses large tool results (demo 01)
- DebounceHook: Blocks duplicate tool calls (demo 03)
- LimitToolCounts: Hard caps on tool usage (demo 03)

The Gateway handles semantic tool routing — the agent does not define tools inline.
"""

import os

import boto3
from bedrock_agentcore import BedrockAgentCoreApp
from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.tools.mcp.mcp_client import MCPClient

# Using OpenAI-compatible interface via Strands SDK (not direct OpenAI usage)
from strands.models.openai import OpenAIModel

from hooks import DebounceHook, LimitToolCounts, MemoryPointerHook

# --- Configuration from CDK environment variables ---

OPENAI_KEY_SECRET_ARN = os.environ["OPENAI_KEY_SECRET_ARN"]
GATEWAY_URL = os.environ["GATEWAY_URL"]

_region = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
_secrets = boto3.client("secretsmanager", region_name=_region)

_openai_api_key = _secrets.get_secret_value(SecretId=OPENAI_KEY_SECRET_ARN)["SecretString"]


# --- Token-saving hooks (demos 01 + 03 techniques) ---

HOOKS = [
    # Demo 01: Compress large search results before they enter context
    MemoryPointerHook(threshold_bytes=5000),
    # Demo 03: Block duplicate tool calls in sliding window
    DebounceHook(window_size=3),
    # Demo 03: Hard limits per tool per invocation
    LimitToolCounts(
        max_tool_counts={
            "search_flights": 3,
            "search_hotels": 3,
            "start_price_comparison": 2,
            "check_price_status": 5,
            "book_flight": 2,
            "book_hotel": 2,
        }
    ),
]

SYSTEM_PROMPT = (
    "You are a travel planning assistant. Help users search for flights and hotels, "
    "compare prices, and make bookings.\n\n"
    "WORKFLOW:\n"
    "1. Search flights and/or hotels based on the user's request.\n"
    "2. For price comparisons, use start_price_comparison (returns a job ID), then "
    "   check_price_status to poll for results. Do NOT block waiting.\n"
    "3. When booking, use book_flight or book_hotel — they return clear SUCCESS or FAILED.\n"
    "4. If a tool call is BLOCKED by the system, do NOT retry with the same parameters.\n\n"
    "IMPORTANT:\n"
    "- Tool results may be stored as memory pointers (compressed). "
    "  Use the preview information provided — do NOT re-call the same search.\n"
    "- Each tool has a maximum call limit. Use results efficiently.\n"
    "- Present booking confirmations clearly with the confirmation ID and total price."
)

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload, context=None):
    """Entry point for AgentCore Runtime invocations."""
    model = OpenAIModel(model_id="gpt-4o-mini", client_args={"api_key": _openai_api_key})

    mcp_client = MCPClient(lambda: streamablehttp_client(GATEWAY_URL))

    with mcp_client:
        tools = mcp_client.list_tools_sync()
        agent = Agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT, hooks=HOOKS)

        prompt = payload if isinstance(payload, str) else payload.get("prompt", "")
        result = agent(prompt)
        return str(result)


if __name__ == "__main__":
    app.run()
