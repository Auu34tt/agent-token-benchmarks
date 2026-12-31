# MCP Token Overhead and Context Pruning Cheat Sheet

MCP tool definitions can consume prompt context before a coding task begins. Measure the actual catalog and client behavior you use: the benchmark here measures schema payload size, not a vendor-specific MCP implementation.

## What the repository measured

Benchmark [002](../benchmarks/002_mcp_schema_collapse/) compares an eight-tool synthetic MCP catalog before and after conservative schema compaction:

| Payload | Bytes / characters | Estimated tokens (`ceil(chars / 4)`) | Reduction |
| --- | ---: | ---: | ---: |
| Pretty raw schemas | 12,574 | 3,144 | Baseline |
| Pretty compacted schemas | 7,051 | 1,763 | 43.9% |
| Compact compacted schemas | 4,359 | 1,090 | 65.3% |

The semantic check confirms tool names, required fields, types, and enums match. The experiment also records tradeoffs: descriptions and explicit nullable signals were removed, and some human-readable hints may be useful to clients even when they are not part of the checked type contract. Do not remove constraints blindly.

## Client-oriented checklist

These are general practices for MCP-enabled coding workflows, not claims of measured differences among products. The repository has not run a head-to-head client benchmark for the rows below.

| Coding agent | Practical context-pruning check |
| --- | --- |
| Claude Code | Inspect the active tool catalog and project instructions; keep stable instructions and tool schemas ahead of per-task state where the cache model benefits from stable prefixes. |
| OpenAI Codex | Measure the injected tool definitions and repository guidance; avoid repeating static tool descriptions in each turn. |
| Google Antigravity | Capture the actual prompt/tool payload for a representative task; prune duplicate descriptions and irrelevant tools only after checking client requirements. |
| OpenCode | Measure the configured MCP servers and tools; disable unused tools and compare catalog size before and after. |

Schema pruning applies regardless of which client injects the definitions. Keep parameter names, required fields, types, enums, and constraints that the client or server needs. Prefer concise, specific descriptions over deleting semantic guidance.

## Low-risk workflow

1. Record the exact tool catalog and output size before changing it.
2. Remove redundant titles, repeated prose, and formatting only when they are not relied on.
3. Preserve validation constraints and verify representative tool calls still work.
4. Compare bytes, characters, and token estimates on the same catalog.
5. Audit both structural contracts and useful instructions; publish raw JSON with the result.

Run the reproducible schema benchmark with `python3 run_bench.py --benchmark 002`. See also [prompt-cache prefix ordering](../benchmarks/003_prompt_cache_prefix_traps/) and the [interactive simulator](https://auu34tt.github.io/agent-token-benchmarks/).
