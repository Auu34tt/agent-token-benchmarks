#!/usr/bin/env python3
"""
Reproducible offline benchmark: AGENTS.md / CLAUDE.md / GEMINI.md Bloat
& 6-Smell Static Linter vs. Modular Path-Scoped Split.

Zero external dependencies (Python 3.11+ standard library only).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Dict, List, Tuple


def estimate_tokens(text: str) -> int:
    """Conservative BPE-like proxy: max(ceil(utf8_bytes / 4), ceil(words * 1.33))."""
    b = len(text.encode("utf-8"))
    w = len(re.findall(r"\S+", text))
    return max(math.ceil(b / 4), math.ceil(w * 1.33))


def text_metrics(text: str) -> Dict[str, int]:
    return {
        "utf8_bytes": len(text.encode("utf-8")),
        "chars": len(text),
        "lines": text.count("\n") + (1 if text and not text.endswith("\n") else 0),
        "est_tokens": estimate_tokens(text),
    }


def strip_html_comments(text: str) -> str:
    """Claude Code strips block-level HTML comments before model ingestion."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


SMELL_NAMES = [
    "volatile_cache_buster",
    "eager_import_overhead",
    "derivable_repo_dump",
    "verbose_rule_line",
    "conflicting_directives",
    "silent_truncation_risk",
]

ANTIGRAVITY_BYTE_CAP = 24_000
CLAUDE_LINE_TARGET = 200
VERBOSE_WORD_THRESHOLD = 28


def lint_config(main_text: str, imported_texts: Dict[str, str]) -> Dict[str, object]:
    findings: Dict[str, List[str]] = {k: [] for k in SMELL_NAMES}
    lines = main_text.splitlines()

    # 1. Volatile cache-busting lines (timestamps, git SHAs, dynamic build numbers)
    volatile_re = re.compile(
        r"(Last updated:\s*\d{4}-\d{2}-\d{2}|Build #\d+|Commit:\s*[0-9a-f]{7,40}|Session ID:)",
        re.IGNORECASE,
    )
    for idx, line in enumerate(lines, 1):
        if volatile_re.search(line):
            findings["volatile_cache_buster"].append(f"L{idx}: {line.strip()[:60]}")

    # 2. Eager @path imports (load at launch, do NOT save context)
    import_re = re.compile(r"(?m)^\s*@([A-Za-z0-9_./-]+\.md)\s*$")
    for m in import_re.finditer(main_text):
        findings["eager_import_overhead"].append(m.group(1))

    # 3. Derivable repo tree / dependency dump blocks
    tree_lines = sum(1 for l in lines if ("├──" in l or "└──" in l or "│" in l))
    if tree_lines >= 10:
        findings["derivable_repo_dump"].append(f"Directory tree dump ({tree_lines} lines)")
    dep_lines = sum(1 for l in lines if re.match(r"^\s*[-*]\s*`?[a-z0-9@/_-]+`?:\s*\^?\d+\.\d+", l))
    if dep_lines >= 8:
        findings["derivable_repo_dump"].append(f"Dependency list dump ({dep_lines} packages)")

    # 4. Verbose rule lines (>28 words)
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("```") or stripped.startswith("<!--"):
            continue
        words = re.findall(r"\S+", stripped)
        if len(words) > VERBOSE_WORD_THRESHOLD:
            findings["verbose_rule_line"].append(f"L{idx} ({len(words)} words)")

    # 5. Conflicting directives
    lower = main_text.lower()
    if ("use npm install" in lower or "run npm test" in lower) and "never run npm" in lower:
        findings["conflicting_directives"].append("npm conflict: 'run npm test' vs 'never run npm'")
    if "always mock database" in lower and "never mock database" in lower:
        findings["conflicting_directives"].append("db test conflict: 'always mock' vs 'never mock'")

    # 6. Silent truncation / adherence risk (>200 lines or >24,000 bytes)
    main_bytes = len(main_text.encode("utf-8"))
    if len(lines) > CLAUDE_LINE_TARGET:
        findings["silent_truncation_risk"].append(
            f"Exceeds Claude Code 200-line target ({len(lines)} lines)"
        )
    if main_bytes > ANTIGRAVITY_BYTE_CAP:
        findings["silent_truncation_risk"].append(
            f"Exceeds Antigravity 24,000-byte cutoff ({main_bytes:,} bytes -> tail silently truncated)"
        )

    return {
        "total_findings": sum(len(v) for v in findings.values()),
        "categories_triggered": sum(1 for v in findings.values() if v),
        "details": findings,
    }


