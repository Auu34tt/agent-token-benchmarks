# How to Lint `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md` in CI (`agent_rule_lint.py`)

Coding-agent instruction files silently rot. Over a few sprints, teams paste repository trees, `package.json` dumps, dynamic `Last updated:` timestamps, and eager `@docs/*.md` imports into root `AGENTS.md`, `CLAUDE.md`, or `GEMINI.md` files.

The result is a triple penalty:
1. **Prompt-cache busting:** A volatile timestamp or Git SHA at the top of the file invalidates the `0.05×` prompt cache on every single turn, forcing repeated `1.25×`–`2.5×` cache writes.
2. **Hidden startup bloat:** Eager `@path/to/file.md` imports load at session launch — they do **not** save context tokens.
3. **Silent tail truncation:** Exceeding Google Antigravity's `24,000`-byte per-file cutoff silently drops rules at the bottom of the file, while exceeding Claude Code's `200`-line target degrades rule adherence.

[`tools/agent_rule_lint.py`](../tools/agent_rule_lint.py) is a **zero-dependency Python 3.11+ CLI linter** that audits your instruction files locally or in CI before bloat merges to `main`.

> **Quick-Reference Card:** Download the 1-page printable PDF cheat sheet at [`cheatsheets/agent-rule-linter-cheatsheet.pdf`](../cheatsheets/agent-rule-linter-cheatsheet.pdf).

---

## 30-Second Quick Start

No `pip install` required — Python 3.11+ standard library only:

```bash
# Audit current repository (auto-discovers AGENTS.md, CLAUDE.md, GEMINI.md, MEMORY.md, .claude/rules/*.md, .agents/rules/*.md)
python3 tools/agent_rule_lint.py .

# Fail CI on any ERROR or WARN
python3 tools/agent_rule_lint.py . --strict

# Generate a Markdown summary table for Pull Requests
python3 tools/agent_rule_lint.py . --format markdown

# Output machine-readable JSON for dashboards or custom gates
python3 tools/agent_rule_lint.py . --format json

# Verify the linter itself with its built-in deterministic fixture suite
python3 tools/agent_rule_lint.py --self-test
```

---

## The 7 Static Checks

| Code | Severity | What It Catches | Why It Matters |
| :--- | :---: | :--- | :--- |
| `VOLATILE_HEADER` | `ERROR` | `Last updated:`, `Commit:`, `Build #`, `Session ID:` | Busts `0.05×` prompt cache every turn (`20×–40×` write spike). |
| `ANTIGRAVITY_24KB_CAP` | `ERROR` | Effective UTF-8 bytes `> 24,000` (after stripping HTML comments) | Google Antigravity silently truncates tail rules past 24 KB. |
| `CONFLICTING_DIRECTIVE` | `ERROR` | Contradictory rules in the same file (e.g., `npm` vs. `pnpm`, `always mock` vs. `never mock`) | Causes non-deterministic agent behavior and wasted retries. |
| `EAGER_IMPORT` | `WARN` | `@path/to/file.md` lines; resolves and adds imported bytes/tokens | Loads eagerly at startup; replace with path-scoped rules. |
| `CLAUDE_200_LINE_CAP` | `WARN` | File exceeds `200` lines | Above 200 lines, Claude Code instruction adherence drops. |
| `DERIVABLE_DUMP` | `WARN` | Static directory trees (`>= 10` lines) or dependency lists (`>= 8` packages) | Agents can inspect repo layout and `package.json` on demand. |
| `VERBOSE_RULE` | `INFO` | Single rule line exceeding `28` words | Long prose paragraphs burn prefix tokens on every turn. |

---

## Measured Impact (Reproducible Benchmark)

In our companion offline benchmark ([`benchmarks/007_agents_md_bloat_linter/README.md`](../benchmarks/007_agents_md_bloat_linter/README.md)), cleaning a `25,493`-byte bloated monolith (`+2` eager `@imports`) into a lean root card + path-scoped rules achieved:

- **Startup prefix:** `34,278 B` (`8,570` est. tok) → **`657 B` (`165` est. tok, `-98.1%`)**
- **20-turn typical cached session:** `214,250.0` units → **`488.5` units (`-99.8%`)**
- **24 KB cap info-loss:** Bloated monolith silently lost **25.0% (`3/12` critical rules)**; Modular Split preserved **100% (`0.0%` loss)**.

*(Scope disclaimer: Measurements apply strictly to instruction-file prefix tokens and 20-turn prefix cost units, not total monthly bills.)*

---

## Drop-In GitHub Actions Workflow

Add `.github/workflows/agent-rules-lint.yml` to block instruction bloat on every pull request:

```yaml
name: Lint Agent Instruction Files
on:
  pull_request:
    paths:
      - "AGENTS.md"
      - "CLAUDE.md"
      - "GEMINI.md"
      - ".claude/rules/**"
      - ".agents/rules/**"

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Run agent_rule_lint.py
        run: python3 tools/agent_rule_lint.py . --strict
```

---

## Pre-Commit Hook

```bash
# .git/hooks/pre-commit
python3 tools/agent_rule_lint.py . --strict || exit 1
```

---

*Part of [Agent Token Benchmarks](https://github.com/Auu34tt/agent-token-benchmarks) — daily visual benchmarks and engineering tools mirrored at [t.me/AgentTokenBench](https://t.me/AgentTokenBench).*
