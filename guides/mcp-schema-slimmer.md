# MCP Schema Slimmer & Prompt-Cache Order Auditor (`mcp_schema_slim.py`)

Auto-generated MCP `tools/list` schemas from Pydantic v2, FastMCP, Zod, and OpenAPI adapters carry heavy structural boilerplate that gets re-sent on **every coding agent session** across **Claude Code**, **OpenAI Codex**, **Google Antigravity**, **Grok Build (formerly Cursor)**, and **OpenCode**.

Worse, non-deterministic tool registration order silently shuffles your tool catalog prefix between restarts — turning `0.05×` Prompt Cache reads into `1.25×`–`2.5×` cache writes (**20×–40×** prefix cost spikes).

[`tools/mcp_schema_slim.py`](../tools/mcp_schema_slim.py) is a **zero-dependency, stdlib-only Python 3.11+ CLI** that audits, sorts, compacts, and contract-verifies any MCP `tools/list` JSON catalog in milliseconds.

---

## Quick Start (10 Seconds)

```bash
# Run against the built-in realistic 24-tool Pydantic/FastMCP catalog
python3 tools/mcp_schema_slim.py --demo --audit --verify

# Slim a real tools/list export and verify 0% contract loss
python3 tools/mcp_schema_slim.py tools_list.json --out tools_slim.json --verify

# Gate CI / GitHub Actions on deterministic sort order + startup token budget
python3 tools/mcp_schema_slim.py tools_list.json --audit --verify --strict --max-tokens 2500

# Pipe from stdin with strict JSON Schema ["T", "null"] compatibility
cat tools_list.json | python3 tools/mcp_schema_slim.py - --preserve-null-type > tools_slim.json
```

---

## Verified Sandbox Results (24-Tool Demo Catalog)

Measured with `python3 tools/mcp_schema_slim.py --demo --audit --verify` on identical 24-tool Pydantic/FastMCP-style input (`ceil(chars / 4)` token estimate; measured scope is the MCP `tools/list` payload only, not total monthly API spend):

| Mode | UTF-8 Bytes | Lines | Est. Tokens | Reduction | Contract Verification (`--verify`) |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **Original** (pretty, unsorted) | 28,996 B | 1,012 | ~7,249 | Baseline | `CACHE-01` error (unsorted tools) |
| **Slimmed (`--pretty`)** | 15,771 B | 585 | ~3,943 | **-45.6%** (`-13,225 B`) | PASS (`0%` loss, 24/24 tools) |
| **Slimmed (`--preserve-null-type`)** | 9,947 B | 1 | ~2,487 | **-65.7%** (`-19,049 B`) | PASS (`0%` loss, 24/24 tools) |
| **Slimmed (default compact)** | **9,596 B** | **1** | **~2,399** | **-66.9%** (`-19,400 B`) | **PASS (`0%` loss, 24/24 tools)** |

Exact cleanup counts on the 24-tool demo catalog:
- `91` redundant `"title"` fields stripped
- `39` verbose `anyOf: [{"type": T}, {"type": "null"}]` wrappers collapsed
- `39` redundant `"default": null` keys removed
- `24` `"additionalProperties": false` keys stripped
- `24` multi-line `Args:`/`Returns:` docstring blocks trimmed to their high-signal summary sentence
- `1` `CACHE-01` unsorted tool-order trap fixed via deterministic alphabetical sorting

---

## What It Audits & Fixes

| Rule / Check | Severity | What It Catches |
| :--- | :--- | :--- |
| `CACHE-01` | `ERROR` | Unsorted tool names that shift the static tool prefix across server restarts, breaking `0.05×` Prompt Cache hits. |
| `BUDGET-01` | `ERROR` | Original catalog exceeds your `--max-tokens` startup budget. |
| `BLOAT-01` | `WARN` | Auto-generated `"title"` fields emitted by Pydantic/FastMCP on every object and property. |
| `BLOAT-02` | `WARN` | Verbose `anyOf: [{"type": T}, {"type": "null"}]` wrappers on optional parameters. |
| `BLOAT-03` | `WARN` | Oversized descriptions or duplicated `Args:`/`Parameters:`/`Returns:` docstring sections. |

---

## Before vs. After Example

**Before (Pydantic / FastMCP default):**

```json
"body": {
  "title": "Body",
  "anyOf": [
    {"type": "string"},
    {"type": "null"}
  ],
  "default": null,
  "description": "Detailed Markdown body of the issue.\n\nArgs:\n  body: Markdown text"
}
```

**After (`mcp_schema_slim.py` compact):**

```json
"body":{"description":"Detailed Markdown body of the issue.","type":"string"}
```

---

## Edge Cases & Safety Guardrails (When Not to Collapse)

1. **Multi-type `anyOf` unions (`string | integer`)**: Never collapsed. `mcp_schema_slim.py` only collapses `anyOf` when it has **exactly two branches** — one `{"type": "null"}` and one pure scalar `{"type": T}` with no extra constraints.
2. **`$ref`, `enum`, `pattern`, `format`, and numeric bounds**: Branches containing `$ref` or validation constraints are left untouched, and `--verify` explicitly asserts 100% parity on tool names, parameter names, `required` arrays, `enum` lists, and numeric/length bounds.
3. **Strict null validators**: If your downstream MCP server validates explicit `null` values in JSON arguments (rather than omitted optional keys), pass `--preserve-null-type` to emit `"type": ["string", "null"]` (`-65.7%` vs `-66.9%` compact).
4. **Input envelope flexibility**: Supports raw tool lists (`[...]`), standard MCP objects (`{"tools": [...]}`), and full JSON-RPC responses (`{"jsonrpc": "2.0", "result": {"tools": [...]}}`).

---

## GitHub Actions CI Integration

Drop this step into `.github/workflows/mcp-budget.yml` to block PRs that bloat your MCP catalog or break deterministic cache order:

```yaml
- name: Audit MCP tool schema budget & cache order
  run: |
    python3 tools/mcp_schema_slim.py mcp/tools_list.json \
      --audit --verify --strict --max-tokens 2500 --format markdown >> "$GITHUB_STEP_SUMMARY"
```

---

## Quick-Reference Card & Mirror

- **Downloadable 1-Page PDF Cheat Sheet:** [cheatsheets/mcp-schema-slim-cheatsheet.pdf](../cheatsheets/mcp-schema-slim-cheatsheet.pdf)
- **CLI Source:** [tools/mcp_schema_slim.py](../tools/mcp_schema_slim.py)
- **Daily Visual Benchmarks & Tools Mirror:** [t.me/AgentTokenBench](https://t.me/AgentTokenBench)
