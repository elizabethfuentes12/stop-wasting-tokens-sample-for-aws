# stop-wasting-tokens-sample-for-aws

Three Strands Agents demos (OpenAI `gpt-4o-mini` via `OpenAIModel`) that show why agents waste tokens and how to fix it.

## Structure
- `01-context-overflow-demo/`: Memory Pointer Pattern (`tools.py`, `test_context_overflow.py`, `quick_test.py`, `swarm_demo.py`, notebooks).
- `02-mcp-timeout-demo/`: MCP slow/failing tools vs async handleId (`mcp_server.py`, `test_mcp_timeout.py`, notebook).
- `03-reasoning-loops-demo/`: DebounceHook, SUCCESS/FAILED states, LimitToolCounts (`hooks.py`, `tools.py`, `test_reasoning_loops.py`, notebook).
- `images/`: charts and diagrams used by the READMEs.

## Commands
Each demo has its own `requirements.txt` and `.env.example` (copy to `.env`, set `OPENAI_API_KEY`).
```bash
cd <demo-dir>
python3.10+ -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python test_context_overflow.py   # 01 (also quick_test.py, swarm_demo.py)
.venv/bin/python test_mcp_timeout.py        # 02 (~35s)
.venv/bin/python test_reasoning_loops.py    # 03
```

## Dependencies
Python 3.10+ (required by strands-agents, mcp, python-dotenv). Pinned in all demos: `strands-agents[openai]==1.69.0`, `python-dotenv==1.2.4`, `jupyter==1.1.1`; demo 02 also `mcp==1.30.0`. Needs `OPENAI_API_KEY` (never commit it). No Docker.

## Conventions / gotchas
- Demo 02 must keep `mcp<2`: mcp 2.x removed `mcp.server.FastMCP`, so `mcp_server.py` fails with ImportError.
- `strands-agents-tools` is deprecated and unused; do not import `strands_tools`.
- Public repo: no account IDs, keys or notebook outputs with secrets.
- Results in READMEs vary per run (LLM behavior).

## State
- Pinned dependencies and removed `strands-agents-tools` (PR #1).
- Fixed `PERSISTENT_PROMPT`/`BUDGET_QUERY` NameError in `03-reasoning-loops-demo/test_reasoning_loops.py` (scenarios 1 and 2 never ran).
- READMEs say Python 3.10+ (was 3.9+).
