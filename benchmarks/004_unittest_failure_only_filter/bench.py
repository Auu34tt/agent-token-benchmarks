#!/usr/bin/env python3
"""
Automated reproducible sandbox benchmark:
Comparing raw verbose unittest output vs. standard unittest vs. a zero-dependency
failure-only filter vs. naive 1-line truncation (info-loss control) on a realistic
120-test Python suite, plus 12-turn agentic debug-loop cost compounding.

Zero external dependencies (Python 3.11+ stdlib only).
"""

import json
import math
import platform
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def measure(text: str) -> dict:
    raw = text.encode("utf-8")
    return {
        "lines": text.count("\n") + (1 if text and not text.endswith("\n") else 0),
        "chars": len(text),
        "utf8_bytes": len(raw),
        "est_tokens": est_tokens(text),
    }


SUITE_CODE = r'''
import logging
import unittest

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("agent_service")


def compute_cache_discount(read_tokens: int, write_tokens: int, rate: float = 0.05) -> float:
    # Intentional bug for TestBillingSuite.test_zero_total_tokens_edge_case
    total = read_tokens + write_tokens
    return (read_tokens * rate) / total


def resolve_mcp_tool(registry: dict, name: str) -> dict:
    # Intentional bug for TestMcpRouterSuite.test_missing_tool_fallback
    return registry[name]


def format_budget_header(budget: int, used: int) -> str:
    # Intentional bug for TestContextBudgetSuite.test_header_percentage_format
    pct = round((used / budget) * 100, 1)
    return f"budget={budget} used={used} pct={pct}%"


def merge_rule_scopes(root_rules: list, leaf_rules: list) -> list:
    # Intentional bug for TestRulesLoaderSuite.test_none_leaf_rules_handling
    return root_rules + leaf_rules


class _BaseSuite(unittest.TestCase):
    def setUp(self):
        log.info("Initializing fixture for %s (pool=8, cache_ttl=300s, region=us-east-1)", self.id())

    def tearDown(self):
        log.info("Tearing down fixture for %s (status=clean, leaked_handles=0)", self.id())


class TestAuthSuite(_BaseSuite):
    pass


class TestBillingSuite(_BaseSuite):
    def test_zero_total_tokens_edge_case(self):
        self.assertEqual(compute_cache_discount(0, 0), 0.0)


class TestMcpRouterSuite(_BaseSuite):
    def test_missing_tool_fallback(self):
        res = resolve_mcp_tool({"read_file": {"schema": "v1"}}, "search_code")
        self.assertEqual(res, {"error": "not_found"})


class TestContextBudgetSuite(_BaseSuite):
    def test_header_percentage_format(self):
        actual = format_budget_header(200000, 45000)
        # Expected 2-decimal precision
        self.assertEqual(actual, "budget=200000 used=45000 pct=22.50%")


class TestRulesLoaderSuite(_BaseSuite):
    def test_none_leaf_rules_handling(self):
        self.assertEqual(merge_rule_scopes(["no-secrets"], None), ["no-secrets"])


class TestStorageSuite(_BaseSuite):
    @unittest.skip("Requires external S3 sandbox fixture (disabled in offline CI)")
    def test_s3_multipart_resume(self):
        self.assertTrue(True)

    @unittest.skip("Requires PostgreSQL 17 container (disabled in offline CI)")
    def test_pg_advisory_lock_timeout(self):
        self.assertTrue(True)


def _attach_passing_tests():
    suites = [
        (TestAuthSuite, "auth_token_validation", 20),
        (TestBillingSuite, "invoice_cache_tier_calc", 19),
        (TestMcpRouterSuite, "mcp_schema_dispatch", 19),
        (TestContextBudgetSuite, "context_window_guard", 19),
        (TestRulesLoaderSuite, "agents_md_precedence", 19),
        (TestStorageSuite, "sqlite_snapshot_roundtrip", 18),
    ]
    for cls, prefix, count in suites:
        for i in range(1, count + 1):
            def _make_test(idx=i, p=prefix):
                def _test(self):
                    log.info("Running case %s_%02d with deterministic payload (bytes=1024)", p, idx)
                    self.assertEqual(idx * 2, idx + idx)
                return _test
            setattr(cls, f"test_{prefix}_{i:02d}", _make_test())


_attach_passing_tests()

if __name__ == "__main__":
    unittest.main()
'''


