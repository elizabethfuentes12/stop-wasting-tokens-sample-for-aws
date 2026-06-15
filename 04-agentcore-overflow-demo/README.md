# 04 — Context Overflow: Memory Pointer Pattern with AgentCore

**Problem:** Large tool outputs (logs, datasets) flood the LLM context window, wasting tokens and causing context overflow.

**Solution:** Memory Pointer Pattern — Lambda tools store large data in DynamoDB and return only a short pointer key. Subsequent tools resolve the pointer from DynamoDB directly, so raw data never enters the LLM context.

> This demo uses Strands Agents with an AgentCore Gateway and Runtime. Similar patterns can be applied in LangGraph, AutoGen, or other agent frameworks.

---

## How it works

```
Without pointer pattern:
  fetch_logs() → 5MB JSON → LLM context → analyze() → context overflow

With Memory Pointer Pattern:
  fetch_logs() → stores 5MB in DynamoDB → returns "logs-api-gateway" (pointer)
  analyze("logs-api-gateway") → reads 5MB from DynamoDB → returns 200B summary
  
  LLM context at all times: only pointers and summaries
```

### State store comparison

| Demo 01 (local) | Demo 04 (AgentCore) |
|-----------------|----------------------|
| `agent.state` | DynamoDB `SessionStore` |
| In-process RAM | External, persisted |
| One agent lifetime | Survives across Lambda invocations |
| No session isolation | `session_id` namespaces data per user |

---

## Structure

```
04-agentcore-overflow-demo/
├── local_tools.py              # Strands tools using DynamoDB (local testing)
├── test_agent_local.py         # Before/after comparison + AgentCore invoke
├── config.py                   # Table name config
├── requirements.txt
│
├── tool_schemas/
│   └── tools.json              # Tool definitions for AgentCore Gateway
│
├── lambda_tools/               # Production Lambda functions (one per tool)
│   ├── fetch_application_logs/
│   ├── analyze_error_patterns/
│   ├── detect_latency_anomalies/
│   └── generate_incident_report/
│
├── agent_files/
│   ├── log_analysis_agent.py   # AgentCore Runtime entry point
│   └── requirements.txt
│
├── cdk/                        # CDK stack (Infrastructure as Code)
│   ├── app.py
│   ├── stack.py                # DynamoDB + Secrets + Gateway + Runtime
│   ├── cdk.json
│   ├── requirements.txt
│   └── agentcore/
│       ├── agentcore_gateway.py
│       ├── agentcore_role.py
│       └── agentcore_runtime.py
│
└── deploy_agentcore.ipynb      # Deploy with boto3 (no CDK required)
```

---

## Quick Start

### Option A — CDK

```bash
# 1. Deploy infrastructure
cd cdk
uv venv && uv pip install -r requirements.txt
cdk deploy

# 2. Package and upload agent code
cd ../agent_files
uv pip install -r requirements.txt -t deployment_package/
cp log_analysis_agent.py deployment_package/
cd deployment_package && zip -r ../deployment_package.zip . && cd ..

# 3. Run tests
cd ..
cp .env.example .env   # add OPENAI_API_KEY
uv venv && uv pip install -r requirements.txt
uv run test_agent_local.py
```

### Option B — boto3 notebook

Open `deploy_agentcore.ipynb` and run all cells. No CDK required — the notebook creates all AWS resources directly via boto3 and tests the deployed agent.

---

## DynamoDB SessionStore schema

| Attribute | Type | Description |
|-----------|------|-------------|
| `session_id` (PK) | String | Identifies the user/conversation session |
| `pointer` (SK) | String | Data key (e.g. `logs-payment-service`) |
| `data` | String | JSON-encoded log events |
| `ttl` | Number | Unix timestamp — auto-deleted after 1 hour |

---

## Token comparison

| Approach | Tokens in LLM context | Data outside context |
|----------|-----------------------|----------------------|
| Naive (full JSON) | ~15,000+ | 0 bytes |
| Memory Pointer Pattern | ~500 | 5MB+ in DynamoDB |

---

## Prerequisites

- Python 3.11+
- AWS credentials with DynamoDB, Lambda, Secrets Manager, and AgentCore permissions
- `OPENAI_API_KEY` set in `.env` or environment

---

## Contributing

Contributions are welcome! See [CONTRIBUTING](../../../CONTRIBUTING.md) for more information.

---

## Security

If you discover a potential security issue in this project, notify AWS/Amazon Security via the [vulnerability reporting page](http://aws.amazon.com/security/vulnerability-reporting/). Please do **not** create a public GitHub issue.

---

## License

This library is licensed under the MIT-0 License. See the [LICENSE](../../../LICENSE) file for details.
