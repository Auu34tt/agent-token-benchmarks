#!/usr/bin/env python3
"""
agent_rule_lint.py — Zero-dependency static linter & token-budget auditor for
AGENTS.md, CLAUDE.md, GEMINI.md, MEMORY.md, .claude/rules/*.md, and .agents/rules/*.md.

Python 3.11+ standard library only. Drop directly into CI or pre-commit hooks.
License: MIT | https://github.com/Auu34tt/agent-token-benchmarks
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DEFAULT_MAX_BYTES = 24_000   # Google Antigravity hard per-file cutoff
DEFAULT_MAX_LINES = 200      # Claude Code adherence target
DEFAULT_MAX_WORDS = 28       # Per-instruction verbosity ceiling

TARGET_FILENAMES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", "MEMORY.md"}
TARGET_RULE_DIRS = (Path(".claude/rules"), Path(".agents/rules"))

VOLATILE_PATTERNS = [
    re.compile(r"(?i)\b(last\s+updated|updated\s+at|generated\s+on)\s*[:=]\s*\d{4}-\d{2}-\d{2}"),
    re.compile(r"(?i)\b(commit|git\s+sha|revision)\s*[:=]\s*[0-9a-f]{7,40}\b"),
    re.compile(r"(?i)\bbuild\s*#\d+\b"),
    re.compile(r"(?i)\bsession\s*id\s*[:=]\s*\S+"),
]
EAGER_IMPORT_RE = re.compile(r"(?m)^\s*@([A-Za-z0-9_./-]+\.md)\s*$")
TREE_CHAR_RE = re.compile(r"(├──|└──|│\s+├|│\s+└)")
DEP_LINE_RE = re.compile(r"^\s*[-*]\s*`?[a-z0-9@/_-]+`?\s*:\s*\^?~?\d+\.\d+")

CONFLICT_PAIRS: List[Tuple[str, Tuple[str, ...], Tuple[str, ...]]] = [
    ("Package manager conflict", ("run npm", "use npm install"), ("never run npm", "never use npm")),
    ("DB mocking conflict", ("always mock database", "always mock db"), ("never mock database", "never mock db")),
    ("Commit policy conflict", ("always auto-commit", "always commit automatically"), ("never auto-commit", "never commit without")),
]


@dataclass
class Finding:
    code: str
    severity: str  # ERROR | WARN | INFO
    line: int
    message: str


@dataclass
class FileAudit:
    path: str
    utf8_bytes: int
    effective_bytes: int
    lines: int
    est_tokens: int
    eager_import_bytes: int
    eager_import_tokens: int
    total_startup_tokens: int
    truncated_bytes_at_cap: int
    findings: List[Finding]


def strip_html_comments(text: str) -> str:
    """Claude Code strips block-level HTML comments before model ingestion."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def estimate_tokens(text: str) -> int:
    """Conservative BPE-like proxy: max(ceil(utf8_bytes / 4), ceil(words * 1.33))."""
    b = len(text.encode("utf-8"))
    w = len(re.findall(r"\S+", text))
    return max(math.ceil(b / 4), math.ceil(w * 1.33)) if text.strip() else 0


