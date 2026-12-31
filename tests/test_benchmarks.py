import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from run_bench import BENCHMARKS, run_benchmark  # noqa: E402


def has_numeric_metric(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, dict):
        return any(has_numeric_metric(item) for item in value.values())
    if isinstance(value, list):
        return any(has_numeric_metric(item) for item in value)
    return False


class BenchmarkSmokeTests(unittest.TestCase):
    def test_every_benchmark_runs_and_returns_metrics(self):
        for benchmark_id in BENCHMARKS:
            with self.subTest(benchmark=benchmark_id):
                output = run_benchmark(benchmark_id)
                serialized = json.dumps(output["result"])
                parsed = json.loads(serialized)
                self.assertTrue(parsed)
                self.assertTrue(has_numeric_metric(parsed))
                if benchmark_id == "001":
                    self.assertTrue(parsed["results"])
                elif benchmark_id == "002":
                    self.assertGreater(parsed["after_collapsed_compact"]["char_reduction_pct"], 0)
                elif benchmark_id == "003":
                    self.assertIn("comparison", parsed)
                else:
                    self.assertIn("comparisons", parsed)

    def test_cli_lists_benchmarks(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "run_bench.py"), "--list"],
            text=True,
            capture_output=True,
            check=True,
        )
        for benchmark_id in BENCHMARKS:
            self.assertIn(benchmark_id, completed.stdout)

    def test_cli_markdown_report(self):
        completed = subprocess.run(
            [
                sys.executable,
                str(ROOT / "run_bench.py"),
                "--benchmark",
                "002",
                "--format",
                "markdown",
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("| ID | Benchmark | Best measured reduction |", completed.stdout)
        self.assertIn("| 002 |", completed.stdout)

    def test_git_diff_report_excludes_lossy_stat_only_cut(self):
        completed = subprocess.run(
            [
                sys.executable,
                str(ROOT / "run_bench.py"),
                "--benchmark",
                "001",
                "--format",
                "markdown",
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("50.4%", completed.stdout)
        self.assertNotIn("96.3%", completed.stdout)


if __name__ == "__main__":
    unittest.main()
