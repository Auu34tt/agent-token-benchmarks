# Agent Token Benchmarks

[![License: MIT](https://img.shields.io/badge/License-MIT-10b981.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Live Simulator](https://img.shields.io/badge/Simulator-Live%20Interactive-06b6d4.svg)](https://auu34tt.github.io/agent-token-benchmarks/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-stdlib%20only-22c55e.svg)](run_bench.py)

Reproducible, zero-dependency sandbox benchmarks for cutting token waste, prompt-cache misses, and MCP tool-schema overhead across late-2026 AI coding agents: **Claude Code**, **OpenAI Codex**, **Google Antigravity**, **Grok Build (formerly Cursor)**, **OpenCode**, **GitHub Copilot**, and **MCP**.

**Interactive Simulator:** [Open the live Prompt Cache & Token Cost Simulator](https://auu34tt.github.io/agent-token-benchmarks/)

## Quick Start (30 seconds)

```bash
git clone https://github.com/Auu34tt/agent-token-benchmarks.git
cd agent-token-benchmarks
python3 run_bench.py --list
python3 run_bench.py --all --format markdown
```

## How Every Benchmark Is Measured

```mermaid
flowchart LR
    A["Identical Repo / Trace Input"] --> B["Baseline Agent Payload"]
    A --> C["Optimized Filter / Prefix Order"]
    B --> D["Exact Bytes, Lines & Est. Tokens"]
    C --> D
    D --> E["Information-Loss Check (Errors & Diffs)"]
    E --> F["Committed results.json + chart.svg"]
```

- **Automated reproducible tests:** Every benchmark runs inside an isolated, token-free Linux sandbox with a runnable stdlib-only Python script committed here.
- **Same input, before vs. after:** We measure exact lines, UTF-8 bytes/characters, and estimated tokens (`ceil(chars / 4)` unless an exact offline tokenizer is stated) on identical inputs.
- **Measured scope only:** Reducing one command's tool output by 50% does **not** mean 50% off your monthly API bill. We only claim what was actually measured.
- **Information-loss checks:** Every test explicitly checks whether compression or filtering drops errors, stack traces, or critical code context.

## Open-Source CLI Tools & Quick-Reference Cards

Zero-dependency Python 3.11+ utilities ready for local dev, pre-commit hooks, and GitHub Actions:

| Tool | Purpose | One-Line Command | Guide & PDF Cheat Sheet |
| :--- | :--- | :--- | :--- |
| [`tools/mcp_schema_slim.py`](tools/mcp_schema_slim.py) | MCP `tools/list` schema slimmer, deterministic Prompt-Cache order auditor (`CACHE-01`) & 0%-loss contract verifier (`-66.9%` compact / `-45.6%` pretty on 24-tool Pydantic/FastMCP demo) | `python3 tools/mcp_schema_slim.py --demo --audit --verify` | [Full CI Guide](guides/mcp-schema-slimmer.md) · [1-Page PDF Cheat Sheet](cheatsheets/mcp-schema-slim-cheatsheet.pdf) |
| [`tools/agent_rule_lint.py`](tools/agent_rule_lint.py) | 7-smell static linter & token-budget auditor for `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.claude/rules/*.md` & `.agents/rules/*.md` (catches volatile cache-busters, eager `@imports`, 24KB truncation, 200-line cap & conflicts) | `python3 tools/agent_rule_lint.py . --strict` | [Full CI Guide](guides/agent-rule-linter.md) · [1-Page PDF Cheat Sheet](cheatsheets/agent-rule-linter-cheatsheet.pdf) |

### Weekly Printable Cheat Sheets

- **2027-01-02:** [Weekly Agent Token-Saving Cheat Sheet (1-Page PDF)](cheatsheets/weekly-agent-token-cheatsheet-2027-01-02.pdf) — All 7 verified sandbox benchmarks, late-2026 Prompt Cache survival rules (Claude Code 1h→5m TTL drop & OpenAI Codex 0-token suffix miss), copy-paste CLI commands & 60-second pre-session audit.

## Published Benchmarks

| # | Date (UTC) | Topic | Best Practical Command | Tool Output Reduction | Info-Loss Check | Reproducible Files |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **001** | 2026-12-28 | `git diff` context & lockfile exclusion | `git diff -U1 -- . ':!package-lock.json'` | **-50.4%** (`9,920 -> 4,920` chars / `~2,480 -> ~1,230` est. tokens) | Passes: keeps all code edits & `if` guard context (`-U0` drops guard context; `--stat` drops all hunks) | [bench.py](benchmarks/001_git_diff_context/bench.py) · [results.json](benchmarks/001_git_diff_context/results.json) |
| **002** | 2026-12-28 | MCP schema `anyOf` collapse & docstring trim | Strip `title`, collapse `anyOf:[T,null]`→`T`, compact JSON | **-65.3%** compact (`12,574 -> 4,359` chars / `~3,144 -> ~1,090` est. tokens; **-43.9%** pretty) | Core contract intact (`required`, types, enums); drops 14 `null` wrappers & docstring `Args:` range hints | [bench.py](benchmarks/002_mcp_schema_collapse/bench.py) · [results.json](benchmarks/002_mcp_schema_collapse/results.json) |
| **003** | 2026-12-30 | Prompt-cache prefix ordering traps (20-turn) | Pin static rules + sorted MCP catalog; move timestamp/SHA to latest user turn | **-89.0%** effective input units (`274,887.5 -> 30,106.7`; **9.13×** cheaper vs. broken top prefix; **-53.7%** vs. volatile mid-prefix) | Passes: timestamp, branch & Git SHA remain 100% visible; MCP contracts identical (caveat: stale timestamps stay in older turns) | [README.md](benchmarks/003_prompt_cache_prefix_traps/README.md) · [bench.py](benchmarks/003_prompt_cache_prefix_traps/bench.py) · [results.json](benchmarks/003_prompt_cache_prefix_traps/results.json) |
| **004** | 2026-12-30 | `unittest` failure-only output filter (120-test suite + 12-turn debug loop) | 3-state failure-only Python filter (strips passing lines & `INFO` logs, keeps user frames & diffs) | **-97.2%** single run (`68,831 -> 1,920` bytes / `~17,208 -> ~480` est. tokens; **35.85×** smaller); **-79.5%** 12-turn cached loop (**4.88×**) | Passes (`0.0%` loss): keeps all failing test names, `file:line`, assertion diffs & totals (naive 1-line control fails at `50.0%` loss) | [README.md](benchmarks/004_unittest_failure_only_filter/README.md) · [bench.py](benchmarks/004_unittest_failure_only_filter/bench.py) · [results.json](benchmarks/004_unittest_failure_only_filter/results.json) · [chart.svg](benchmarks/004_unittest_failure_only_filter/chart.svg) |
| **005** | 2026-12-31 | Deferred `tool_search` vs. Eager 60-tool MCP dump vs. Dynamic RAG prefilter (15-turn cached session) | Pin static `tool_search` + sorted tool-name index; lazy-load needed schemas via append-only tool responses (`limit=5`) | **-96.3%** prefix (`48,852 -> 1,791` bytes / `12,213 -> 448` est. tokens); **-45.8%** 15-turn cached cost vs. Eager (**-57.0%** vs. Dynamic RAG, which costs **+25.9%** more due to 4 cache busts) | Passes (`0.0%` loss on 5/5 used tools); edge-case `"list"` matched 21 tools — mitigated by `limit=5` + server-slug prefix | [README.md](benchmarks/005_lazy_vs_eager_mcp_tool_search/README.md) · [bench.py](benchmarks/005_lazy_vs_eager_mcp_tool_search/bench.py) · [results.json](benchmarks/005_lazy_vs_eager_mcp_tool_search/results.json) · [chart.svg](benchmarks/005_lazy_vs_eager_mcp_tool_search/chart.svg) |
| **006** | 2026-12-31 | TOON vs. JSON vs. YAML vs. TSV vs. Markdown Table + delimiter-injection fuzz audit | Route uniform flat tables (`>= 5` rows) to spec-quoted TOON; route nested/irregular trees to `JSON-Compact` | **-68.3%** on flat 60-row tables (`2,441 -> 775` est. tokens; **-55.0%** vs. Compact); **JSON-Compact beats TOON by 25.3%** on nested trees (`942` vs. `1,180` est. tokens) | Passes (`0.0%` loss on 12/12 fuzz cases for JSON & quoted TOON); Markdown Table loses `75.0%` & naive TSV loses `83.3%` | [README.md](benchmarks/006_serialization_format_matrix/README.md) · [bench.py](benchmarks/006_serialization_format_matrix/bench.py) · [results.json](benchmarks/006_serialization_format_matrix/results.json) · [chart.svg](benchmarks/006_serialization_format_matrix/chart.svg) |
| **007** | 2027-01-01 | `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` bloat & 6-smell static linter vs. modular path-scoped split | Keep root card `< 25` lines; move domain rules to `.claude/rules/` / `.agents/rules/` glob files; strip volatile headers & eager `@imports` | **-98.1%** startup prefix (`34,278 -> 657` bytes / `8,570 -> 165` est. tokens; **-46.4%** vs. Trimmed); **-99.8%** 20-turn typical cached prefix cost (`214,250 -> 488.5` units; **+0.3%** vs. Trimmed when all 3 domains trigger) | Passes (`0.0%` loss, `12/12` invariants preserved); Bloated monolith loses **25.0%** (`INV-09`, `INV-10`, `INV-11`) under Antigravity's `24,000`-byte cap | [README.md](benchmarks/007_agents_md_bloat_linter/README.md) · [bench.py](benchmarks/007_agents_md_bloat_linter/bench.py) · [results.json](benchmarks/007_agents_md_bloat_linter/results.json) · [chart.svg](benchmarks/007_agents_md_bloat_linter/chart.svg) |
| **008** | 2027-01-02 | Prompt Cache TTL break-even simulator: Claude Code (`5m` vs. `1h`) & OpenAI Codex API (`30m` vs. `12h`) | Keep `5m`/`30m` on fast sprints & unstable prefixes; pin Claude `1h` on `>= 1` `6–50m` pause; use Codex `12h` on `>= 2` `>30m` pauses or hourly crons | Claude `1h` saves **-23.53%** (PR loop) & **-35.60%** (3h refactor) but costs **+40.73%** (fast sprint) & **+21.01%** (1 bust); Codex `12h` saves **-76.40%** (hourly cron) & **-7.50%** (3h refactor) but costs **+67.88%** (sprint) & **+67.74%** (PR loop) | Passes (`0.0%` token-accounting drift across all 20 deterministic runs) | [README.md](benchmarks/008_cache_ttl_breakeven_simulator/README.md) · [bench.py](benchmarks/008_cache_ttl_breakeven_simulator/bench.py) · [results.json](benchmarks/008_cache_ttl_breakeven_simulator/results.json) · [chart.svg](benchmarks/008_cache_ttl_breakeven_simulator/chart.svg) |

## Deep-Dive Articles (Dev.to)

Long-form reproducible benchmark analyses and optimization guides are published regularly on [dev.to/auu34tt](https://dev.to/auu34tt):

- **2027-01-02:** [When Longer Prompt Cache TTLs Backfire: Simulating Claude Code (5m vs. 1h) and OpenAI Codex (30m vs. 12h)](https://dev.to/auu34tt/when-longer-prompt-cache-ttls-backfire-simulating-claude-code-5m-vs-1h-and-openai-codex-30m-380e)
- **2026-12-31:** [TOON vs. JSON vs. YAML vs. TSV for MCP Servers: Where TOON Saves 68.3% — and Where It Costs +25.3% More](https://dev.to/auu34tt/toon-vs-json-vs-yaml-vs-tsv-for-mcp-servers-where-toon-saves-683-and-where-it-costs-253-29m)
- **2026-12-30:** [Stop Feeding 17K Tokens of Passing Tests to Coding Agents (-97.2% Output, 0% Info Loss)](https://dev.to/auu34tt/stop-feeding-17k-tokens-of-passing-tests-to-coding-agents-972-output-0-info-loss-5704)

## Upcoming Reproducible Benchmarks

- `git status` & `git log` Compact Summary Filter
- Python Traceback & Linter Error Grouping Deduplicator
- Directory Tree & `rg`-Style Match Grouping

## License & Visual Mirror

Released under the [MIT License](LICENSE). Daily visual benchmarks and engineering quizzes from this series are mirrored on Telegram ([t.me/AgentTokenBench](https://t.me/AgentTokenBench)).

*Legacy pre-pivot tool notes (unbenchmarked) were moved to [`archive/legacy_posts_2026-12-27.md`](archive/legacy_posts_2026-12-27.md).*
