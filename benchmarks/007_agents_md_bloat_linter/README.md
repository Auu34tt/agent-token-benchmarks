# `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` Bloat & 6-Smell Static Linter vs. Modular Path-Scoped Split

![AGENTS.md Bloat vs. Modular Path-Scoped Split](chart.svg)

**Automated reproducible benchmark** comparing three real-world instruction-file architectures across late-2026 coding agents (**Claude Code**, **OpenAI Codex**, **Google Antigravity**, **Grok Build (Cursor)**, and **OpenCode**):

1. **Bloated Monolith (+2 Eager `@imports`)** — a realistic root instruction file (`25,493` bytes, `249` lines) with volatile timestamps/SHAs at the top, eager `@docs/*.md` imports, a derivable directory tree, dependency dump, verbose prose, and conflicting directives.
2. **Trimmed Single-File Card** — all 12 actionable engineering invariants preserved in `25` concise lines (`1,315` bytes) with zero config smells and an HTML comment stripped before model ingestion.
3. **Modular Split (Root + Path-Scoped Rules)** — a lean `17`-line always-on root card (`764` bytes; `657` bytes after HTML-comment stripping) paired with on-demand glob-scoped rule files (`.claude/rules/*.md` / `.agents/rules/*.md`) loaded only when touching `src/billing/**`, `db/migrations/**`, or `release/**`.

> **Measured Scope Disclaimer:** All savings below apply strictly to **instruction-file prefix tokens** and **20-turn cached prefix cost units** (`1.25×` cache write / `0.05×` cache read), **not** total monthly API bills.

---

## Executive Results

### 1. Always-Loaded Startup Prefix & 6-Smell Linter

| Architecture | Main File (Bytes / Lines) | Startup Loaded (Bytes / Chars / Lines) | Est. Startup Tokens | Startup Reduction | Config Smells Detected | 24KB Cap Info-Loss |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bloated Monolith (+2 `@imports`)** | `25,493 B` / `249` | `34,278 B` / `33,338` / `287` | `8,570` | baseline | **6 / 6** (`49` findings) | **25.0% loss** (`INV-09`, `INV-10`, `INV-11` truncated) |
| **Trimmed Single-File Card** | `1,315 B` / `25` | `1,230 B` / `1,230` / `26` | `308` | **-96.4%** | **0 / 6** (`0` findings) | **0.0% loss** (`12 / 12` preserved) |
| **Modular Split (Root + Path Rules)** | `764 B` / `17` | `657 B` / `657` / `18` | `165` | **-98.1%** (`-46.4%` vs. Trimmed) | **0 / 6** (`0` findings) | **0.0% loss** (`12 / 12` preserved) |

### 2. 20-Turn Cached Session Cost (Typical vs. All-Domains Edge Case)

Late-2026 prompt cache pricing (`1.25×` cache write, `0.05×` cache read):

| Architecture | 20-Turn Typical (17 General + 3 Billing) Raw Prefix | 20-Turn Typical Effective Billed Units | Typical Cost Reduction | 20-Turn All-Domains (All 3 Scoped Rules Triggered) Billed Units |
| :--- | :---: | :---: | :---: | :---: |
| **Bloated Monolith (Uncached)** | `171,400` tok | `214,250.0` units | baseline | `214,250.0` units |
| **Trimmed Single-File (Cached)** | `6,160` tok | `677.6` units | **-99.7%** | `677.6` units |
| **Modular Split (Cached)** | `3,579` tok | `488.5` units | **-99.8%** (`-27.9%` vs. Trimmed) | **`679.6` units (`+0.3%` vs. Trimmed)** |

### Honest Edge-Case Finding: When Modular Split Ties Single-File
When a single 20-turn session touches **every** scoped domain (`billing` + `migrations` + `release`), each on-demand `.claude/rules/*.md` or `.agents/rules/*.md` file pays a one-time `1.25×` cache write plus YAML frontmatter tokens. In that worst-case all-domains trace, **Modular Split (`679.6` units) is `+0.3%` higher than Trimmed Single-File (`677.6` units)** on billed input units, while still reducing raw context-window pressure by **-32.5%** (`4,161` vs. `6,160` raw prefix tokens). For typical focused tasks (1 domain touched), Modular Split beats Trimmed Single-File by **-27.9%** on billed prefix cost and **-46.4%** on startup tokens.