ACTIONABLE_INVARIANTS = [
    ("INV-01", "pnpm_only", "Never run npm or yarn; use pnpm exclusively."),
    ("INV-02", "typecheck_gate", "Run `pnpm typecheck && pnpm test:unit` before finishing."),
    ("INV-03", "no_any_ts", "Forbid `any` in TypeScript; use `unknown` + Zod validation."),
    ("INV-04", "utc_timestamps", "Store all database timestamps in UTC ISO-8601."),
    ("INV-05", "idempotency_key", "Billing endpoints require an `Idempotency-Key` header."),
    ("INV-06", "integer_cents", "Store monetary amounts as integer minor units (cents), never float."),
    ("INV-07", "expand_contract", "DB migrations must use expand-and-contract (zero-downtime)."),
    ("INV-08", "no_drop_column", "Never drop columns in the same release as code removal."),
    ("INV-09", "semver_changelog", "Releases require SemVer tag + signed changelog entry."),
    ("INV-10", "rollback_script", "Every production release PR must attach a verified rollback command."),
    ("INV-11", "no_secret_logs", "Never log bearer tokens, API keys, or PII in structured logs."),
    ("INV-12", "error_boundary", "Wrap new React route trees in `<AppErrorBoundary>`."),
]


def build_fixtures() -> Tuple[Dict[str, object], Dict[str, object], Dict[str, object]]:
    # Realistic derivable tree dump (115 lines)
    tree_entries = ["```text", "repo/"]
    packages = ["web", "api", "billing", "auth", "shared", "worker", "cli", "e2e", "analytics", "notifications"]
    subfiles = [
        "index.ts", "service.ts", "schema.ts", "router.ts", "types.ts",
        "utils.ts", "controller.ts", "repository.ts", "README.md", "spec.ts",
    ]
    for p in packages:
        tree_entries.append(f"├── packages/{p}/")
        for sf in subfiles:
            tree_entries.append(f"│   ├── src/{sf}")
    tree_entries.append("```")
    tree_dump = "\n".join(tree_entries)

    # Realistic derivable dependency dump (40 packages)
    deps = [
        ("react", "^19.2.0"), ("next", "^16.1.0"), ("typescript", "^5.9.3"),
        ("zod", "^4.1.2"), ("drizzle-orm", "^0.42.0"), ("postgres", "^3.4.5"),
        ("vitest", "^3.2.1"), ("playwright", "^1.55.0"), ("tailwindcss", "^4.1.0"),
        ("eslint", "^9.24.0"), ("prettier", "^3.5.3"), ("pino", "^9.7.0"),
        ("stripe", "^18.2.0"), ("ioredis", "^5.6.0"), ("bullmq", "^5.40.0"),
        ("opentelemetry-api", "^1.10.0"), ("lucide-react", "^0.510.0"),
        ("clsx", "^2.1.1"), ("date-fns", "^4.1.0"), ("nanoid", "^5.1.5"),
        ("tsx", "^4.19.3"), ("turbo", "^2.5.4"), ("esbuild", "^0.25.2"),
        ("commander", "^13.1.0"), ("dotenv", "^16.5.0"), ("undici", "^7.8.0"),
        ("jose", "^6.0.10"), ("argon2", "^0.43.0"), ("sharp", "^0.34.1"),
        ("recharts", "^2.15.3"), ("radix-ui", "^1.4.2"), ("tanstack-query", "^5.72.0"),
        ("hono", "^4.8.1"), ("superjson", "^2.2.3"), ("svix", "^1.64.0"),
        ("posthog-node", "^4.11.0"), ("resend", "^4.5.0"), ("sentry-node", "^9.12.0"),
        ("ajv", "^8.17.1"), ("yaml", "^2.7.0"),
    ]
    dep_dump = "\n".join(
        f"- `{name}`: {ver} — installed in workspace root for standard monorepo compilation, type checking, linting, and runtime execution across packages."
        for name, ver in deps
    )

    # Verbose copy-pasted API & architecture prose (typical real-world bloat)
    arch_prose = "\n".join(
        f"- Historical Architecture Note {i:02d}: In Q{(i % 4) + 1} 2025 the platform team refactored service module {i:02d} to adopt typed DTOs, structured logging, retry middleware, and explicit health checks so that downstream consumers and on-call engineers could diagnose latency spikes faster during peak traffic windows."
        for i in range(1, 36)
    )

    billing_runbook = (
        "## Billing & Ledger Domain Rules (src/billing/**)\n"
        "- [INV-05] Billing endpoints require an `Idempotency-Key` header on every POST/PATCH mutation to prevent duplicate charges during client retries or network partitions across edge nodes.\n"
        "- [INV-06] Store monetary amounts as integer minor units (cents), never float, and validate currency codes against ISO-4217 before writing ledger rows.\n"
        "- Always emit a double-entry ledger pair (debit + credit) inside a single serializable PostgreSQL transaction and verify balanced sum == 0 in unit tests.\n"
        "- Webhook handlers for Stripe events must verify the raw-body HMAC signature using `STRIPE_WEBHOOK_SECRET` before JSON parsing, and acknowledge with HTTP 200 within 2 seconds by enqueueing async BullMQ jobs.\n"
        "- Refund workflows must check cumulative refunded amount against original settled charge amount and write an audit row with actor ID, reason code, and UTC timestamp.\n"
        "- Proration calculations for mid-cycle plan upgrades must anchor to the billing cycle UTC boundary and round half-up at the final invoice line item only.\n"
        "- Reconciliation cron jobs compare internal ledger totals against gateway settlement reports nightly and page on-call if drift exceeds 0 cents.\n"
        "- Tax calculation calls must pass customer billing country, postal code, and VAT/GST exemption status; fall back to fail-closed error rather than zero-tax invoice.\n"
        "- Never cache payment method tokens in Redis; fetch tokenized references on demand from the vault service with short-lived scoped credentials.\n"
    )

    migration_runbook = (
        "## Database Migration Playbook (db/migrations/**)\n"
        "- [INV-07] DB migrations must use expand-and-contract (zero-downtime): deploy additive schema first, backfill in batched 5,000-row chunks with 50ms sleep, switch reads/writes, then clean up.\n"
        "- [INV-08] Never drop columns in the same release as code removal; keep deprecated columns nullable for at least one full production release window.\n"
        "- Create indexes with `CREATE INDEX CONCURRENTLY` outside explicit transaction blocks so production table writes are never blocked by AccessExclusive locks.\n"
        "- Always set `lock_timeout = '3s'` and `statement_timeout = '30s'` at the top of every migration script so stalled DDL fails fast instead of queueing traffic.\n"
        "- Foreign keys on tables above 1M rows must be added `NOT VALID` first, followed by a separate `ALTER TABLE ... VALIDATE CONSTRAINT` step.\n"
        "- Test every migration up and down against a staging snapshot clone and record execution plan timings in the pull request description.\n"
        "- Never run ORM auto-sync (`drizzle-kit push`) against staging or production databases; only reviewed SQL migration files committed under `db/migrations/` are permitted.\n"
    )

    release_runbook = (
        "## Release & Incident Runbook (release/**)\n"
        "- [INV-09] Releases require SemVer tag + signed changelog entry generated from conventional commits before triggering the production workflow.\n"
        "- [INV-10] Every production release PR must attach a verified rollback command and confirm canary health checks pass for 15 minutes at 5% traffic.\n"
        "- Freeze feature merges 2 hours before scheduled production cutovers; only cherry-picked hotfixes with two maintainer approvals may enter the release branch.\n"
        "- Verify Sentry error rate stays below 0.1% and p99 API latency remains within 15% of 7-day baseline before advancing canary from 5% to 50% and 100%.\n"
        "- Post release summary (version tag, migration status, dashboard link) in `#eng-releases` immediately after 100% rollout completes.\n"
        "- During SEV-1 incidents, prioritize rollback over forward-fix unless data corruption prevents clean revert; capture timeline notes in the incident doc.\n"
    )

    eager_import_1 = (
        "# Legacy Style Guide (Imported via @docs/style-guide.md)\n"
        + "\n".join(
            f"- Style rule {i:02d}: Prefer explicit return types, descriptive variable names, and modular helper functions that keep cyclomatic complexity low and make code reviews effortless for every teammate."
            for i in range(1, 21)
        )
        + "\n"
    )
    eager_import_2 = (
        "# Onboarding Architecture Essay (Imported via @docs/architecture-overview.md)\n"
        + "\n".join(
            f"Paragraph {i:02d}: Our platform was founded to deliver reliable, scalable cloud workflows for distributed teams. Over the past three years we migrated from a single Express service to a pnpm monorepo with shared TypeScript packages, strict Zod schemas, and background workers so teams can ship independently without breaking downstream consumers."
            for i in range(1, 15)
        )
        + "\n"
    )

    # 1. BLOATED MONOLITH (>24,000 bytes in main file, >240 lines, all 6 smells!)
    bloated_main = f"""# Project Agent Instructions (AGENTS.md / CLAUDE.md / GEMINI.md)
Last updated: 2027-01-01 09:42:11 UTC
Commit: 9f3c2a1b8e7d4012a5c6d8e9f0123456789abcde
Build #4821

## Welcome & Philosophy
Welcome to the monorepo! Please remember to always write super clean, maintainable, well-documented, idiomatic, production-grade code that follows best practices and makes future engineers happy when they read your pull requests during weekly architecture reviews.
Always think carefully before editing files, double check your assumptions, avoid unnecessary complexity, and make sure you run npm test or pnpm test depending on what seems appropriate for the package you are working on.

## Eager Imports (Loaded at Startup)
@docs/style-guide.md
@docs/architecture-overview.md

## Universal Engineering Rules
- [INV-01] Never run npm or yarn; use pnpm exclusively across the entire workspace so lockfiles stay deterministic and CI caches remain valid on every pull request.
- [INV-02] Run `pnpm typecheck && pnpm test:unit` before finishing any task and paste the passing summary so reviewers know type safety and unit coverage are green.
- [INV-03] Forbid `any` in TypeScript; use `unknown` + Zod validation for all external boundaries, HTTP payloads, environment variables, and webhook bodies.
- [INV-04] Store all database timestamps in UTC ISO-8601 and never rely on local server timezone offsets when formatting or comparing dates.
- [INV-12] Wrap new React route trees in `<AppErrorBoundary>` so unexpected render exceptions degrade gracefully instead of white-screening the dashboard.
- Always mock database calls in unit tests for speed, except when testing repository queries where you should never mock database calls.

## Full Repository Directory Tree
{tree_dump}

## Installed Workspace Dependencies
{dep_dump}

## Historical Architecture Context
{arch_prose}

{billing_runbook}

{migration_runbook}

{release_runbook}

## Late-Appended Security & Compliance Rules (Tail Past 24,000 Bytes!)
- Reminder: Please keep functions small and readable, write meaningful commit messages, and follow the style guide above at all times.
- [INV-11] Never log bearer tokens, API keys, or PII in structured logs; redact Authorization headers and email addresses before calling Pino.
"""

    # 2. TRIMMED LEAN CARD (all 12 invariants kept, zero smells, single file)
    trimmed_main = """# Project Agent Instructions
<!-- Human note: Keep under 120 lines & 12 KB. Stripped by Claude Code (0 tokens). -->

## Universal Rules
- [INV-01] Never run npm or yarn; use `pnpm` exclusively.
- [INV-02] Run `pnpm typecheck && pnpm test:unit` before finishing.
- [INV-03] Forbid `any` in TypeScript; use `unknown` + Zod validation.
- [INV-04] Store all DB timestamps in UTC ISO-8601.
- [INV-11] Never log bearer tokens, API keys, or PII in structured logs.
- [INV-12] Wrap new React route trees in `<AppErrorBoundary>`.

## Billing (`src/billing/**`)
- [INV-05] Require `Idempotency-Key` header on all billing mutations.
- [INV-06] Store money as integer minor units (cents), never float.
- Emit balanced double-entry ledger pairs inside serializable transactions.
- Verify Stripe webhook raw-body HMAC before parsing; enqueue async jobs (<2s ACK).

## DB Migrations (`db/migrations/**`)
- [INV-07] Use expand-and-contract (zero-downtime) migrations; batch backfills at 5k rows.
- [INV-08] Never drop columns in the same release as code removal.
- Use `CREATE INDEX CONCURRENTLY`, `lock_timeout='3s'`, `statement_timeout='30s'`, `NOT VALID` FKs.

## Releases (`release/**`)
- [INV-09] Require SemVer tag + signed changelog entry.
- [INV-10] Attach a verified rollback command and pass 15m 5% canary health checks.
"""

    # 3. MODULAR SPLIT (Lean Always-On Root Card + On-Demand Path-Scoped Rules)
    modular_root = """# Project Agent Instructions
<!-- Human note: Universal rules only (<25 lines). Domain rules live in .claude/rules/ & .agents/rules/. -->

## Commands
- Install: `pnpm install --frozen-lockfile` (never `npm`/`yarn`) [INV-01]
- Verify: `pnpm typecheck && pnpm test:unit` before finishing [INV-02]

## Universal Invariants
- [INV-03] Forbid `any` in TypeScript; use `unknown` + Zod validation.
- [INV-04] Store all DB timestamps in UTC ISO-8601.
- [INV-11] Never log bearer tokens, API keys, or PII in structured logs.
- [INV-12] Wrap new React route trees in `<AppErrorBoundary>`.

## Scoped Rules (Loaded On Demand)
- `src/billing/**` -> `.claude/rules/billing.md`
- `db/migrations/**` -> `.claude/rules/migrations.md`
- `release/**` -> `.claude/rules/release.md`
"""

    scoped_rules = {
        "billing": """---
paths: ["src/billing/**"]
trigger: glob
globs: "src/billing/**"
---
- [INV-05] Require `Idempotency-Key` header on all billing mutations.
- [INV-06] Store money as integer minor units (cents), never float.
- Emit balanced double-entry ledger pairs inside serializable transactions.
- Verify Stripe webhook raw-body HMAC before parsing; enqueue async jobs (<2s ACK).
""",
        "migrations": """---
paths: ["db/migrations/**"]
trigger: glob
globs: "db/migrations/**"
---
- [INV-07] Use expand-and-contract (zero-downtime) migrations; batch backfills at 5k rows.
- [INV-08] Never drop columns in the same release as code removal.
- Use `CREATE INDEX CONCURRENTLY`, `lock_timeout='3s'`, `statement_timeout='30s'`, `NOT VALID` FKs.
""",
        "release": """---
paths: ["release/**"]
trigger: glob
globs: "release/**"
---
- [INV-09] Require SemVer tag + signed changelog entry.
- [INV-10] Attach a verified rollback command and pass 15m 5% canary health checks.
""",
    }

    baseline = {
        "name": "Bloated Monolith (+2 Eager @imports)",
        "main_text": bloated_main,
        "eager_imports": {
            "docs/style-guide.md": eager_import_1,
            "docs/architecture-overview.md": eager_import_2,
        },
        "scoped_rules": {},
    }
    trimmed = {
        "name": "Trimmed Single-File Card",
        "main_text": trimmed_main,
        "eager_imports": {},
        "scoped_rules": {},
    }
    modular = {
        "name": "Modular Split (Root + Path-Scoped Rules)",
        "main_text": modular_root,
        "eager_imports": {},
        "scoped_rules": scoped_rules,
    }
    return baseline, trimmed, modular