def filter_failure_only(raw_output: str, suite_filename: str = "test_suite.py") -> str:
    """
    Zero-dependency failure-only unittest filter:
    - Strips passing test lines and INFO/DEBUG setup logs.
    - Keeps every FAIL/ERROR header, user-code stack frames, exact assertion diff,
      exception line, and final summary.
    - Collapses stdlib unittest internal frames and shortens temp absolute paths.
    """
    lines = raw_output.splitlines()
    out = []
    state = "idle"  # idle -> header -> trace
    skip_frame_code = False
    summary_lines = []

    for line in lines:
        if line.startswith("======================================================================"):
            state = "header"
            skip_frame_code = False
            out.append("---")
            continue
        if re.match(r"^Ran \d+ tests? in ", line) or line.startswith(("FAILED", "OK")):
            state = "idle"
            summary_lines.append(line)
            continue
        if state == "header":
            if line.startswith("----------------------------------------------------------------------"):
                state = "trace"
                continue
            out.append(line)
            continue
        if state == "trace":
            if line.startswith("----------------------------------------------------------------------"):
                state = "idle"
                skip_frame_code = False
                continue
            if line.startswith("Traceback (most recent call last):"):
                continue
            if line.strip().startswith('File "'):
                if suite_filename in line:
                    skip_frame_code = False
                    short_line = re.sub(r'File ".*?([^/\\]+)"', r'File "\1"', line)
                    out.append(short_line)
                else:
                    skip_frame_code = True
                continue
            if line.strip() == "":
                continue
            # Exception lines start at column 0 (not indented), always keep them
            if not line.startswith(" "):
                skip_frame_code = False
                out.append(line)
                continue
            if skip_frame_code:
                continue
            out.append(line)

    header = ["SUMMARY: " + " | ".join(summary_lines)] if summary_lines else []
    return "\n".join(header + out) + "\n"


def naive_one_line_truncation(raw_output: str) -> str:
    """
    Anti-pattern control: keeps only FAIL/ERROR test names and final summary,
    stripping file/line locations and assertion diffs (causes severe info-loss).
    """
    lines = raw_output.splitlines()
    kept = []
    for line in lines:
        if line.startswith(("FAIL:", "ERROR:", "Ran ", "FAILED", "OK")):
            kept.append(line)
    return "\n".join(kept) + "\n"


def audit_info_loss(text: str) -> dict:
    expected_tests = [
        "test_zero_total_tokens_edge_case",
        "test_missing_tool_fallback",
        "test_header_percentage_format",
        "test_none_leaf_rules_handling",
    ]
    expected_errors = [
        "ZeroDivisionError",
        "KeyError: 'search_code'",
        "AssertionError: 'budget=200000 used=45000 pct=22.5%' != 'budget=200000 used=45000 pct=22.50%'",
        'TypeError: can only concatenate list (not "NoneType") to list',
    ]
    has_all_tests = all(t in text for t in expected_tests)
    has_all_errors = all(e in text for e in expected_errors)
    has_file_lines = len(re.findall(r'test_suite\.py", line \d+', text)) >= 4
    has_summary = ("Ran 120 tests" in text) and ("failures=1" in text) and ("errors=3" in text)
    passed_checks = sum([has_all_tests, has_all_errors, has_file_lines, has_summary])
    return {
        "failing_test_names_preserved": has_all_tests,
        "exact_errors_and_diffs_preserved": has_all_errors,
        "user_file_and_line_numbers_preserved": has_file_lines,
        "totals_summary_preserved": has_summary,
        "info_loss_pct": round((1 - passed_checks / 4) * 100, 1),
    }


def simulate_debug_loop(tool_output_tokens: int, turns: int = 12,
                        base_prefix_tokens: int = 4000,
                        per_turn_delta_tokens: int = 600,
                        cache_read_mult: float = 0.05,
                        cache_write_mult: float = 1.25,
                        usd_per_1m: float = 3.0) -> dict:
    """
    Simulates a 12-turn coding-agent debug session where the test runner runs
    on turns 1, 5, and 9 (3 test runs total during the fix-and-verify loop),
    assuming stable prompt caching (0.05x read, 1.25x write for new tokens).
    Also reports raw uncached cumulative tokens (quadratic history re-send).
    """
    raw_cumulative_input = 0
    effective_cached_units = 0.0
    history_tokens = base_prefix_tokens

    effective_cached_units += base_prefix_tokens * cache_write_mult
    raw_cumulative_input += base_prefix_tokens

    test_run_turns = {1, 5, 9}
    for t in range(1, turns + 1):
        new_tokens = per_turn_delta_tokens + (tool_output_tokens if t in test_run_turns else 0)
        effective_cached_units += history_tokens * cache_read_mult + new_tokens * cache_write_mult
        history_tokens += new_tokens
        raw_cumulative_input += history_tokens

    return {
        "turns": turns,
        "test_runs": len(test_run_turns),
        "final_context_tokens": history_tokens,
        "raw_cumulative_input_tokens": raw_cumulative_input,
        "effective_cached_units": round(effective_cached_units, 1),
        "illustrative_cached_usd": round((effective_cached_units / 1_000_000) * usd_per_1m, 4),
        "illustrative_uncached_usd": round((raw_cumulative_input / 1_000_000) * usd_per_1m, 4),
    }


