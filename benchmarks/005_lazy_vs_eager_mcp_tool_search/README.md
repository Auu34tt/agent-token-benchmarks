# Deferred `tool_search` vs. Eager 60-Tool Dump vs. Dynamic RAG Prefilter

**Automated reproducible benchmark** comparing three MCP tool-catalog loading strategies across 60 tools (4 servers: `github`, `postgres`, `cloudflare`, `slack`) over a 15-turn prompt-cached coding session (`0.05×` cache read, `1.25×` cache write — late-2026 Claude Code / OpenAI Codex rates).

> **Scope & Honesty Note:** Measured savings apply strictly to MCP tool-catalog prefix overhead and 15-turn cached input cost units (`est_tokens = ceil(chars / 4)` reported alongside exact UTF-8 bytes, characters, and line counts), **not** total monthly billing across all workloads.

![MCP Tool Catalog 15-Turn Cached Cost Chart](./chart.svg)

## Key Finding: The Dynamic RAG Cache-Busting Trap

Swapping a fresh Top-6 subset of MCP tool schemas into the system/tool prefix per turn looks tiny on Turn 1 (`1,231` est. tokens vs `12,213` for Eager All-60). **However**, mutating the tool prefix on turns 1, 4, 8, and 12 invalidates the `0.05×` prompt cache and forces a `1.25×` rewrite across the entire system prompt and conversation history — making Dynamic RAG **`+25.9%` MORE expensive** than dumping all 60 tools upfront!

By contrast, **Deferred `tool_search` (append-only lazy discovery)** keeps a tiny static `tool_search` schema + sorted tool-name index in the cached prefix (`448` est. tokens, **`-96.3%`** vs Eager) and loads only the 5 actually needed schemas (`1,029` est. tokens total) via append-only tool responses — achieving **0 cache busts**, **`-45.8%`** effective cost vs Eager, **`-57.0%`** vs Dynamic RAG, and **`0.0%` schema info-loss** on invoked tools.

## Exact Measured Results

### 1. Single-Turn Tool-Catalog Prefix Payload (60 Tools)

| Strategy | UTF-8 Bytes | Chars | Lines | Est. Tokens | vs. Eager Prefix |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Eager All-60 Tools (compact JSON)** | 48,852 | 48,852 | 1 | 12,213 | Baseline |
| **Dynamic RAG Top-6 Prefilter** | 4,923 | 4,923 | 1 | 1,231 | -89.9% (busts cache!) |
| **Deferred `tool_search` + Name Index** | **1,791** | **1,791** | **61** | **448** | **-96.3%** |

### 2. 15-Turn Prompt-Cached Session (`0.05×` Read / `1.25×` Write)

| Strategy | Cache Writes / Busts | Raw Input Tokens (15 Turns) | Effective Cost Units | vs. Eager | vs. Dynamic RAG |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Dynamic RAG Top-6 (Trap)** | 4 | 148,965 | 58,237.1 | **+25.9% worse** | Baseline |
| **Eager All-60 Tools** | 1 | 313,695 | 46,240.4 | Baseline | -20.6% |
| **Deferred `tool_search` (Winner)** | **1 (0 busts)** | **147,700** | **25,057.4** | **-45.8%** | **-57.0%** |

## Info-Loss & Edge-Case Audit

- **Schema Fidelity on Used Tools:** `5 / 5` invoked tools (`github_get_pr_diff`, `postgres_slow_queries`, `postgres_explain_plan`, `cloudflare_get_worker_metrics`, `github_create_pr_review`) recovered with **0.0% info-loss** (`1,029` est. tokens appended lazily).
- **Edge Case Tested (`query="list"`):** Matched `21` tools across all 4 servers. **Mitigation:** Always enforce `limit=5` on `tool_search` and prefix queries with the server slug (e.g., `"github list"`) to avoid ambiguous schema overflow.
- **Who Should Skip:** Single-turn stateless scripts with `< 5` small tools (where one extra `tool_search` round-trip adds latency without multi-turn prefix amortization).

## Copy-Paste Fix Pattern

1. **Never** mutate or reorder your MCP tool definitions mid-session (it busts `0.05×` prompt caching across the entire conversation).
2. Enable **deferred tool loading (`tool_search`)** by default in Claude Code, OpenAI Codex, or your MCP gateway, keeping only a static sorted list of tool names in the cached prefix.
3. Disable unused global MCP servers per repository (`/mcp` or project-scoped `.mcp.json`).

## Reproduce Locally (Zero Dependencies, Python 3.11+)

```bash
python3 benchmarks/005_lazy_vs_eager_mcp_tool_search/bench.py
```

Raw output: [`results.json`](./results.json) • Script: [`bench.py`](./bench.py) • Channel: [@AgentTokenBench](https://t.me/AgentTokenBench)