def audit_info_loss(variant: Dict[str, object], enforce_24kb_cap: bool = False) -> Dict[str, object]:
    """Check how many of the 12 actionable invariants survive ingestion."""
    main_text = strip_html_comments(variant["main_text"])
    if enforce_24kb_cap:
        raw = main_text.encode("utf-8")[:ANTIGRAVITY_BYTE_CAP]
        main_text = raw.decode("utf-8", errors="ignore")

    corpus_parts = [main_text]
    corpus_parts.extend(variant["eager_imports"].values())
    corpus_parts.extend(variant["scoped_rules"].values())
    full_corpus = "\n".join(corpus_parts)

    present = [inv_id for inv_id, _, _ in ACTIONABLE_INVARIANTS if f"[{inv_id}]" in full_corpus]
    missing = [inv_id for inv_id, _, _ in ACTIONABLE_INVARIANTS if f"[{inv_id}]" not in full_corpus]
    return {
        "total_invariants": len(ACTIONABLE_INVARIANTS),
        "preserved": len(present),
        "missing": missing,
        "info_loss_pct": round((len(missing) / len(ACTIONABLE_INVARIANTS)) * 100.0, 1),
    }


def simulate_session(
    startup_tokens: int,
    scoped_tokens_by_domain: Dict[str, int],
    has_volatile_cache_buster: bool,
    turn_domains: List[str],
) -> Dict[str, float]:
    """
    Late-2026 prompt cache pricing (Claude Code / Codex):
      - Cache write = 1.25x base input
      - Cache read  = 0.05x base input
    Volatile top-of-file metadata busts the prefix cache every turn (1.25x/turn).
    """
    loaded_domains = set()
    effective_units = 0.0
    raw_prefix_tokens = 0

    for idx, dom in enumerate(turn_domains):
        new_scoped_added = False
        if dom in scoped_tokens_by_domain and dom not in loaded_domains:
            loaded_domains.add(dom)
            new_scoped_added = True
        active_scoped = sum(scoped_tokens_by_domain[d] for d in loaded_domains)
        turn_prefix = startup_tokens + active_scoped
        raw_prefix_tokens += turn_prefix

        if has_volatile_cache_buster:
            effective_units += turn_prefix * 1.25
        else:
            if idx == 0:
                effective_units += turn_prefix * 1.25
            elif new_scoped_added:
                prev_prefix = turn_prefix - scoped_tokens_by_domain[dom]
                effective_units += prev_prefix * 0.05 + scoped_tokens_by_domain[dom] * 1.25
            else:
                effective_units += turn_prefix * 0.05

    return {
        "turns": len(turn_domains),
        "raw_prefix_tokens": raw_prefix_tokens,
        "effective_billed_input_units": round(effective_units, 1),
    }


