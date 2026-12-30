# Agent Token Benchmarks

Reproducible, automated sandbox benchmarks for reducing token usage and context-window bloat in AI coding agents: **Claude Code**, **OpenAI Codex**, **Google Antigravity**, **Grok Build (formerly Cursor)**, **OpenCode**, **GitHub Copilot**, and **MCP**.

**Telegram Channel (Daily visual benchmarks, quizzes & token-saving tips):** [t.me/AgentTokenBench](https://t.me/AgentTokenBench)

## Methodology & Ground Rules

- **Automated reproducible tests:** Every benchmark runs inside an isolated, token-free Linux sandbox with a runnable script committed here.
- **Same input, before vs. after:** We measure exact lines, UTF-8 bytes/characters, and estimated tokens (`ceil(chars / 4)` unless an exact offline tokenizer is stated) on identical inputs.
- **Measured scope only:** Reducing one command's tool output by 50% does **not** mean 50% off your monthly API bill. We only claim what was actually measured.
- **Information-loss checks:** Every test explicitly checks whether compression or filtering drops errors, stack traces, or critical code context.

## Published Benchmarks

| # | Date (UTC) | Topic | Best Practical Command | Tool Output Reduction | Info-Loss Check | Reproducible Files |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **001** | 2026-12-28 | `git diff` context & lockfile exclusion | `git diff -U1 -- . ':!package-lock.json'` | **-50.4%** (`9,920 -> 4,920` chars / `~2,480 -> ~1,230` est. tokens) | Passes: keeps all code edits & `if` guard context (`-U0` drops guard context; `--stat` drops all hunks) | [bench.py](benchmarks/001_git_diff_context/bench.py) · [results.json](benchmarks/001_git_diff_context/results.json) |
| **002** | 2026-12-28 | MCP schema `anyOf` collapse & docstring trim | Strip `title`, collapse `anyOf:[T,null]`→`T`, compact JSON | **-65.3%** compact (`12,574 -> 4,359` chars / `~3,144 -> ~1,090` est. tokens; **-43.9%** pretty) | Core contract intact (`required`, types, enums); drops 14 `null` wrappers & docstring `Args:` range hints | [bench.py](benchmarks/002_mcp_schema_collapse/bench.py) · [results.json](benchmarks/002_mcp_schema_collapse/results.json) |

## Deep-Dive Articles (Dev.to)

Long-form reproducible benchmark analyses and optimization guides are published twice a week in the **Agent Token Benchmarks** series on [dev.to/auu34tt](https://dev.to/auu34tt) and indexed here as they go live.

## Upcoming Reproducible Benchmarks

- Prompt-Cache Prefix Ordering & 20-Block Lookback Cost Simulator (`0.05x` read vs `1.25x/2.0x` write traps)
- Test-Runner (`unittest`) Failure-Only Output Filter (exit-code & assertion diff check)
- Lazy vs. Eager MCP Tool-Catalog Simulator (50-turn BM25 Tool Search vs. cache-breaking RAG prefilter)
- JSON vs. Compact JSON vs. YAML vs. CSV/TSV vs. TOON Matrix + delimiter-injection fuzzing
- `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` Bloat & Config-Smell Static Linter

## Run Any Benchmark Locally

```bash
python3 benchmarks/001_git_diff_context/bench.py
python3 benchmarks/002_mcp_schema_collapse/bench.py
```

---

*Legacy pre-pivot tool notes (unbenchmarked) were moved to [`archive/legacy_posts_2026-12-27.md`](archive/legacy_posts_2026-12-27.md).*
