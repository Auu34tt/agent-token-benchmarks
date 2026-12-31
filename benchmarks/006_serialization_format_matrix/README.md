# TOON vs. JSON vs. YAML vs. TSV vs. Markdown Tables for MCP Tool Outputs

**Automated reproducible benchmark** comparing six structured serialization formats across three realistic coding-agent MCP workloads: (1) a 60-row uniform SQL telemetry table, (2) an 18-node deeply nested irregular config tree, and (3) a 12-case adversarial delimiter-injection & type-coercion fuzz suite.

> **Scope & Honesty Note:** Measured savings apply strictly to structured MCP tool-output serialization payloads (`est_tokens = ceil(chars / 4)` reported alongside exact UTF-8 bytes, characters, and line counts), **not** total monthly API billing across all workloads.

![MCP Tool Output Serialization Chart](./chart.svg)

## Exact Measured Results

### 1. Uniform Flat Table (60 SQL Telemetry Rows)

| Format | UTF-8 Bytes | Chars | Lines | Est. Tokens | vs. JSON-Pretty | Round-Trip Fidelity |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **JSON-Pretty (`indent=2`)** | 9,762 | 9,762 | 542 | 2,441 | Baseline | 100% lossless |
| **JSON-Compact** | 6,881 | 6,881 | 1 | 1,721 | -29.5% | 100% lossless |
| **YAML** | 6,819 | 6,819 | 420 | 1,705 | -30.2% | 100% lossless (with quoting) |
| **Markdown Table** | 3,983 | 3,983 | 62 | 996 | -59.2% | **Lossy (75.0% fuzz failure)** |
| **TOON (Tabular)** | **3,097** | **3,097** | **61** | **775** | **-68.3% (-55.0% vs Compact)** | **100% lossless** |
| **TSV (Strict RFC)** | 2,963 | 2,963 | 61 | 741 | -69.6% | Flat-only; stringifies types |

### 2. Deeply Nested Irregular Tree (18 Heterogeneous Service Configs)

| Format | UTF-8 Bytes | Chars | Lines | Est. Tokens | vs. JSON-Pretty | vs. JSON-Compact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **JSON-Pretty (`indent=2`)** | 6,611 | 6,611 | 404 | 1,653 | Baseline | +75.5% |
| **TOON (YAML-Style Fallback)** | 4,719 | 4,719 | 265 | 1,180 | -28.6% | **+25.3% WORSE** |
| **YAML** | 4,178 | 4,178 | 264 | 1,045 | -36.8% | +10.9% |
| **JSON-Compact (Winner)** | **3,766** | **3,766** | **1** | **942** | **-43.0%** | **Baseline (Winner)** |

### 3. Adversarial Delimiter-Injection & Type-Coercion Fuzz Audit (12 Cases)

| Format | Recovered / 12 | Info-Loss % | Primary Failure Modes |
| :--- | ---: | ---: | :--- |
| **JSON-Compact** | **12 / 12** | **0.0%** | None |
| **TOON (Spec-Quoted)** | **12 / 12** | **0.0%** | None (quotes commas, colons, newlines, `"null"`, `"true"`, `"0042"`) |
| **Markdown Table** | 3 / 12 | **75.0%** | Pipes (`\|`) split columns, newlines break rows, leading spaces trimmed, `null`/`"null"`/`""` collapse |
| **Naive TSV** | 2 / 12 | **83.3%** | Tabs & newlines shift columns; `None` vs `""`, `"true"` vs `true`, and `"3.140"` lose types |

## Copy-Paste Routing Rule for MCP Servers

- **Uniform flat arrays (`>= 5` rows of primitives):** Emit **spec-quoted TOON** (`-68.3%` vs JSON-Pretty, `-55.0%` vs JSON-Compact, `0.0%` info-loss).
- **Nested, heterogeneous, or irregular objects/trees:** Emit **JSON-Compact** (`separators=(",", ":")`) — beats TOON by `25.3%` with zero custom parser overhead.
- **Never** emit unescaped Markdown tables or naive TSV for raw logs, stack traces, regexes, or user strings.

## Reproduce Locally (Zero Dependencies, Python 3.11+)

```bash
python3 benchmarks/006_serialization_format_matrix/bench.py
```

Raw output: [`results.json`](./results.json) • Script: [`bench.py`](./bench.py) • Channel: [@AgentTokenBench](https://t.me/AgentTokenBench)