def audit_file(
    file_path: Path,
    repo_root: Path,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_lines: int = DEFAULT_MAX_LINES,
    max_words: int = DEFAULT_MAX_WORDS,
) -> FileAudit:
    raw_text = file_path.read_text(encoding="utf-8", errors="replace")
    raw_bytes = len(raw_text.encode("utf-8"))
    effective_text = strip_html_comments(raw_text)
    effective_bytes = len(effective_text.encode("utf-8"))
    lines_list = raw_text.splitlines()
    line_count = len(lines_list)
    est_tokens = estimate_tokens(effective_text)

    findings: List[Finding] = []

    # 1. Volatile cache-busters
    for idx, line in enumerate(lines_list, 1):
        for pat in VOLATILE_PATTERNS:
            if pat.search(line):
                findings.append(Finding(
                    code="VOLATILE_HEADER",
                    severity="ERROR",
                    line=idx,
                    message=f"Volatile metadata busts 0.05x prompt cache every turn: {line.strip()[:64]}",
                ))
                break

    # 2. Eager @imports
    eager_bytes = 0
    eager_tokens = 0
    for idx, line in enumerate(lines_list, 1):
        m = EAGER_IMPORT_RE.match(line)
        if not m:
            continue
        rel = m.group(1)
        resolved = (file_path.parent / rel) if (file_path.parent / rel).exists() else (repo_root / rel)
        if resolved.exists() and resolved.is_file():
            imp_text = resolved.read_text(encoding="utf-8", errors="replace")
            ib = len(imp_text.encode("utf-8"))
            it = estimate_tokens(imp_text)
            eager_bytes += ib
            eager_tokens += it
            findings.append(Finding(
                code="EAGER_IMPORT",
                severity="WARN",
                line=idx,
                message=f"Eager @{rel} loads at startup (+{ib:,} B / ~{it:,} tok); use path-scoped rules instead.",
            ))
        else:
            findings.append(Finding(
                code="EAGER_IMPORT",
                severity="WARN",
                line=idx,
                message=f"Eager @{rel} loads at startup (target file not found locally).",
            ))

    # 3. Antigravity 24,000-byte truncation cap
    truncated_bytes = max(0, effective_bytes - max_bytes)
    if effective_bytes > max_bytes:
        findings.append(Finding(
            code="ANTIGRAVITY_24KB_CAP",
            severity="ERROR",
            line=line_count,
            message=f"Exceeds {max_bytes:,}-byte cap by +{truncated_bytes:,} B; tail rules silently truncated.",
        ))

    # 4. Claude Code 200-line adherence ceiling
    if line_count > max_lines:
        findings.append(Finding(
            code="CLAUDE_200_LINE_CAP",
            severity="WARN",
            line=line_count,
            message=f"Exceeds {max_lines}-line adherence target ({line_count} lines); split domain rules into .claude/rules/.",
        ))

    # 5. Derivable repo tree or dependency list dumps
    tree_lines = sum(1 for l in lines_list if TREE_CHAR_RE.search(l))
    if tree_lines >= 10:
        findings.append(Finding(
            code="DERIVABLE_DUMP",
            severity="WARN",
            line=1,
            message=f"Static directory tree dump ({tree_lines} lines) wastes prefix tokens; agents can run ls/find.",
        ))
    dep_lines = sum(1 for l in lines_list if DEP_LINE_RE.match(l))
    if dep_lines >= 8:
        findings.append(Finding(
            code="DERIVABLE_DUMP",
            severity="WARN",
            line=1,
            message=f"Static dependency list ({dep_lines} packages) duplicates package.json/pyproject.toml.",
        ))

    # 6. Verbose instruction lines (>28 words)
    in_fence = False
    verbose_hits = 0
    for idx, line in enumerate(lines_list, 1):
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not s or s.startswith("#") or s.startswith("<!--"):
            continue
        words = re.findall(r"\S+", s)
        if len(words) > max_words:
            verbose_hits += 1
            if verbose_hits <= 5:
                findings.append(Finding(
                    code="VERBOSE_RULE",
                    severity="INFO",
                    line=idx,
                    message=f"Rule line has {len(words)} words (target <= {max_words}); tighten to crisp imperative.",
                ))
    if verbose_hits > 5:
        findings.append(Finding(
            code="VERBOSE_RULE",
            severity="INFO",
            line=1,
            message=f"...plus {verbose_hits - 5} more verbose lines (> {max_words} words).",
        ))

    # 7. Conflicting directives
    lower = effective_text.lower()
    for label, pos_terms, neg_terms in CONFLICT_PAIRS:
        if any(p in lower for p in pos_terms) and any(n in lower for n in neg_terms):
            findings.append(Finding(
                code="CONFLICTING_DIRECTIVE",
                severity="ERROR",
                line=1,
                message=f"{label}: contradictory instructions detected in the same file.",
            ))

    rel_display = str(file_path.relative_to(repo_root)) if file_path.is_relative_to(repo_root) else str(file_path)
    return FileAudit(
        path=rel_display,
        utf8_bytes=raw_bytes,
        effective_bytes=effective_bytes,
        lines=line_count,
        est_tokens=est_tokens,
        eager_import_bytes=eager_bytes,
        eager_import_tokens=eager_tokens,
        total_startup_tokens=est_tokens + eager_tokens,
        truncated_bytes_at_cap=truncated_bytes,
        findings=findings,
    )


def discover_targets(target: Path) -> Tuple[Path, List[Path]]:
    if target.is_file():
        return target.parent, [target]
    root = target.resolve()
    found: List[Path] = []
    for name in sorted(TARGET_FILENAMES):
        p = root / name
        if p.is_file():
            found.append(p)
    for rel_dir in TARGET_RULE_DIRS:
        d = root / rel_dir
        if d.is_dir():
            found.extend(sorted(d.glob("*.md")))
    return root, found


def render_text(audits: List[FileAudit]) -> str:
    out: List[str] = []
    total_tok = sum(a.total_startup_tokens for a in audits)
    total_err = sum(1 for a in audits for f in a.findings if f.severity == "ERROR")
    total_warn = sum(1 for a in audits for f in a.findings if f.severity == "WARN")
    total_info = sum(1 for a in audits for f in a.findings if f.severity == "INFO")

    for a in audits:
        status = "PASS" if not any(f.severity == "ERROR" for f in a.findings) else "FAIL"
        out.append(
            f"[{status}] {a.path} | {a.effective_bytes:,} B ({a.lines} lines) | "
            f"~{a.total_startup_tokens:,} startup tok"
            + (f" (+{a.eager_import_tokens:,} eager @import)" if a.eager_import_tokens else "")
        )
        for f in a.findings:
            out.append(f"  - {f.severity:<5} L{f.line:<4} {f.code}: {f.message}")
    out.append(
        f"\nSummary: {len(audits)} file(s) | ~{total_tok:,} total tokens | "
        f"{total_err} ERROR, {total_warn} WARN, {total_info} INFO"
    )
    return "\n".join(out)


