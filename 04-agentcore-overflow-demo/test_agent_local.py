"""
Demo: Context Overflow — Memory Pointer Pattern with DynamoDB SessionStore

This demo shows the same before/after comparison as demo 01, but uses
DynamoDB as the state store instead of agent.state. This matches exactly
how the AgentCore production deployment works (lambda_tools/ + SessionStore).

  Test 1: Naive agent — raw JSON enters LLM context (high tokens)
  Test 2: Pointer agent — data stays in DynamoDB (low tokens)
  Test 3: AgentCore Runtime — invoke the deployed agent via boto3

The key difference from demo 01:
  demo 01: agent.state  (in-process RAM, single agent lifetime)
  demo 04: DynamoDB     (external store, survives across Lambda invocations)

Prerequisites:
  - AWS credentials configured (aws configure or environment variables)
  - DynamoDB SessionStore table deployed (run: cd cdk && cdk deploy)
  - OPENAI_API_KEY set in .env or environment
"""

import os
import json
import time
import secrets
import uuid
from datetime import datetime, timedelta

os.environ["OTEL_SDK_DISABLED"] = "true"

from dotenv import load_dotenv
load_dotenv()

from strands import Agent, tool
# Using OpenAI-compatible interface via Strands SDK (not direct OpenAI usage)
from strands.models.openai import OpenAIModel
from strands.agent.conversation_manager import SlidingWindowConversationManager

from local_tools import (
    fetch_application_logs,
    analyze_error_patterns,
    detect_latency_anomalies,
    generate_incident_report,
)

if not os.getenv("OPENAI_API_KEY"):
    raise ValueError(
        "OPENAI_API_KEY not set. Get your API key from https://platform.openai.com/api-keys "
        "then either: 1) Add OPENAI_API_KEY=your-key to a .env file, or "
        "2) Run: export OPENAI_API_KEY=your-key"
    )

MODEL = OpenAIModel(model_id="gpt-4o-mini")

QUERY = (
    "Fetch 2 hours of logs for 'api-gateway' and analyze error patterns. "
    "How many errors occurred and which services had the most?"
)


# ── Naive tool (WITHOUT memory pointer) ──────────────────────────────────────

@tool
def naive_fetch_logs(app_name: str, hours: int = 2) -> str:
    """Fetch application logs. Returns full raw JSON — no memory pointer pattern."""
    log_levels = ["INFO", "WARN", "ERROR", "DEBUG"]
    services = ["api-gateway", "auth-service", "db-connector", "cache-layer"]
    logs = []
    base = datetime.now() - timedelta(hours=hours)
    for i in range(hours * 100):
        logs.append({
            "timestamp": (base + timedelta(seconds=i)).isoformat(),
            "level": log_levels[secrets.randbelow(len(log_levels))],
            "service": services[secrets.randbelow(len(services))],
            "message": f"Event {i}",
            "duration_ms": secrets.randbelow(4991) + 10,
            "status_code": [200, 201, 400, 404, 500, 503][secrets.randbelow(6)],
        })
    return json.dumps(logs)  # Full raw JSON enters LLM context directly


# ── Token measurement ─────────────────────────────────────────────────────────

def count_context_tokens(agent) -> int:
    """Count approximate tokens from all messages in conversation history."""
    total = 0
    for msg in agent.messages:
        content = msg.get("content", [])
        if isinstance(content, str):
            total += len(content) // 4
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    if "text" in block:
                        total += len(block["text"]) // 4
                    elif "toolResult" in block:
                        for item in block["toolResult"].get("content", []):
                            if "text" in item:
                                total += len(item["text"]) // 4
                    elif "toolUse" in block:
                        total += len(json.dumps(block["toolUse"].get("input", {}))) // 4
    return total


# ── Tests ─────────────────────────────────────────────────────────────────────

def run_test_1_naive():
    """Test 1: Naive agent — raw JSON floods the LLM context."""
    print("\n" + "=" * 70)
    print("TEST 1: WITHOUT MEMORY POINTER (naive agent)")
    print("=" * 70)
    print(f"Query: {QUERY}\n")

    agent = Agent(model=MODEL, tools=[naive_fetch_logs])
    start = time.time()
    agent(QUERY)
    elapsed = time.time() - start
    tokens = count_context_tokens(agent)

    print(f"\n  Time:   {elapsed:.1f}s")
    print(f"  Tokens: {tokens:,}")
    return {"tokens": tokens, "time": elapsed}


