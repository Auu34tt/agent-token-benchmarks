# Agent Token Benchmarks

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Live simulator](https://img.shields.io/badge/simulator-live-10b981.svg)](https://auu34tt.github.io/agent-token-benchmarks/)
[![CI](https://github.com/Auu34tt/agent-token-benchmarks/actions/workflows/ci.yml/badge.svg)](https://github.com/Auu34tt/agent-token-benchmarks/actions/workflows/ci.yml)

Reproducible, zero-dependency benchmarks for token overhead in late-2026 AI coding-agent workflows: **Claude Code, OpenAI Codex, Google Antigravity, Grok Build, OpenCode, GitHub Copilot, and MCP tool schemas.** Each benchmark reports raw measurements and checks what information is preserved.

**[Open the live simulator](https://auu34tt.github.io/agent-token-benchmarks/)** · **[MCP token & context cheat sheet](docs/mcp-token-cheat-sheet.md)** · **[Request a benchmark](https://github.com/Auu34tt/agent-token-benchmarks/issues/new?template=request-benchmark.yml)**

## Benchmarks

| Benchmark | Measured scope | Best measured reduction | Integrity check |
| --- | --- | ---: | --- |
| [001 · Compact Git diff](benchmarks/001_git_diff_context/) | Shared tool output for Claude Code, Codex, Antigravity, Grok Build, OpenCode, and Copilot | **50.4%** | Changed code and guard context retained |
| [002 · MCP schema compaction](benchmarks/002_mcp_schema_collapse/) | MCP tool catalog schemas | **65.3%** compact JSON | Required fields, types, and enums match; dropped hints documented |
| [003 · Prompt-cache prefix ordering](benchmarks/003_prompt_cache_prefix_traps/) | 20-turn sessions; cache behavior modeled for Claude Code and Codex | **89.0%** effective input units | Dynamic state remains visible; stale history caveat documented |
| [004 · Failure-only test output](benchmarks/004_unittest_failure_only_filter/) | Python test output shared with coding agents | **97.2%** single-run output; **79.5%** cached loop | Failure names, tracebacks, source lines, and totals retained |

These are reproducible workload measurements, not a ranking or a claim that any one coding agent always saves the same amount. Token counts use `ceil(characters / 4)` unless noted; exact bytes, characters, and lines are reported alongside them.

## Quick Start (30 seconds)

Requires Python 3.11+ and Git for benchmark 001. No Python packages to install.

```bash
git clone https://github.com/Auu34tt/agent-token-benchmarks.git
cd agent-token-benchmarks
python3 run_bench.py --list
python3 run_bench.py --all
```

Run one benchmark by ID, or print a compact Markdown report:

```bash
python3 run_bench.py --benchmark 004
python3 run_bench.py --all --format markdown
```

Run the smoke tests:

```bash
python3 -m unittest discover -s tests -v
```

## How measurement works

```mermaid
flowchart LR
    A[Fixed synthetic workload] --> B[Baseline agent input or tool output]
    A --> C[Optimized input or output]
    B --> D[Measure lines, UTF-8 bytes, characters]
    C --> D
    D --> E[Estimate tokens: ceil characters / 4]
    E --> F[Compare reduction]
    B --> G[Audit required diagnostic and schema information]
    C --> G
    G --> H[Publish raw JSON and reproducible script]
```

Benchmarks use identical inputs for before/after comparisons. Reductions apply only to the measured tool output or prompt prefix, not automatically to a whole API bill. See [the methodology in each benchmark](benchmarks/).

## Contributing

Propose a specific workload with the [benchmark request form](https://github.com/Auu34tt/agent-token-benchmarks/issues/new?template=request-benchmark.yml). Contributions should include the runnable script, raw JSON results, and an explicit information-loss audit; see [CONTRIBUTING.md](CONTRIBUTING.md).

If these measurements are useful, [star the repository](https://github.com/Auu34tt/agent-token-benchmarks/stargazers) to help other developers find reproducible agent-token benchmarks.

## License

This project is licensed under the [MIT License](LICENSE).

---

Telegram visual mirror: [t.me/AgentTokenBench](https://t.me/AgentTokenBench)