def generate_svg_chart(results: Dict[str, object], out_path: Path) -> None:
    v = results["variants"]
    b = v["bloated_monolith"]
    t = v["trimmed_single_file"]
    m = v["modular_split"]

    max_tok = b["startup_metrics"]["est_tokens"]
    max_cost = b["session_20t_typical"]["effective_billed_input_units"]

    def bar_w(val: float, max_val: float, width: int = 330) -> int:
        return max(10, int(round((val / max_val) * width)))

    b_tok = b["startup_metrics"]["est_tokens"]
    t_tok = t["startup_metrics"]["est_tokens"]
    m_tok = m["startup_metrics"]["est_tokens"]

    b_cost = b["session_20t_typical"]["effective_billed_input_units"]
    t_cost = t["session_20t_typical"]["effective_billed_input_units"]
    m_cost = m["session_20t_typical"]["effective_billed_input_units"]

    r = results["reductions"]

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 470" width="880" height="470">
  <defs>
    <style>
      .bg {{ fill: #0b1120; }}
      .card {{ fill: #111827; stroke: #1f2937; stroke-width: 1.5; rx: 12; }}
      .title {{ fill: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 20px; font-weight: 700; }}
      .sub {{ fill: #94a3b8; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 13px; }}
      .sec {{ fill: #e2e8f0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 14px; font-weight: 600; }}
      .lbl {{ fill: #cbd5e1; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 12.5px; }}
      .val {{ fill: #f8fafc; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 12.5px; font-weight: 700; }}
      .foot {{ fill: #64748b; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 11px; }}
    </style>
  </defs>
  <rect class="bg" width="880" height="470"/>
  <text x="32" y="42" class="title">AGENTS.md / CLAUDE.md / GEMINI.md Bloat vs. Modular Path-Scoped Split</text>
  <text x="32" y="64" class="sub">Automated reproducible benchmark | Startup prefix tokens &amp; 20-turn cached cost units (0.0% info-loss)</text>

  <!-- Panel 1 -->
  <rect x="32" y="88" width="816" height="156" class="card"/>
  <text x="52" y="116" class="sec">1. Always-Loaded Startup Prefix (Est. Tokens — lower is better)</text>

  <text x="52" y="148" class="lbl">Bloated Monolith (+2 @imports)</text>
  <rect x="295" y="134" width="{bar_w(b_tok, max_tok)}" height="20" rx="5" fill="#ef4444"/>
  <text x="{304 + bar_w(b_tok, max_tok)}" y="149" class="val">{b_tok:,} tok ({b['startup_metrics']['utf8_bytes']:,} B)</text>

  <text x="52" y="184" class="lbl">Trimmed Single-File Card</text>
  <rect x="295" y="170" width="{bar_w(t_tok, max_tok)}" height="20" rx="5" fill="#f59e0b"/>
  <text x="{304 + bar_w(t_tok, max_tok)}" y="185" class="val">{t_tok:,} tok (-{r['trimmed_vs_bloated_startup_tok_pct']}%)</text>

  <text x="52" y="220" class="lbl">Modular Split (Root + Path Rules)</text>
  <rect x="295" y="206" width="{bar_w(m_tok, max_tok)}" height="20" rx="5" fill="#10b981"/>
  <text x="{304 + bar_w(m_tok, max_tok)}" y="221" class="val">{m_tok:,} tok (-{r['modular_vs_bloated_startup_tok_pct']}%)</text>

  <!-- Panel 2 -->
  <rect x="32" y="262" width="816" height="156" class="card"/>
  <text x="52" y="290" class="sec">2. 20-Turn Typical Session Effective Prefix Cost Units (1.25x Write / 0.05x Read)</text>

  <text x="52" y="322" class="lbl">Bloated Monolith (6 Smells, Uncached)</text>
  <rect x="295" y="308" width="{bar_w(b_cost, max_cost)}" height="20" rx="5" fill="#ef4444"/>
  <text x="{304 + bar_w(b_cost, max_cost)}" y="323" class="val">{b_cost:,.0f} units (tail cut &gt;24KB)</text>

  <text x="52" y="358" class="lbl">Trimmed Single-File (Cached)</text>
  <rect x="295" y="344" width="{bar_w(t_cost, max_cost)}" height="20" rx="5" fill="#f59e0b"/>
  <text x="{304 + bar_w(t_cost, max_cost)}" y="359" class="val">{t_cost:,.1f} units (-{r['trimmed_vs_bloated_20t_typical_pct']}%)</text>

  <text x="52" y="394" class="lbl">Modular Split (Cached + 1 Domain)</text>
  <rect x="295" y="380" width="{bar_w(m_cost, max_cost)}" height="20" rx="5" fill="#10b981"/>
  <text x="{304 + bar_w(m_cost, max_cost)}" y="395" class="val">{m_cost:,.1f} units (-{r['modular_vs_bloated_20t_typical_pct']}%)</text>

  <text x="32" y="446" class="foot">Scope: Instruction prefix only (not total monthly bill). 24KB cap audit: Bloated loses {b["info_loss_under_24kb_cap"]["info_loss_pct"]}% ({", ".join(b["info_loss_under_24kb_cap"]["missing"])}); Modular loses {m["info_loss_under_24kb_cap"]["info_loss_pct"]}% | @AgentTokenBench</text>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")


def main() -> None:
    out_dir = Path("artifacts/file_generation/ttl=63d/output/bench_007")
    out_dir.mkdir(parents=True, exist_ok=True)

    baseline, trimmed, modular = build_fixtures()
    variants_in = [
        ("bloated_monolith", baseline),
        ("trimmed_single_file", trimmed),
        ("modular_split", modular),
    ]

    typical_20t = ["general"] * 17 + ["billing"] * 3
    all_domains_20t = ["general"] * 14 + ["billing"] * 3 + ["migrations"] * 2 + ["release"] * 1

    variants_out: Dict[str, object] = {}
    for key, var in variants_in:
        effective_main = strip_html_comments(var["main_text"])
        startup_combined = effective_main + "\n" + "\n".join(var["eager_imports"].values())
        startup_metrics = text_metrics(startup_combined)
        lint_report = lint_config(var["main_text"], var["eager_imports"])
        scoped_toks = {k: estimate_tokens(v) for k, v in var["scoped_rules"].items()}
        has_volatile = len(lint_report["details"]["volatile_cache_buster"]) > 0

        variants_out[key] = {
            "label": var["name"],
            "main_file_metrics": text_metrics(var["main_text"]),
            "startup_metrics": startup_metrics,
            "scoped_rules_tokens": scoped_toks,
            "lint_report": lint_report,
            "session_20t_typical": simulate_session(
                startup_metrics["est_tokens"], scoped_toks, has_volatile, typical_20t
            ),
            "session_20t_all_domains": simulate_session(
                startup_metrics["est_tokens"], scoped_toks, has_volatile, all_domains_20t
            ),
            "info_loss_full": audit_info_loss(var, enforce_24kb_cap=False),
            "info_loss_under_24kb_cap": audit_info_loss(var, enforce_24kb_cap=True),
        }

    b_tok = variants_out["bloated_monolith"]["startup_metrics"]["est_tokens"]
    t_tok = variants_out["trimmed_single_file"]["startup_metrics"]["est_tokens"]
    m_tok = variants_out["modular_split"]["startup_metrics"]["est_tokens"]

    b_typ = variants_out["bloated_monolith"]["session_20t_typical"]["effective_billed_input_units"]
    t_typ = variants_out["trimmed_single_file"]["session_20t_typical"]["effective_billed_input_units"]
    m_typ = variants_out["modular_split"]["session_20t_typical"]["effective_billed_input_units"]

    t_all = variants_out["trimmed_single_file"]["session_20t_all_domains"]["effective_billed_input_units"]
    m_all = variants_out["modular_split"]["session_20t_all_domains"]["effective_billed_input_units"]

    results = {
        "benchmark": "AGENTS.md / CLAUDE.md / GEMINI.md Bloat & 6-Smell Static Linter",
        "type": "Automated reproducible benchmark",
        "scope_note": "Measurements apply strictly to instruction-file prefix tokens and 20-turn prefix cost units, not total monthly bills.",
        "variants": variants_out,
        "reductions": {
            "trimmed_vs_bloated_startup_tok_pct": round((1 - t_tok / b_tok) * 100, 1),
            "modular_vs_bloated_startup_tok_pct": round((1 - m_tok / b_tok) * 100, 1),
            "modular_vs_trimmed_startup_tok_pct": round((1 - m_tok / t_tok) * 100, 1),
            "trimmed_vs_bloated_20t_typical_pct": round((1 - t_typ / b_typ) * 100, 1),
            "modular_vs_bloated_20t_typical_pct": round((1 - m_typ / b_typ) * 100, 1),
            "modular_vs_trimmed_20t_typical_pct": round((1 - m_typ / t_typ) * 100, 1),
            "modular_vs_trimmed_20t_all_domains_delta_pct": round(((m_all - t_all) / t_all) * 100, 1),
            "bloated_vs_modular_cost_multiplier": round(b_typ / m_typ, 1),
        },
    }

    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    generate_svg_chart(results, out_dir / "chart.svg")
    print(json.dumps({
        "main_file": {k: variants_out[k]["main_file_metrics"] for k in variants_out},
        "startup": {k: variants_out[k]["startup_metrics"] for k in variants_out},
        "lint": {
            k: (variants_out[k]["lint_report"]["categories_triggered"], variants_out[k]["lint_report"]["total_findings"])
            for k in variants_out
        },
        "typical_20t": {k: variants_out[k]["session_20t_typical"] for k in variants_out},
        "all_domains_20t": {k: variants_out[k]["session_20t_all_domains"] for k in variants_out},
        "info_loss_24kb": {k: variants_out[k]["info_loss_under_24kb_cap"] for k in variants_out},
        "reductions": results["reductions"],
    }, indent=2))


if __name__ == "__main__":
    main()
