# Agent Token Benchmarks

Reproducible, automated sandbox benchmarks for reducing token usage and context-window bloat in AI coding agents (Claude Code, Cursor, Codex, MCP).

**Telegram Channel (4 benchmarks/week):** [t.me/OpenCodeAITools](https://t.me/OpenCodeAITools)

## Methodology & Ground Rules

- **Automated reproducible tests:** Every benchmark runs inside an isolated, token-free Linux sandbox with a runnable script committed here.
- **Same input, before vs. after:** We measure exact lines, UTF-8 characters, and estimated tokens (`ceil(chars / 4)` unless an exact tokenizer is stated) on identical inputs.
- **Measured scope only:** Reducing one command's tool output by 50% does **not** mean 50% off your monthly API bill. We only claim what was actually measured.
- **Information-loss checks:** Every test explicitly checks whether compression or filtering drops errors, stack traces, or critical code context.

## Published Benchmarks

| # | Date (UTC) | Topic | Best Practical Command | Tool Output Reduction | Info-Loss Check | Reproducible Files |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **001** | 2026-12-28 | `git diff` context & lockfile exclusion | `git diff -U1 -- . ':!package-lock.json'` | **-50.4%** (`9,920 -> 4,920` chars / `~2,480 -> ~1,230` est. tokens) | Passes: keeps all code edits & `if` guard context (`-U0` drops guard context; `--stat` drops all hunks) | [bench.py](benchmarks/001_git_diff_context/bench.py) · [results.json](benchmarks/001_git_diff_context/results.json) |

## Run Any Benchmark Locally

```bash
python3 benchmarks/001_git_diff_context/bench.py
```

---

*Legacy pre-pivot tool notes (unbenchmarked) were moved to [`archive/legacy_posts_2026-12-27.md`](archive/legacy_posts_2026-12-27.md).*
