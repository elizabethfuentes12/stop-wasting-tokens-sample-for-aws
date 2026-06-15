"""Log Analysis Agent — AgentCore Runtime entry point.

Connects to AgentCore Gateway via MCP (Model Context Protocol) to access tools.
The Gateway handles semantic tool routing — the agent does not define tools inline.

Memory Pointer Pattern in production:
  1. Agent calls fetch_application_logs → Lambda stores logs in DynamoDB, returns pointer
  2. Agent calls analyze_error_patterns(pointer) → Lambda reads from DynamoDB, returns summary
  3. Agent calls detect_latency_anomalies(pointer) → Lambda reads from DynamoDB, returns summary
  4. Agent calls generate_incident_report(errors, latency) → returns final report

At no point do raw log bytes enter the LLM context.
"""

import json
import os

import boto3
from bedrock_agentcore import BedrockAgentCoreApp
from strands import Agent
from strands.tools.mcp.mcp_client import MCPClient
from mcp.client.streamable_http import streamablehttp_client

# Using OpenAI-compatible interface via Strands SDK (not direct OpenAI usage)
from strands.models.openai import OpenAIModel

OPENAI_KEY_SECRET_ARN = os.environ["OPENAI_KEY_SECRET_ARN"]
GATEWAY_URL = os.environ["GATEWAY_URL"]

_region = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
_secrets = boto3.client("secretsmanager", region_name=_region)
_openai_api_key = _secrets.get_secret_value(SecretId=OPENAI_KEY_SECRET_ARN)["SecretString"]

SYSTEM_PROMPT = (
    "You are a log analysis assistant. When asked to analyze application logs:\n\n"
    "1. Call fetch_application_logs with the app_name and session_id to store logs in DynamoDB.\n"
    "2. Pass the returned pointer and session_id to analyze_error_patterns.\n"
    "3. Pass the same pointer and session_id to detect_latency_anomalies.\n"
    "4. Call generate_incident_report with both analysis results.\n\n"
    "IMPORTANT: The session_id is provided in the request payload. Always use it consistently "
    "across all tool calls so the tools can retrieve data from the same DynamoDB session.\n"
    "Never attempt to process raw log data directly — always use the pointer pattern."
)

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload, context=None):
    """Entry point for AgentCore Runtime invocations."""
    model = OpenAIModel(model_id="gpt-4o-mini", client_args={"api_key": _openai_api_key})

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            payload = {"prompt": payload}

    prompt = payload.get("prompt", "")
    session_id = payload.get("session_id", "default")

    # Inject session_id into the prompt so the agent uses it consistently
    full_prompt = f"[session_id: {session_id}]\n{prompt}"

    mcp_client = MCPClient(lambda: streamablehttp_client(GATEWAY_URL))
    with mcp_client:
        tools = mcp_client.list_tools_sync()
        agent = Agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT)
        result = agent(full_prompt)
        return str(result)


if __name__ == "__main__":
    app.run()
