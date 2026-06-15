# Deploy Token-Efficient AI Agents on Amazon Bedrock AgentCore

AI agents waste tokens through context overflow, tool timeouts, and reasoning loops. This demo deploys a production-ready travel agent on [Amazon Bedrock AgentCore](https://aws.amazon.com/bedrock/agentcore/) that combines all three token-saving techniques from demos 01-03, with built-in CloudWatch observability for monitoring token usage.

This demo uses [Strands Agents](https://strandsagents.com). Similar patterns can be applied in LangGraph, CrewAI, or other agent frameworks supported by AgentCore.

---

## What This Demo Shows

### From Local Prototypes to Production

Demos 01-03 introduce three techniques for preventing token waste. This demo takes all three to production on AgentCore:

| Technique | Local Demo | Production Implementation |
|-----------|-----------|---------------------------|
| **Memory Pointer Pattern** | Demo 01 — `tool_context.agent.state` | `MemoryPointerHook` — intercepts `AfterToolCallEvent.result`, compresses large outputs |
| **Async HandleId Pattern** | Demo 02 — FastMCP server with `start_long_job` | Lambda `start_price_comparison` + DynamoDB job queue + async worker |
| **Debounce + Hard Limits** | Demo 03 — `DebounceHook` + `LimitToolCounts` | Same hooks deployed on AgentCore Runtime |

### What AgentCore Adds

| Feature | What It Does | Why It Matters |
|---------|-------------|----------------|
| **Runtime** | Serverless agent hosting (pay-per-second) | No containers, auto-scaling, session isolation |
| **Gateway** | MCP (Model Context Protocol) semantic tool routing | One endpoint for all tools, automatic discovery |
| **Observability** | Built-in CloudWatch traces, metrics, APM | Zero-config monitoring of token usage, latency, errors |

---

## Architecture

![Token-Efficient Travel Agent architecture on Amazon Bedrock AgentCore with Gateway, Lambda tools, DynamoDB, and CloudWatch observability](images/architecture.svg)

---

## How Do the Token-Saving Hooks Work in Production?

### 1. MemoryPointerHook (Demo 01 technique)

In local demos, tools call `tool_context.agent.state.set()` directly. In production, Lambda tools behind Gateway return raw results — they cannot access agent state. The hook solves this by intercepting at the framework level:

```python
class MemoryPointerHook(HookProvider):
    """Intercepts AfterToolCallEvent — if result > threshold, store in
    agent.state and replace with compact summary + pointer."""

    def _compress_large_results(self, event: AfterToolCallEvent) -> None:
        result_bytes = len(full_text.encode("utf-8"))
        if result_bytes > self.threshold_bytes:
            # Store full result, replace with pointer
            event.result["content"] = [{"text": f"[POINTER: {pointer_key} | {result_bytes:,} bytes]"}]
```

### 2. Async HandleId Pattern (Demo 02 technique)

Instead of blocking 12+ seconds on sync API calls, the agent uses two Lambda tools:

1. `start_price_comparison` — Creates job in DynamoDB, triggers async worker, returns job ID in <1s
2. `check_price_status` — Polls DynamoDB for results (PROCESSING → COMPLETED)

### 3. DebounceHook + LimitToolCounts (Demo 03 techniques)

Copied directly from demo 03 — these hooks work identically on AgentCore Runtime:

- **DebounceHook**: Blocks duplicate `(tool_name, input)` tuples in a sliding window
- **LimitToolCounts**: Hard caps per tool per invocation (e.g., `search_flights: 3`)

---

## Quick Start

### Prerequisites

This demo requires an AWS account and OpenAI API access, which may have associated costs. See [AWS Free Tier](https://aws.amazon.com/free/) and [OpenAI pricing](https://openai.com/pricing) for details.

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- [AWS CDK](https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html) (Cloud Development Kit) v2
- AWS CLI with configured credentials
- OpenAI API key ([get one here](https://platform.openai.com/api-keys))

### Local Testing (Part 1 + 2)

```bash
# 1. Install dependencies
uv venv && uv pip install -r requirements.txt

# 2. Set environment variables
export OPENAI_API_KEY=sk-...
export AWS_DEFAULT_REGION=us-east-1

# 3. Seed DynamoDB tables with sample data
uv run python seed_data.py

# 4. Open the notebook
jupyter notebook test_agent_local.ipynb
```

### Production Deployment (Part 3 + 4)

```bash
# 1. Build the agent deployment package
./create_deployment_package.sh

# 2. Deploy the CDK stack
cd cdk
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cdk bootstrap  # first time only
cdk deploy TokenEfficientTravelAgentStack

# 3. Store your OpenAI key in Secrets Manager
# Go to AWS Console > Secrets Manager > /TokenEfficientTravelAgentStack/openai-api-key

# 4. Seed production tables
cd .. && uv run python seed_data.py

# 5. Run the notebook (Parts 3 + 4)
jupyter notebook test_agent_local.ipynb
```

---

## Files

| File | Purpose |
|------|---------|
| `hooks.py` | `MemoryPointerHook` + `DebounceHook` + `LimitToolCounts` — all three token-saving hooks |
| `local_tools.py` | Strands `@tool` functions for local testing (naive + optimized variants) |
| `config.py` | DynamoDB table names and configuration |
| `seed_data.py` | Seeds 12 flights and 10 hotels into DynamoDB |
| `test_agent_local.ipynb` | 4-part notebook: naive vs optimized (local) + AgentCore + observability |
| `agent_files/travel_agent.py` | AgentCore Runtime entry point with all 3 hooks |
| `agent_files/hooks.py` | Copy of hooks for deployment package |
| `lambda_tools/` | 8 Lambda functions (search, book, async price comparison) |
| `tool_schemas/tools.json` | MCP tool definitions for Gateway registration |
| `cdk/stack.py` | CDK stack: DynamoDB + Gateway + Runtime + Secrets Manager |
| `cdk/agentcore/` | Reusable CDK constructs for AgentCore resources |
| `create_deployment_package.sh` | Builds deployment zip for AgentCore Runtime (ARM64) |

---

## What Does the Notebook Test?

| Part | What It Tests | Key Metric |
|------|--------------|------------|
| **Part 1 — Naive** | Agent without hooks, sync tools, raw results | High tokens, slow, many calls |
| **Part 2 — Optimized** | Agent with 3 hooks + async tools | Lower tokens, faster, fewer calls |
| **Part 3 — AgentCore** | Production agent on Runtime | Same optimized behavior in production |
| **Part 4 — Observability** | CloudWatch traces and metrics | Token usage visible in APM dashboard |

---

## How Does AgentCore Observability Work?

AgentCore Runtime provides **built-in CloudWatch observability with zero configuration**. The `strands-agents[otel]` and `aws-opentelemetry-distro` packages in the agent's `requirements.txt` enable auto-instrumentation.

### What you get for free

- **Invocation traces**: Every agent call traced with tool calls, model calls, and latencies
- **Token metrics**: Input/output tokens tracked per invocation
- **Service maps**: Visual dependency graph (agent → gateway → tools)
- **Span waterfalls**: Drill into individual invocations to see timing breakdown
- **Error tracking**: Failed tool calls and exceptions surfaced automatically

### How to view

1. Open the [CloudWatch Console](https://console.aws.amazon.com/cloudwatch/)
2. Navigate to **Application Signals** > **Services**
3. Find `TokenEfficientTravelAgent` in the service list
4. Enable tracing in **Settings** > **Traces** (one-time setup)

No custom dashboards, no OTEL exporters to configure, no code changes needed.

---

## Troubleshooting

| Symptom | Resolution |
|---------|------------|
| `OPENAI_API_KEY not set` | Export your key: `export OPENAI_API_KEY=sk-...` |
| CDK deploy fails with `AgentCore not available` | AgentCore requires specific AWS regions — verify your region supports it |
| `deployment_package.zip` not found | Run `./create_deployment_package.sh` before `cdk deploy` |
| Agent returns empty response | Check Secrets Manager — the OpenAI key must be populated after deploy |
| Traces not visible in CloudWatch | Enable tracing in CloudWatch Console > Settings > Traces |
| `compare_prices_sync` times out locally | Expected for the naive agent (12s sleep) — demonstrates the timeout problem |
| `check_price_status` returns PROCESSING | The async worker Lambda takes ~8s — poll again after a few seconds |

---

## FAQ

### Can I use a different LLM instead of OpenAI?

Yes. The agent uses [Strands Agents](https://strandsagents.com/docs/user-guide/concepts/model-providers/), which supports Amazon Bedrock, Anthropic, Ollama, and other providers. Change `OpenAIModel` to `BedrockModel` or `AnthropicModel` in `travel_agent.py`.

### Do the hooks work with any agent framework?

The `MemoryPointerHook`, `DebounceHook`, and `LimitToolCounts` use the [Strands Hooks API](https://strandsagents.com/docs/user-guide/concepts/agents/hooks/). Other frameworks have similar interception mechanisms — LangGraph uses middleware, CrewAI uses callbacks.

### Does AgentCore replace the need for these hooks?

No. AgentCore provides infrastructure (runtime, gateway, observability) but does not manage context window size, detect reasoning loops, or handle tool timeouts. These are framework-level concerns that the hooks address. See the [AgentCore documentation](https://docs.aws.amazon.com/bedrock-agentcore/) for details on what each service provides.

### How much does this cost to deploy?

AgentCore Runtime charges per-second for active CPU/memory (no charge during I/O wait). Lambda tools are billed per invocation. DynamoDB uses on-demand billing. For testing, costs are minimal. See [AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/) for details.

---

## References

### Research

- [Solving Context Window Overflow in AI Agents](https://arxiv.org/html/2511.22729v1) — IBM Research (Memory Pointer Pattern)

### Implementation

- [Strands Agents](https://strandsagents.com) — Agent framework
- [Strands Hooks API](https://strandsagents.com/docs/user-guide/concepts/agents/hooks/) — Hook system for `BeforeToolCallEvent` and `AfterToolCallEvent`
- [Amazon Bedrock AgentCore](https://aws.amazon.com/bedrock/agentcore/) — Managed agent deployment
- [AgentCore Observability](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability.html) — Built-in CloudWatch integration
- [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) — Tool communication standard

---

## Contributing

Contributions are welcome! See [CONTRIBUTING](../../CONTRIBUTING.md) for more information.

---

## Security

If you discover a potential security issue in this project, notify AWS/Amazon Security via the [vulnerability reporting page](http://aws.amazon.com/security/vulnerability-reporting/). Please do **not** create a public GitHub issue.

---

## License

This library is licensed under the MIT-0 License. See the [LICENSE](../../LICENSE) file for details.
