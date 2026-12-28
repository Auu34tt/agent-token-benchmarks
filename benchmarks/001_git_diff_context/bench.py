#!/usr/bin/env python3
"""
Benchmark 001: git diff context & lockfile exclusion for AI coding agents.
Zero external dependencies (Python 3.11+ stdlib + git).
Measures exact lines, UTF-8 chars, estimated tokens (ceil(chars/4)), and info-loss checks.
"""
import json
import math
import os
import platform
import subprocess
import tempfile


def run_bench():
    git_ver = subprocess.check_output(["git", "--version"], text=True).strip()
    env_info = {
        "git": git_ver,
        "python": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "token_metric": "est_tokens = ceil(chars / 4) (heuristic; exact chars/lines reported alongside)",
    }

    with tempfile.TemporaryDirectory() as tmp:
        def run(cmd):
            return subprocess.check_output(cmd, cwd=tmp, text=True)

        run(["git", "init", "-q"])
        run(["git", "config", "user.email", "bench@example.com"])
        run(["git", "config", "user.name", "Bench"])

        for i in range(1, 13):
            lines = [
                f"# Module service_{i}.py\n",
                "import logging\n",
                "from typing import Dict, Any\n\n",
            ]
            for fn in range(1, 7):
                lines.append(
                    f"def process_task_{i}_{fn}(payload: Dict[str, Any], timeout: int = 30) -> Dict[str, Any]:\n"
                )
                lines.append("    if not payload or 'id' not in payload:\n")
                lines.append("        raise ValueError('missing id in payload')\n")
                lines.append("    retries = payload.get('retries', 3)\n")
                lines.append("    status = 'pending'\n")
                lines.append("    if retries > 0:\n")
                lines.append("        status = 'ready'\n")
                lines.append(
                    "    return {'id': payload['id'], 'status': status, 'timeout': timeout}\n\n"
                )
            with open(os.path.join(tmp, f"service_{i}.py"), "w") as f:
                f.writelines(lines)

        lock_before = (
            json.dumps(
                {
                    f"pkg-{k}": {"version": f"1.{k}.0", "integrity": "sha512-" + "a" * 64}
                    for k in range(40)
                },
                indent=2,
            )
            + "\n"
        )
        with open(os.path.join(tmp, "package-lock.json"), "w") as f:
            f.write(lock_before)

        run(["git", "add", "."])
        run(["git", "commit", "-q", "-m", "initial commit"])

        for i in range(1, 9):
            path = os.path.join(tmp, f"service_{i}.py")
            txt = open(path).read()
            txt = txt.replace("timeout: int = 30", "timeout: int = 15", 1)
            txt = txt.replace("status = 'ready'", "status = 'queued'", 1)
            with open(path, "w") as f:
                f.write(txt)

        lock_after = (
            json.dumps(
                {
                    f"pkg-{k}": {
                        "version": f"1.{k}.1" if k < 15 else f"1.{k}.0",
                        "integrity": "sha512-" + ("b" if k < 15 else "a") * 64,
                    }
                    for k in range(40)
                },
                indent=2,
            )
            + "\n"
        )
        with open(os.path.join(tmp, "package-lock.json"), "w") as f:
            f.write(lock_after)

        variants = [
            ("git diff (default -U3)", ["git", "diff"]),
            ("git diff -U1", ["git", "diff", "-U1"]),
            ("git diff -U0", ["git", "diff", "-U0"]),
            ("git diff -- . ':!package-lock.json'", ["git", "diff", "--", ".", ":!package-lock.json"]),
            ("git diff -U1 -- . ':!package-lock.json'", ["git", "diff", "-U1", "--", ".", ":!package-lock.json"]),
            ("git diff --stat", ["git", "diff", "--stat"]),
        ]

        results = []
        base_chars = None
        for label, cmd in variants:
            out = run(cmd)
            chars = len(out)
            if base_chars is None:
                base_chars = chars
            results.append(
                {
                    "label": label,
                    "cmd": " ".join(cmd),
                    "lines": out.count("\n"),
                    "chars": chars,
                    "est_tokens": math.ceil(chars / 4),
                    "reduction_pct": round((1 - chars / base_chars) * 100, 1),
                    "has_all_code_edits": ("timeout: int = 15" in out) and ("status = 'queued'" in out),
                    "has_guard_context": ("if retries > 0:" in out),
                }
            )

    print(json.dumps({"environment": env_info, "results": results}, indent=2))


if __name__ == "__main__":
    run_bench()
