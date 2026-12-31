#!/usr/bin/env python3
"""Run the repository's reproducible benchmark scripts without third-party packages."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BENCHMARKS = {
    "001": ("001_git_diff_context", "Compact Git diff context and lockfile exclusion"),
    "002": ("002_mcp_schema_collapse", "MCP schema compaction"),
    "003": ("003_prompt_cache_prefix_traps", "Prompt-cache prefix ordering"),
    "004": ("004_unittest_failure_only_filter", "Failure-only unittest output"),
}


def _load_result(directory: Path, stdout: str, benchmark_id: str) -> dict:
    result_file = directory / "results.json"
    if result_file.exists():
        return json.loads(result_file.read_text(encoding="utf-8"))

    try:
        return json.loads(stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Benchmark {benchmark_id} did not produce valid JSON output or results.json"
        ) from error


def run_benchmark(benchmark_id: str) -> dict:
    """Run one benchmark in a temporary copy and return its JSON result."""
    if benchmark_id not in BENCHMARKS:
        raise ValueError(f"Unknown benchmark {benchmark_id!r}; choose from {', '.join(BENCHMARKS)}")

    directory_name, title = BENCHMARKS[benchmark_id]
    source_dir = ROOT / "benchmarks" / directory_name
    with tempfile.TemporaryDirectory(prefix=f"agent-token-bench-{benchmark_id}-") as temp:
        work_dir = Path(temp) / directory_name
        shutil.copytree(source_dir, work_dir)
        (work_dir / "results.json").unlink(missing_ok=True)
        script = work_dir / "bench.py"
        env = os.environ.copy()
        for key in tuple(env):
            if key.startswith("GIT_CONFIG_"):
                env.pop(key)
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "commit.gpgsign"
        env["GIT_CONFIG_VALUE_0"] = "false"
        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=work_dir,
            env=env,
            text=True,
            capture_output=True,
            check=False,
            timeout=120,
        )
        if completed.returncode:
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise RuntimeError(
                f"Benchmark {benchmark_id} failed with exit code {completed.returncode}:\n{detail}"
            )
        result = _load_result(work_dir, completed.stdout, benchmark_id)
    return {"benchmark_id": benchmark_id, "title": title, "result": result}


def _markdown_report(results: list[dict]) -> str:
    rows = [
        "| ID | Benchmark | Best measured reduction |",
        "| --- | --- | ---: |",
    ]
    for item in results:
        payload = item["result"]
        benchmark_id = item["benchmark_id"]
        if benchmark_id == "001":
            practical_results = [
                row
                for row in payload["results"]
                if row.get("has_all_code_edits") and row.get("has_guard_context")
            ]
            reduction = max(row["reduction_pct"] for row in practical_results)
        elif benchmark_id == "002":
            reduction = payload["after_collapsed_compact"]["char_reduction_pct"]
        elif benchmark_id == "003":
            reduction = payload["comparison"]["stable_vs_broken_cost_reduction_pct"]
        else:
            reduction = payload["comparisons"]["single_run_reduction_vs_verbose_pct"]
        rows.append(f"| {benchmark_id} | {item['title']} | {reduction:.1f}% |")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--list", action="store_true", help="list available benchmark IDs")
    selection.add_argument("--all", action="store_true", help="run all benchmarks (the default)")
    selection.add_argument("--benchmark", metavar="ID", help="run one benchmark (001 through 004)")
    parser.add_argument(
        "--format", choices=("json", "markdown"), default="json", help="report format"
    )
    args = parser.parse_args(argv)

    if args.list:
        for benchmark_id, (_, title) in BENCHMARKS.items():
            print(f"{benchmark_id}  {title}")
        return 0

    benchmark_ids = [args.benchmark] if args.benchmark else list(BENCHMARKS)
    try:
        results = [run_benchmark(benchmark_id) for benchmark_id in benchmark_ids]
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if args.format == "markdown":
        print(_markdown_report(results))
    elif len(results) == 1:
        print(json.dumps(results[0]["result"], indent=2))
    else:
        print(json.dumps([item["result"] for item in results], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
