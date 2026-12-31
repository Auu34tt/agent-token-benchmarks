#!/usr/bin/env python3
"""Zero-dependency CLI runner for Agent Token Benchmarks.

Usage:
  python3 run_bench.py --list
  python3 run_bench.py --all
  python3 run_bench.py --only 004
  python3 run_bench.py --all --format markdown
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BENCH_DIR = ROOT / "benchmarks"


def discover_benchmarks() -> list[Path]:
    if not BENCH_DIR.exists():
        return []
    return sorted(BENCH_DIR.glob("*/bench.py"))


def run_one(script: Path) -> dict:
    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(script.parent),
        capture_output=True,
        text=True,
    )
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    results_file = script.parent / "results.json"
    has_results = results_file.exists()
    valid_json = False
    if has_results:
        try:
            json.loads(results_file.read_text(encoding="utf-8"))
            valid_json = True
        except Exception:
            valid_json = False
    return {
        "name": script.parent.name,
        "script": str(script.relative_to(ROOT)),
        "returncode": proc.returncode,
        "elapsed_ms": elapsed_ms,
        "results_json_valid": valid_json,
        "stderr": proc.stderr.strip()[:400] if proc.returncode != 0 else "",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run reproducible AI coding agent token benchmarks.")
    parser.add_argument("--list", action="store_true", help="List available benchmarks and exit.")
    parser.add_argument("--all", action="store_true", help="Run all discovered benchmarks.")
    parser.add_argument("--only", type=str, default="", help="Run benchmarks whose folder contains this substring (e.g. 003).")
    parser.add_argument("--format", choices=["text", "markdown", "json"], default="text", help="Output format.")
    args = parser.parse_args()

    scripts = discover_benchmarks()
    if args.only:
        scripts = [s for s in scripts if args.only in s.parent.name]

    if args.list or (not args.all and not args.only):
        for s in scripts:
            print(f"- {s.parent.name} ({s.relative_to(ROOT)})")
        return 0

    if not scripts:
        print("No matching benchmarks found.", file=sys.stderr)
        return 1

    rows = [run_one(s) for s in scripts]
    failed = [r for r in rows if r["returncode"] != 0 or not r["results_json_valid"]]

    if args.format == "json":
        print(json.dumps(rows, indent=2))
    elif args.format == "markdown":
        print("| Benchmark | Status | Runtime (ms) | `results.json` |")
        print("| :--- | :--- | ---: | :--- |")
        for r in rows:
            status = "PASS" if r["returncode"] == 0 else f"FAIL ({r['returncode']})"
            rj = "Valid" if r["results_json_valid"] else "Missing/Invalid"
            print(f"| `{r['name']}` | {status} | {r['elapsed_ms']} | {rj} |")
    else:
        for r in rows:
            status = "PASS" if r["returncode"] == 0 else f"FAIL ({r['returncode']})"
            print(f"[{status}] {r['name']} ({r['elapsed_ms']} ms) results.json={'ok' if r['results_json_valid'] else 'bad'}")
            if r["stderr"]:
                print(f"  stderr: {r['stderr']}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
