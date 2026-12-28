# AGENTS.md

Three independent Strands Agents demos (Python 3.10+, `strands-agents[openai]==1.69.0`, model `gpt-6-luna` via `OpenAIModel`) on why agents waste tokens and how to fix it. Each `NN-*-demo/` folder is self-contained; the READMEs explain the demos.

## Commands

Run from inside a demo folder. Copy `.env.example` to `.env` and set `OPENAI_API_KEY` first (scripts exit with a ValueError without it).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python test_context_overflow.py   # 01 (also quick_test.py, swarm_demo.py)
.venv/bin/python test_mcp_timeout.py        # 02 (about 35s)
.venv/bin/python test_reasoning_loops.py    # 03
```

There is no lint or build step and no Docker. The `test_*.py` files are live demos against the OpenAI API, not offline unit tests.

## Gotchas

- Demo 02 must keep `mcp<2` (pinned `mcp==1.30.0`): mcp 2.x removed `mcp.server.FastMCP`, so `mcp_server.py` fails with ImportError.
- `strands-agents-tools` is deprecated and intentionally absent; do not add it or import `strands_tools`.
- Each demo pins its own `requirements.txt`; keep the `strands-agents`, `python-dotenv` and `jupyter` pins identical across demos.
- Each `test_*.ipynb` mirrors its `test_*.py`; change both together.
- Results quoted in READMEs vary per run because LLM behavior varies.
- `*/images/generate_chart.py` regenerates the chart PNGs (needs `matplotlib` and `numpy`, not in requirements); root `images/` holds diagrams used by the READMEs.

## Boundaries

- Always: keep the Python 3.10+ requirement consistent between READMEs and this file.
- Ask first: adding a dependency or changing a pin; changing the model id.
- Never: commit `.env`, API keys, account IDs, or notebook outputs containing secrets.