def render_markdown(audits: List[FileAudit]) -> str:
    lines = [
        "| File | Effective Bytes | Lines | Startup Est. Tokens | Errors | Warnings | Truncated (>Cap) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for a in audits:
        errs = sum(1 for f in a.findings if f.severity == "ERROR")
        warns = sum(1 for f in a.findings if f.severity == "WARN")
        trunc = f"+{a.truncated_bytes_at_cap:,} B" if a.truncated_bytes_at_cap else "0 B"
        lines.append(
            f"| `{a.path}` | `{a.effective_bytes:,}` | `{a.lines}` | `~{a.total_startup_tokens:,}` | `{errs}` | `{warns}` | `{trunc}` |"
        )
    return "\n".join(lines)


def run_self_test() -> int:
    """Built-in deterministic verification on bloated vs. clean fixture repos."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "docs").mkdir()
        (root / "docs/style.md").write_text("Style rule.\n" * 120, encoding="utf-8")

        bloated = (
            "# Instructions\n"
            "Last updated: 2027-01-01\n"
            "Commit: 9f3c2a1b\n"
            "@docs/style.md\n"
            "Always run npm test before pushing, and never run npm in this repo.\n"
            + ("├── packages/app/file.ts\n" * 15)
            + ("- Long verbose architecture paragraph " + "detail " * 32 + "\n") * 200
        )
        (root / "AGENTS.md").write_text(bloated, encoding="utf-8")
        (root / ".claude/rules").mkdir(parents=True)
        (root / ".claude/rules/billing.md").write_text(
            "---\npaths: [\"src/billing/**\"]\n---\n- Require Idempotency-Key header.\n",
            encoding="utf-8",
        )

        _, targets = discover_targets(root)
        audits = [audit_file(p, root) for p in targets]
        agents_audit = next(a for a in audits if a.path == "AGENTS.md")
        billing_audit = next(a for a in audits if a.path.endswith("billing.md"))
        codes = {f.code for f in agents_audit.findings}

        expected = {
            "VOLATILE_HEADER",
            "EAGER_IMPORT",
            "ANTIGRAVITY_24KB_CAP",
            "CLAUDE_200_LINE_CAP",
            "DERIVABLE_DUMP",
            "VERBOSE_RULE",
            "CONFLICTING_DIRECTIVE",
        }
        assert expected.issubset(codes), f"Missing codes: {expected - codes}"
        assert len(billing_audit.findings) == 0, f"Unexpected findings on clean rule: {billing_audit.findings}"
        print(f"SELF-TEST PASSED: detected all 7/7 smell codes on bloated AGENTS.md ({agents_audit.effective_bytes:,} B, ~{agents_audit.total_startup_tokens:,} tok) and 0/7 on clean scoped rule ({billing_audit.effective_bytes:,} B, ~{billing_audit.total_startup_tokens:,} tok).")
        return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent_rule_lint.py",
        description="Static linter & token-budget auditor for AGENTS.md / CLAUDE.md / GEMINI.md.",
    )
    parser.add_argument("target", nargs="?", default=".", help="Repo directory or single .md file (default: .)")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="Output format")
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="Per-file byte cap (default: 24000)")
    parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES, help="Line ceiling (default: 200)")
    parser.add_argument("--max-words", type=int, default=DEFAULT_MAX_WORDS, help="Max words per rule line (default: 28)")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on any WARN or ERROR (for CI)")
    parser.add_argument("--self-test", action="store_true", help="Run built-in deterministic test suite")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    repo_root, targets = discover_targets(Path(args.target))
    if not targets:
        print(f"No AGENTS.md / CLAUDE.md / GEMINI.md / scoped rule files found under {args.target}", file=sys.stderr)
        return 0

    audits = [
        audit_file(p, repo_root, max_bytes=args.max_bytes, max_lines=args.max_lines, max_words=args.max_words)
        for p in targets
    ]

    if args.format == "json":
        print(json.dumps([asdict(a) for a in audits], indent=2))
    elif args.format == "markdown":
        print(render_markdown(audits))
    else:
        print(render_text(audits))

    has_error = any(f.severity == "ERROR" for a in audits for f in a.findings)
    has_warn = any(f.severity == "WARN" for a in audits for f in a.findings)
    if has_error or (args.strict and has_warn):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