def run_test_2_pointer():
    """Test 2: Memory Pointer Pattern — data stored in DynamoDB, pointer in context."""
    print("\n" + "=" * 70)
    print("TEST 2: WITH MEMORY POINTER PATTERN (DynamoDB SessionStore)")
    print("=" * 70)
    print(f"Query: {QUERY}\n")

    session_id = f"local-{uuid.uuid4().hex[:8]}"
    print(f"  session_id: {session_id}")

    # Inject session_id into the system prompt so the agent passes it to tools
    system_prompt = (
        f"You are a log analysis assistant. Always use session_id='{session_id}' "
        "when calling tools. Pass the pointer returned by fetch_application_logs "
        "to the analysis tools."
    )

    agent = Agent(
        model=MODEL,
        system_prompt=system_prompt,
        conversation_manager=SlidingWindowConversationManager(window_size=40),
        tools=[fetch_application_logs, analyze_error_patterns, detect_latency_anomalies, generate_incident_report],
    )

    start = time.time()
    agent(QUERY)
    elapsed = time.time() - start
    tokens = count_context_tokens(agent)

    print(f"\n  Time:   {elapsed:.1f}s")
    print(f"  Tokens: {tokens:,}")
    print(f"  Log data stored in DynamoDB — never entered LLM context")
    return {"tokens": tokens, "time": elapsed}


def run_test_3_agentcore(runtime_arn: str):
    """Test 3: Invoke the deployed AgentCore Runtime via boto3."""
    print("\n" + "=" * 70)
    print("TEST 3: AGENTCORE RUNTIME (production deployment)")
    print("=" * 70)

    import boto3

    region = os.environ.get("AWS_REGION", "us-east-1")
    client = boto3.client("bedrock-agentcore-runtime", region_name=region)

    session_id = f"prod-{uuid.uuid4().hex[:8]}"

    payload = json.dumps({
        "prompt": QUERY,
        "session_id": session_id,
    })

    print(f"  Runtime ARN: {runtime_arn}")
    print(f"  session_id:  {session_id}")
    print(f"  Query: {QUERY}\n")

    start = time.time()
    response = client.invoke_agent_runtime(
        agentRuntimeArn=runtime_arn,
        payload=payload,
        sessionId=session_id,
        qualifier="DEFAULT",
    )

    result = response.get("output", b"").decode("utf-8")
    elapsed = time.time() - start

    print(f"  Response:\n{result}")
    print(f"\n  Time: {elapsed:.1f}s")
    return {"response": result, "time": elapsed}


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 70)
    print("  CONTEXT OVERFLOW DEMO — AgentCore Production")
    print("  Naive vs Memory Pointer Pattern (DynamoDB SessionStore)")
    print("=" * 70)

    r1 = run_test_1_naive()
    r2 = run_test_2_pointer()

    print("\n" + "=" * 70)
    print("  COMPARISON")
    print("=" * 70)
    print(f"\n  {'Approach':<40} {'Tokens':>10} {'Time':>8}")
    print("  " + "-" * 60)
    print(f"  {'Test 1 — Naive (full JSON in context)':<40} {r1['tokens']:>10,} {r1['time']:>6.1f}s")
    print(f"  {'Test 2 — Memory Pointer (DynamoDB)':<40} {r2['tokens']:>10,} {r2['time']:>6.1f}s")

    if r1["tokens"] > r2["tokens"] > 0:
        reduction = (1 - r2["tokens"] / r1["tokens"]) * 100
        ratio = r1["tokens"] // r2["tokens"]
        print(f"\n  → {reduction:.0f}% fewer tokens with Memory Pointer Pattern ({ratio}x reduction)")

    print(f"\n  To run Test 3 (AgentCore Runtime), set RUNTIME_ARN and uncomment below.")
    # runtime_arn = os.environ["RUNTIME_ARN"]
    # run_test_3_agentcore(runtime_arn)
