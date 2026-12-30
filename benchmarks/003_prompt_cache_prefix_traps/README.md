# Why 1 Dynamic Line Breaks Your 0.05x Prompt Cache

> **Reproducible sandbox benchmark** measuring how a single changing line (timestamp, branch name, or Git SHA) at the top of `CLAUDE.md`, `AGENTS.md`, or `GEMINI.md` — or unstable MCP tool ordering — invalidates prefix caching across a 20-turn coding-agent session.

## Key Results (20-Turn Session)

| Strategy | Cache Breaks | Effective Input Units | Illustrative Cost | Savings vs. Broken Top |
|---|---:|---:|---:|---:|
| **Broken Top Prefix** (dynamic line at top) | 19 | 274,887.5 | $0.8247 | Baseline |
| **Volatile Mid-Prefix** (MCP re-sorted every 4 turns) | 4 | 65,060.3 | $0.1952 | -76.3% |
| **Stable Prefix + Sorted MCP** (dynamic state in user turn) | **0** | **30,106.7** | **$0.0903** | **-89.0% (9.13x cheaper)** |

- **vs. Broken Top Prefix:** **-89.0%** effective input cost (**9.13x** cheaper).
- **vs. Volatile Mid-Prefix:** **-53.7%** effective input cost.

## Measured Prefix & Pricing Model

- **Static Prefix (Project Rules + 25 MCP Tool Schemas):** `252` lines | `23,459` chars (UTF-8 bytes) | `~5,865` estimated tokens
- **Raw Session Volume:** `219,910` raw input tokens across `20` turns
- **Token Heuristic:** `est_tokens = ceil(chars / 4)` (exact BPE tokenizer counts vary by provider)
- **Pricing Multipliers:** `1.0x` uncached input | `1.25x` cache write | `0.05x` cache read
- **Illustrative Baseline:** `$3.00 / 1M` uncached input tokens
- **Environment:** Python `3.11.2` on `Linux 6.12.105+` (`2026-12-30`)

## The 2-Line Fix

1. **Keep the system/rules prefix 100% static:** Move timestamps, active branch names, and Git SHAs out of `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` and inject them inside the **latest user turn** instead.
2. **Sort MCP tool schemas deterministically:** Sort tools alphabetically by server and tool name before serialization so dynamic server registration never shifts the mid-prefix boundary.

## Info-Loss & Caveats

- **Info-Loss Check:** Timestamp, branch, and Git SHA remain 100% visible to the model; all 25 MCP tool contracts are identical.
- **Caveat:** Moving timestamps into user turns leaves older timestamps in earlier conversation turns.

## Reproduce Locally

```bash
python3 benchmarks/003_prompt_cache_prefix_traps/bench.py
```

- **Benchmark Script:** [`bench.py`](./bench.py)
- **Raw JSON Output:** [`results.json`](./results.json)
- **Daily Benchmarks on Telegram:** [@AgentTokenBench](https://t.me/AgentTokenBench)
