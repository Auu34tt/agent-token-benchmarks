# Unittest Failure-Only Output Filter vs. Verbose Test Runner Bloat

> **Automated reproducible sandbox benchmark** · Python `3.11.2` on `Linux 6.12.105+` · Measured on `2026-12-30`

![Unittest Tool-Output Bloat vs. Failure-Only Filter](chart.svg)

## Why This Matters

When an AI coding agent (**Claude Code**, **OpenAI Codex**, **Google Antigravity**, **Grok Build (formerly Cursor)**, **OpenCode**, or **GitHub Copilot**) runs `python3 -m unittest -v` during a debugging loop, every passing test line and fixture `INFO` log is injected straight into the conversation history. Because LLM APIs are stateless, that bloated tool output is re-sent across every remaining turn until compaction or `/clear`.

## Benchmark Results (Identical 120-Test Suite)

Suite profile: **120 tests** (`114` passed, `1` assertion failure with string diff, `3` runtime errors — `ZeroDivisionError`, `KeyError`, `TypeError` — and `2` skipped).

### 1. Single Test Run Output

| Strategy | Lines | Chars / UTF-8 Bytes | Est. Tokens (`ceil(chars/4)`) | Reduction vs. Verbose | Info-Loss Audit |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **Raw `unittest -v` + INFO logs** | 523 | 68,831 | 17,208 | Baseline | 0.0% (Passes) |
| **Standard `unittest` + INFO logs** | 403 | 56,928 | 14,232 | -17.3% | 0.0% (Passes) |
| **Failure-Only Compact Filter** | **36** | **1,920** | **480** | **-97.2% (`35.85×`)** | **0.0% (Passes)** |
| **Naive 1-Line Truncation** *(anti-pattern)* | 6 | 464 | 116 | -99.3% | **50.0% (FAILS)** |

### 2. 12-Turn Agentic Debug Loop (3 Test Runs: Turns 1, 5, 9)

Model: `4,000`-token static prefix, `600` new tokens per turn, `0.05×` prompt cache read, `1.25×` cache write, `$3.00/1M` illustrative uncached input baseline.

| Strategy | Final Context | Raw Cumulative Input | Effective Cached Units | Illustrative Cached Cost | Illustrative Uncached Cost |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Raw `unittest -v` + INFO logs** | 62,824 | 511,792 | 100,978.4 | $0.3029 | $1.5354 |
| **Standard `unittest` + INFO logs** | 53,896 | 440,368 | 86,693.6 | $0.2601 | $1.3211 |
| **Failure-Only Compact Filter** | **12,640** | **110,320** | **20,684.0** | **$0.0621 (-79.5%)** | **$0.3310 (-78.4%)** |

> **Scope note:** These savings apply strictly to test-runner tool output and the modeled 12-turn debug loop, not your entire monthly API invoice.

## Sample Filtered Output (`480` est. tokens, `0%` Info Loss)

```text
SUMMARY: Ran 120 tests in 0.008s | FAILED (failures=1, errors=3, skipped=2)
---
ERROR: test_zero_total_tokens_edge_case (test_suite.TestBillingSuite.test_zero_total_tokens_edge_case)
  File "test_suite.py", line 45, in test_zero_total_tokens_edge_case
    self.assertEqual(compute_cache_discount(0, 0), 0.0)
                     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "test_suite.py", line 12, in compute_cache_discount
    return (read_tokens * rate) / total
           ~~~~~~~~~~~~~~~~~~~^~~~~~~~~
ZeroDivisionError: float division by zero
```

## When This Breaks (Caveats & Edge Cases)

1. **Passing tests with side-effect diagnostics:** If you are debugging a flaky test that passes locally but logs a subtle warning, a failure-only filter hides that `INFO`/`WARNING` log. Keep an explicit `--verbose` escape hatch.
2. **Deep stdlib / framework failures:** Dropping non-project stack frames can hide root causes inside third-party ORM or async event-loop internals. Only strip `unittest/` frames, or whitelist your `src/` + `tests/` directories.
3. **Naive 1-line truncation is a trap:** Stripping tracebacks to save an extra ~360 tokens (`480 -> 116`) forces the agent to burn **2–4 extra file-read turns** just to find the failing line numbers—costing far more than it saves.

## Reproduce Locally

```bash
python3 benchmarks/004_unittest_failure_only_filter/bench.py
```

- Raw data: [`results.json`](results.json)
- Benchmark script: [`bench.py`](bench.py)
- Daily visual benchmarks: [t.me/AgentTokenBench](https://t.me/AgentTokenBench)
