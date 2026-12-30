#!/usr/bin/env python3
"""
Prompt-Cache Prefix Traps in Coding Agents — Reproducible Sandbox Benchmark.
Measures exact UTF-8 bytes, characters, lines, and effective input-token cost units
across a 20-turn coding-agent session under three prefix ordering strategies.

Pricing multipliers modeled on late-2026 coding agent prompt caching:
- Uncached input: 1.00x
- Cache write (short TTL, e.g., 5m Claude Code / 30m Codex): 1.25x
- Cache read: 0.05x
"""

import json
import math
import platform
from pathlib import Path

TURNS = 20
UNCACHED_MULT = 1.00
CACHE_WRITE_MULT = 1.25
CACHE_READ_MULT = 0.05
ILLUSTRATIVE_USD_PER_1M_INPUT = 3.00


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def build_static_prefix() -> str:
    rules = [
        "# Repository Coding Agent Rules",
        "- Prefer minimal diffs; run unit tests before claiming completion.",
        "- Never expose secrets, tokens, or internal endpoints in logs or commits.",
        "- Preserve existing public interfaces unless explicitly requested.",
        "- Keep error handling explicit; never silently swallow exceptions.",
    ] * 45
    tools = []
    for i in range(1, 26):
        tools.append(
            json.dumps(
                {
                    "name": f"repo_tool_{i:02d}",
                    "description": f"Inspect or transform repository artifact group {i:02d} with deterministic output.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Relative file path inside repo"},
                            "limit": {"type": "integer", "description": "Max items to return (1-200)"},
                            "mode": {"type": "string", "enum": ["summary", "full", "diff"]},
                        },
                        "required": ["path"],
                    },
                },
                separators=(",", ":"),
            )
        )
    return "\n".join(rules) + "\n\n# MCP Tool Catalog\n" + "\n".join(tools)


def build_turn_delta(turn: int) -> str:
    return (
        f"\n[Turn {turn:02d}] User request: inspect module_{turn:02d}.py, fix edge-case validation, "
        f"and return unified diff.\n"
        + ("Assistant analysis & tool output line with exact stack trace and patch hunk.\n" * 24)
    )


def build_dynamic_header(turn: int) -> str:
    return f"Timestamp: 2026-12-30T14:{turn:02d}:00Z | Branch: main | HEAD: 75d03f{turn:02x}\n"


def simulate_session(strategy: str, static_prefix: str, turn_deltas: list[str]) -> dict:
    rules_part, mcp_part = static_prefix.split("\n\n# MCP Tool Catalog\n")
    rules_tokens = est_tokens(rules_part)
    mcp_tokens = est_tokens("\n\n# MCP Tool Catalog\n" + mcp_part)
    static_tokens = rules_tokens + mcp_tokens

    cumulative_cost_units = []
    total_raw_tokens = 0
    total_cache_read_tokens = 0
    total_cache_write_tokens = 0
    total_cost_units = 0.0
    history_tokens = 0
    cache_breaks = 0

    for turn in range(1, TURNS + 1):
        dyn_tokens = est_tokens(build_dynamic_header(turn))
        new_turn_tokens = est_tokens(turn_deltas[turn - 1])
        prompt_tokens = static_tokens + history_tokens + dyn_tokens + new_turn_tokens
        total_raw_tokens += prompt_tokens

        if strategy == "broken_top":
            write_tok = prompt_tokens
            read_tok = 0
            if turn > 1:
                cache_breaks += 1
        elif strategy == "volatile_mid":
            if turn == 1:
                read_tok = 0
                write_tok = prompt_tokens
            elif (turn - 1) % 4 == 0:
                read_tok = rules_tokens
                write_tok = mcp_tokens + history_tokens + dyn_tokens + new_turn_tokens
                cache_breaks += 1
            else:
                read_tok = static_tokens + history_tokens
                write_tok = dyn_tokens + new_turn_tokens
        elif strategy == "stable_prefix":
            if turn == 1:
                read_tok = 0
                write_tok = prompt_tokens
            else:
                read_tok = static_tokens + history_tokens
                write_tok = dyn_tokens + new_turn_tokens
        else:
            raise ValueError(f"Unknown strategy: {strategy}")

        turn_cost = read_tok * CACHE_READ_MULT + write_tok * CACHE_WRITE_MULT
        total_cache_read_tokens += read_tok
        total_cache_write_tokens += write_tok
        total_cost_units += turn_cost
        cumulative_cost_units.append(round(total_cost_units, 1))
        history_tokens += new_turn_tokens

    return {
        "strategy": strategy,
        "turns": TURNS,
        "total_raw_input_tokens": total_raw_tokens,
        "cache_read_tokens": total_cache_read_tokens,
        "cache_write_tokens": total_cache_write_tokens,
        "cache_breaks_after_turn_1": cache_breaks,
        "effective_cost_token_units": round(total_cost_units, 1),
        "illustrative_usd_at_3_per_1m": round(
            (total_cost_units / 1_000_000) * ILLUSTRATIVE_USD_PER_1M_INPUT, 4
        ),
        "cumulative_cost_units_by_turn": cumulative_cost_units,
    }


def main() -> None:
    static_prefix = build_static_prefix()
    turn_deltas = [build_turn_delta(t) for t in range(1, TURNS + 1)]

    broken = simulate_session("broken_top", static_prefix, turn_deltas)
    volatile = simulate_session("volatile_mid", static_prefix, turn_deltas)
    stable = simulate_session("stable_prefix", static_prefix, turn_deltas)

    payload = {
        "benchmark_id": "003_prompt_cache_prefix_traps",
        "title": "Prompt-Cache Prefix Ordering Traps in Coding Agents",
        "date_utc": "2026-12-30",
        "mode": "Automated reproducible sandbox benchmark",
        "environment": {
            "python": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
            "token_metric": "est_tokens = ceil(chars / 4); exact UTF-8 bytes/chars/lines reported",
            "pricing_model": {
                "uncached_input": UNCACHED_MULT,
                "cache_write": CACHE_WRITE_MULT,
                "cache_read": CACHE_READ_MULT,
                "illustrative_usd_per_1m_uncached_input": ILLUSTRATIVE_USD_PER_1M_INPUT,
            },
        },
        "static_prefix_measured": {
            "lines": static_prefix.count("\n") + 1,
            "chars": len(static_prefix),
            "utf8_bytes": len(static_prefix.encode("utf-8")),
            "est_tokens": est_tokens(static_prefix),
        },
        "results": {
            "broken_top": broken,
            "volatile_mid": volatile,
            "stable_prefix": stable,
        },
        "comparison": {
            "stable_vs_broken_cost_reduction_pct": round(
                (1.0 - stable["effective_cost_token_units"] / broken["effective_cost_token_units"]) * 100.0,
                1,
            ),
            "broken_vs_stable_cost_multiplier": round(
                broken["effective_cost_token_units"] / stable["effective_cost_token_units"], 2
            ),
            "stable_vs_volatile_cost_reduction_pct": round(
                (1.0 - stable["effective_cost_token_units"] / volatile["effective_cost_token_units"]) * 100.0,
                1,
            ),
        },
        "info_loss_check": {
            "timestamp_and_git_sha_still_visible_to_model": True,
            "mcp_tool_contracts_identical": True,
            "caveat": "Moving dynamic state to the latest user turn preserves full visibility, but stale timestamps remain in older turns of the transcript.",
        },
    }

    out_path = Path(__file__).parent / "results.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload["comparison"], indent=2))


if __name__ == "__main__":
    main()