def main():
    out_dir = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        suite_path = Path(tmp) / "test_suite.py"
        suite_path.write_text(SUITE_CODE, encoding="utf-8")

        p_verbose = subprocess.run(
            [sys.executable, "-m", "unittest", "-v", "test_suite"],
            cwd=tmp, capture_output=True, text=True
        )
        raw_verbose = (p_verbose.stdout or "") + (p_verbose.stderr or "")

        p_std = subprocess.run(
            [sys.executable, "-m", "unittest", "test_suite"],
            cwd=tmp, capture_output=True, text=True
        )
        raw_standard = (p_std.stdout or "") + (p_std.stderr or "")

        filtered = filter_failure_only(raw_verbose, suite_filename="test_suite.py")
        naive = naive_one_line_truncation(raw_verbose)

    variants = {
        "raw_verbose_unittest": raw_verbose,
        "standard_unittest_with_logs": raw_standard,
        "failure_only_compact_filter": filtered,
        "naive_one_line_truncation": naive,
    }

    results = {
        "benchmark_id": "004_unittest_failure_only_filter",
        "title": "Unittest Failure-Only Output Filter vs. Verbose Test Runner Bloat",
        "date_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "mode": "Automated reproducible sandbox benchmark",
        "environment": {
            "python": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
            "token_metric": "est_tokens = ceil(chars / 4); exact lines, chars, and UTF-8 bytes reported alongside",
        },
        "suite_profile": {
            "total_tests": 120,
            "passed": 114,
            "failed_assertions": 1,
            "errors": 3,
            "skipped": 2,
        },
        "strategies": {},
        "comparisons": {},
        "sample_filtered_output": filtered.strip(),
    }

    for name, text in variants.items():
        m = measure(text)
        audit = audit_info_loss(text)
        sim = simulate_debug_loop(m["est_tokens"])
        results["strategies"][name] = {
            "single_run": m,
            "info_loss_audit": audit,
            "debug_loop_12_turns": sim,
        }

    v_tok = results["strategies"]["raw_verbose_unittest"]["single_run"]["est_tokens"]
    s_tok = results["strategies"]["standard_unittest_with_logs"]["single_run"]["est_tokens"]
    f_tok = results["strategies"]["failure_only_compact_filter"]["single_run"]["est_tokens"]

    v_loop = results["strategies"]["raw_verbose_unittest"]["debug_loop_12_turns"]["effective_cached_units"]
    f_loop = results["strategies"]["failure_only_compact_filter"]["debug_loop_12_turns"]["effective_cached_units"]
    v_raw_loop = results["strategies"]["raw_verbose_unittest"]["debug_loop_12_turns"]["raw_cumulative_input_tokens"]
    f_raw_loop = results["strategies"]["failure_only_compact_filter"]["debug_loop_12_turns"]["raw_cumulative_input_tokens"]

    results["comparisons"] = {
        "single_run_reduction_vs_verbose_pct": round((1 - f_tok / v_tok) * 100, 1),
        "single_run_reduction_vs_standard_pct": round((1 - f_tok / s_tok) * 100, 1),
        "single_run_multiplier_vs_verbose": round(v_tok / f_tok, 2),
        "loop_12_turn_cached_reduction_vs_verbose_pct": round((1 - f_loop / v_loop) * 100, 1),
        "loop_12_turn_cached_multiplier_vs_verbose": round(v_loop / f_loop, 2),
        "loop_12_turn_raw_input_reduction_vs_verbose_pct": round((1 - f_raw_loop / v_raw_loop) * 100, 1),
    }

    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results["comparisons"], indent=2))
    for k, v in results["strategies"].items():
        print(f"\n=== {k} ===")
        print("Single run:", v["single_run"])
        print("Info loss:", v["info_loss_audit"])
        print("12-turn loop:", v["debug_loop_12_turns"])
    print("\n--- SAMPLE FILTERED OUTPUT ---")
    print(filtered)


if __name__ == "__main__":
    main()