---

## The 6 Config Smells Audited by `bench.py`

1. **Volatile Cache-Busters (`volatile_cache_buster`):** `Last updated:`, Git `Commit:` SHA, or `Build #` lines at the top of `AGENTS.md` / `CLAUDE.md` invalidate the `0.05×` prompt cache every turn, forcing repeated `1.25×` writes.
2. **Eager `@import` Overhead (`eager_import_overhead`):** `@docs/style-guide.md` and `@docs/architecture-overview.md` load eagerly at startup — they do **not** save context tokens (`+8,785` extra bytes at boot).
3. **Derivable Repo / Dependency Dumps (`derivable_repo_dump`):** Static directory trees (`110` lines) and `package.json` dependency lists (`40` packages) that agents can inspect on demand with `ls` or `cat package.json`.
4. **Verbose Rule Lines (`verbose_rule_line`):** Instructions exceeding `28` words dilute rule adherence and bloat every turn.
5. **Conflicting Directives (`conflicting_directives`):** Contradictory rules in the same file (e.g., `"run npm test"` vs. `"never run npm"`, `"always mock database"` vs. `"never mock database"`).
6. **Silent Truncation Risk (`silent_truncation_risk`):** Exceeding Claude Code's `200`-line adherence target (`249` lines) or Google Antigravity's hard `24,000`-byte per-file cutoff (`25,493` bytes), which silently drops the tail of the file.

### 24KB Truncation & Info-Loss Audit
Under Google Antigravity's `24,000`-byte per-rule-file cutoff, the bloated monolith (`25,493` bytes) loses **25.0% of actionable invariants (`3 / 12`)** silently from its tail:
- `INV-09`: SemVer tag + signed changelog requirement
- `INV-10`: Verified rollback command + 15m canary gate
- `INV-11`: Ban on logging bearer tokens, API keys, or PII

Both **Trimmed Single-File** and **Modular Split** preserve **100% (`12 / 12`, `0.0%` info-loss)** well under both the 200-line and 24KB ceilings.

---

## Copy-Paste Modular Pattern (Works Across Claude Code, Codex & Antigravity)

Keep root `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` under 25 lines of universal invariants, and move domain rules into path-scoped files:

```markdown
# Project Agent Instructions
<!-- Human note: Universal rules only (<25 lines). Stripped by Claude Code (0 tokens). -->

## Commands
- Install: `pnpm install --frozen-lockfile` (never `npm`/`yarn`)
- Verify: `pnpm typecheck && pnpm test:unit` before finishing

## Universal Invariants
- Forbid `any` in TypeScript; use `unknown` + Zod validation.
- Store all DB timestamps in UTC ISO-8601.
- Never log bearer tokens, API keys, or PII in structured logs.
- Wrap new React route trees in `<AppErrorBoundary>`.
```

Then place domain-specific rules in `.claude/rules/billing.md` (or `.agents/rules/billing.md` for Antigravity):

```markdown
---
paths: ["src/billing/**"]
trigger: glob
globs: "src/billing/**"
---
- Require `Idempotency-Key` header on all billing mutations.
- Store money as integer minor units (cents), never float.
- Emit balanced double-entry ledger pairs inside serializable transactions.
```

---

## Reproduce Locally (Zero Dependencies)

Requires Python 3.11+ (standard library only):

```bash
python3 benchmarks/007_agents_md_bloat_linter/bench.py
```

Outputs `results.json` and `chart.svg` deterministically.

## References
- Claude Code `CLAUDE.md` `< 200` lines, eager `@import` loading, HTML comment stripping, and `.claude/rules/` path-scoping: [munderdiffl.in/blog/claude-md-best-practices](https://munderdiffl.in/blog/claude-md-best-practices/)
- Google Antigravity `24,000`-byte per-file cutoff and `.agents/rules/` frontmatter triggers: [antigravityskills.org/antigravity-rules](https://www.antigravityskills.org/antigravity-rules)
- `CLAUDE.md` `> 28`-word verbosity threshold & cache-busting surcharges: [ccmd.dev/t](https://ccmd.dev/t)
- Lean `AGENTS.md` empirical token/cost reduction study: [aaif.io/blog/devex-for-your-agents-how-agents-md-cut-token-usage-and-cost](https://aaif.io/blog/devex-for-your-agents-how-agents-md-cut-token-usage-and-cost)
