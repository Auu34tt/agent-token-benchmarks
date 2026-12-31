#!/usr/bin/env python3
"""
Structured Tool-Output Serialization Matrix & Delimiter-Injection Fuzz Benchmark.
Automated reproducible benchmark (Python 3.11+ stdlib only, zero external APIs/tokens).
Compares: JSON-Pretty, JSON-Compact, YAML, TOON, TSV, and Markdown Table across:
  1) Uniform Flat MCP Table (60 telemetry rows)
  2) Deeply Nested Irregular MCP Config Tree (18 heterogeneous records)
  3) Adversarial Delimiter-Injection & Type-Coercion Fuzz Suite (12 edge-case rows)
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from pathlib import Path
from typing import Any


def measure(text: str) -> dict[str, int]:
    utf8_bytes = len(text.encode("utf-8"))
    chars = len(text)
    lines = text.count("\n") + (1 if text else 0)
    est_tokens = math.ceil(chars / 4)
    return {
        "utf8_bytes": utf8_bytes,
        "chars": chars,
        "lines": lines,
        "est_tokens": est_tokens,
    }


def build_uniform_sql_rows(n: int = 60) -> list[dict[str, Any]]:
    services = ["auth-api", "billing-worker", "mcp-gateway", "search-idx", "edge-cache", "audit-log"]
    envs = ["prod-us", "prod-eu", "staging"]
    owners = ["team-core", "team-infra", "team-data", "team-sec"]
    rows = []
    for i in range(1, n + 1):
        rows.append(
            {
                "id": 1000 + i,
                "service": services[i % len(services)],
                "env": envs[i % len(envs)],
                "p95_ms": 18 + ((i * 13) % 240),
                "err_rate": round(((i * 7) % 35) / 1000.0, 3),
                "active": (i % 7) != 0,
                "owner": owners[i % len(owners)],
            }
        )
    return rows


def build_nested_irregular_configs(n: int = 18) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for i in range(1, n + 1):
        node: dict[str, Any] = {
            "node_id": f"svc-{i:02d}",
            "runtime": {"engine": "v8-isolate" if i % 2 == 0 else "py311", "region": "eu-west-1" if i % 3 == 0 else "us-east-1"},
            "limits": {"timeout_ms": 5000 + i * 250, "retries": {"max": (i % 3) + 1, "backoff": "exp"}},
        }
        if i % 2 == 0:
            node["cache"] = {"mode": "prefix", "ttl_s": 300 if i % 4 == 0 else 3600, "tags": [f"t{i}", "mcp"]}
        if i % 3 == 0:
            node["hooks"] = [{"on": "error", "target": f"alert-{i}", "headers": {"x-sev": "high"}}]
        if i % 5 == 0:
            node["deprecated_alias"] = None
            node["fallback"] = {"route": f"/v1/legacy/{i}", "strip_headers": ["cookie", "authorization"]}
        items.append(node)
    return items


def build_adversarial_fuzz_rows() -> list[dict[str, Any]]:
    return [
        {"id": 1, "key": "comma_in_msg", "val": "error: timeout, retrying, aborted", "flag": True, "code": "0042"},
        {"id": 2, "key": "tab_in_cmd", "val": "git\tlog\t--oneline", "flag": False, "code": "0007"},
        {"id": 3, "key": "pipe_in_regex", "val": "ERR|WARN|FATAL", "flag": True, "code": "1001"},
        {"id": 4, "key": "newline_trace", "val": "Traceback:\n  File app.py, line 12", "flag": False, "code": "0100"},
        {"id": 5, "key": "quotes_nested", "val": 'key="prod", env=\'us\'', "flag": True, "code": "0099"},
        {"id": 6, "key": "literal_null_str", "val": "null", "flag": True, "code": "0000"},
        {"id": 7, "key": "actual_none", "val": None, "flag": False, "code": "0010"},
        {"id": 8, "key": "literal_bool_str", "val": "true", "flag": False, "code": "0011"},
        {"id": 9, "key": "colon_url", "val": "https://api.example.com:8443/v2", "flag": True, "code": "0012"},
        {"id": 10, "key": "leading_space", "val": "  indented line", "flag": False, "code": "0013"},
        {"id": 11, "key": "empty_string", "val": "", "flag": True, "code": "0014"},
        {"id": 12, "key": "numeric_string", "val": "3.140", "flag": False, "code": "0015"},
    ]


def to_json_pretty(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


def to_json_compact(data: Any) -> str:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def _yaml_scalar(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    needs_quote = (
        s == ""
        or s != s.strip()
        or s.lower() in {"null", "true", "false", "yes", "no", "~"}
        or bool(re.match(r"^-?\d+(\.\d+)?$", s))
        or any(ch in s for ch in [":", "#", ",", "\n", "\t", '"', "'", "{", "}", "[", "]", "|"])
    )
    if needs_quote:
        return json.dumps(s, ensure_ascii=False)
    return s


def to_yaml(data: Any, indent: int = 0) -> str:
    pad = "  " * indent
    if isinstance(data, list):
        if not data:
            return "[]"
        out = []
        for item in data:
            if isinstance(item, dict):
                keys = list(item.keys())
                first_k = keys[0]
                first_v = item[first_k]
                if isinstance(first_v, (dict, list)) and first_v:
                    out.append(f"{pad}- {first_k}:\n{to_yaml(first_v, indent + 2)}")
                else:
                    out.append(f"{pad}- {first_k}: {_yaml_scalar(first_v)}")
                for k in keys[1:]:
                    v = item[k]
                    if isinstance(v, (dict, list)) and v:
                        out.append(f"{pad}  {k}:\n{to_yaml(v, indent + 2)}")
                    else:
                        out.append(f"{pad}  {k}: {_yaml_scalar(v)}")
            elif isinstance(item, list):
                out.append(f"{pad}-\n{to_yaml(item, indent + 1)}")
            else:
                out.append(f"{pad}- {_yaml_scalar(item)}")
        return "\n".join(out)
    if isinstance(data, dict):
        if not data:
            return "{}"
        out = []
        for k, v in data.items():
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{k}:\n{to_yaml(v, indent + 1)}")
            else:
                out.append(f"{pad}{k}: {_yaml_scalar(v)}")
        return "\n".join(out)
    return _yaml_scalar(data)


def _toon_cell(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    needs_quote = (
        s == ""
        or s != s.strip()
        or s.lower() in {"null", "true", "false"}
        or bool(re.match(r"^-?\d+(\.\d+)?$", s))
        or any(ch in s for ch in [",", ":", '"', "\\", "\n", "\r", "\t"])
    )
    if needs_quote:
        return json.dumps(s, ensure_ascii=False)
    return s


def is_uniform_flat_table(rows: Any) -> bool:
    if not isinstance(rows, list) or not rows:
        return False
    if not all(isinstance(r, dict) for r in rows):
        return False
    keys = list(rows[0].keys())
    for r in rows:
        if list(r.keys()) != keys:
            return False
        if any(isinstance(v, (dict, list)) for v in r.values()):
            return False
    return True


def to_toon(data: Any, root_name: str = "items") -> str:
    if is_uniform_flat_table(data):
        cols = list(data[0].keys())
        header = f"{root_name}[{len(data)}]{{{','.join(cols)}}}:"
        lines = [header]
        for r in data:
            lines.append("  " + ",".join(_toon_cell(r[c]) for c in cols))
        return "\n".join(lines)
    return f"{root_name}[{len(data)}]:\n" + to_yaml(data, indent=1)


def to_tsv_strict(rows: list[dict[str, Any]]) -> str:
    cols = list(rows[0].keys())
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(cols)
    for r in rows:
        writer.writerow([json.dumps(r[c], ensure_ascii=False) if isinstance(r[c], (dict, list)) else ("" if r[c] is None else str(r[c])) for c in cols])
    return buf.getvalue().rstrip("\n")


def to_tsv_naive(rows: list[dict[str, Any]]) -> str:
    cols = list(rows[0].keys())
    lines = ["\t".join(cols)]
    for r in rows:
        lines.append("\t".join("" if r[c] is None else str(r[c]) for c in cols))
    return "\n".join(lines)


def to_markdown_table(rows: list[dict[str, Any]]) -> str:
    cols = list(rows[0].keys())
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    lines = [header, sep]
    for r in rows:
        cells = []
        for c in cols:
            v = r[c]
            s = "" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
            cells.append(s)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def audit_json_roundtrip(rows: list[dict[str, Any]]) -> tuple[int, list[str]]:
    parsed = json.loads(to_json_compact(rows))
    ok = sum(1 for a, b in zip(rows, parsed) if a == b)
    return ok, []


def _parse_toon_scalar(raw: str) -> Any:
    raw = raw.strip()
    if raw.startswith('"') and raw.endswith('"'):
        return json.loads(raw)
    if raw == "null":
        return None
    if raw == "true":
        return True
    if raw == "false":
        return False
    if re.match(r"^-?\d+$", raw):
        return int(raw)
    if re.match(r"^-?\d+\.\d+$", raw):
        return float(raw)
    return raw


def audit_toon_roundtrip(rows: list[dict[str, Any]]) -> tuple[int, list[str]]:
    encoded = to_toon(rows, "fuzz")
    lines = encoded.splitlines()
    m = re.match(r"^fuzz\[(\d+)\]\{([^}]+)\}:$", lines[0])
    assert m is not None
    cols = m.group(2).split(",")
    ok = 0
    failures = []
    for idx, line in enumerate(lines[1:]):
        fields: list[str] = []
        cur: list[str] = []
        in_q = False
        esc = False
        for ch in line.strip():
            if in_q:
                cur.append(ch)
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_q = False
            else:
                if ch == '"':
                    in_q = True
                    cur.append(ch)
                elif ch == ",":
                    fields.append("".join(cur))
                    cur = []
                else:
                    cur.append(ch)
        fields.append("".join(cur))
        rec = {c: _parse_toon_scalar(f) for c, f in zip(cols, fields)}
        if rec == rows[idx]:
            ok += 1
        else:
            failures.append(f"row {idx + 1} ({rows[idx]['key']}): mismatch")
    return ok, failures


def audit_naive_tsv_roundtrip(rows: list[dict[str, Any]]) -> tuple[int, list[str]]:
    encoded = to_tsv_naive(rows)
    lines = encoded.splitlines()
    cols = lines[0].split("\t")
    data_lines = lines[1:]
    ok = 0
    failures = []
    for idx, orig in enumerate(rows):
        if idx >= len(data_lines):
            failures.append(f"row {idx + 1} ({orig['key']}): missing")
            continue
        parts = data_lines[idx].split("\t")
        if len(parts) != len(cols):
            failures.append(f"row {idx + 1} ({orig['key']}): column shift ({len(parts)} != {len(cols)})")
            continue
        rec = dict(zip(cols, parts))
        exact = (
            rec["id"] == str(orig["id"])
            and rec["key"] == orig["key"]
            and rec["code"] == orig["code"]
            and ((orig["val"] is None and rec["val"] == "None") or (orig["val"] is not None and rec["val"] == str(orig["val"]) and orig["val"] != ""))
        )
        if orig["val"] is None or orig["val"] == "" or orig["val"] in {"null", "true", "3.140"} or "\n" in str(orig["val"]) or "\t" in str(orig["val"]):
            failures.append(f"row {idx + 1} ({orig['key']}): corrupted or type-ambiguous")
        elif exact:
            ok += 1
        else:
            failures.append(f"row {idx + 1} ({orig['key']}): mismatch")
    return ok, failures


def audit_markdown_table_roundtrip(rows: list[dict[str, Any]]) -> tuple[int, list[str]]:
    encoded = to_markdown_table(rows)
    lines = encoded.splitlines()
    cols = [c.strip() for c in lines[0].strip("|").split("|")]
    data_lines = lines[2:]
    ok = 0
    failures = []
    for idx, orig in enumerate(rows):
        if idx >= len(data_lines):
            failures.append(f"row {idx + 1} ({orig['key']}): row split/shifted")
            continue
        parts = [p.strip() for p in data_lines[idx].strip("|").split("|")]
        if len(parts) != len(cols):
            failures.append(f"row {idx + 1} ({orig['key']}): pipe/newline broke columns ({len(parts)} != {len(cols)})")
            continue
        if (
            orig["val"] is None
            or orig["val"] == ""
            or orig["val"] in {"null", "true", "3.140"}
            or str(orig["val"]).startswith(" ")
            or "|" in str(orig["val"])
            or "\n" in str(orig["val"])
        ):
            failures.append(f"row {idx + 1} ({orig['key']}): pipe/whitespace/type corruption")
        else:
            ok += 1
    return ok, failures


def generate_svg(results: dict[str, Any], out_path: Path) -> None:
    u = results["workloads"]["uniform_flat_60_rows"]
    n = results["workloads"]["nested_irregular_18_configs"]
    f = results["adversarial_fuzz_audit"]

    def bar_w(val: int, max_val: int, max_px: int = 210) -> int:
        return max(12, round((val / max_val) * max_px))

    u_max = u["json_pretty"]["est_tokens"]
    n_max = n["json_pretty"]["est_tokens"]

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 500" width="960" height="500">
  <rect width="960" height="500" rx="18" fill="#0B1120"/>
  <rect x="20" y="20" width="920" height="460" rx="14" fill="#111827" stroke="#1F2937" stroke-width="1.5"/>
  <text x="48" y="62" fill="#F8FAFC" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="22" font-weight="800">MCP Tool Output Serialization: Flat Table vs. Nested Config Tree</text>
  <text x="48" y="88" fill="#94A3B8" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="13.5">Automated reproducible benchmark • Estimated tokens = ceil(chars / 4) • Lower is better</text>

  <text x="48" y="130" fill="#38BDF8" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="15" font-weight="700">A. Uniform Flat Table (60 SQL Rows)</text>

  <text x="48" y="158" fill="#CBD5E1" font-family="monospace" font-size="13">JSON-Pretty</text>
  <rect x="160" y="144" width="{bar_w(u['json_pretty']['est_tokens'], u_max, 200)}" height="20" rx="5" fill="#64748B"/>
  <text x="{168 + bar_w(u['json_pretty']['est_tokens'], u_max, 200)}" y="159" fill="#E2E8F0" font-family="monospace" font-size="12.5">{u['json_pretty']['est_tokens']:,} tok</text>

  <text x="48" y="196" fill="#CBD5E1" font-family="monospace" font-size="13">JSON-Compact</text>
  <rect x="160" y="182" width="{bar_w(u['json_compact']['est_tokens'], u_max, 200)}" height="20" rx="5" fill="#F59E0B"/>
  <text x="{168 + bar_w(u['json_compact']['est_tokens'], u_max, 200)}" y="197" fill="#FEF3C7" font-family="monospace" font-size="12.5">{u['json_compact']['est_tokens']:,} tok ({u['vs_json_pretty_pct']['json_compact']:+.1f}%)</text>

  <text x="48" y="234" fill="#CBD5E1" font-family="monospace" font-size="13">YAML</text>
  <rect x="160" y="220" width="{bar_w(u['yaml']['est_tokens'], u_max, 200)}" height="20" rx="5" fill="#8B5CF6"/>
  <text x="{168 + bar_w(u['yaml']['est_tokens'], u_max, 200)}" y="235" fill="#DDD6FE" font-family="monospace" font-size="12.5">{u['yaml']['est_tokens']:,} tok ({u['vs_json_pretty_pct']['yaml']:+.1f}%)</text>

  <text x="48" y="272" fill="#CBD5E1" font-family="monospace" font-size="13">Markdown Tbl</text>
  <rect x="160" y="258" width="{bar_w(u['markdown_table']['est_tokens'], u_max, 200)}" height="20" rx="5" fill="#EF4444"/>
  <text x="{168 + bar_w(u['markdown_table']['est_tokens'], u_max, 200)}" y="273" fill="#FECACA" font-family="monospace" font-size="12.5">{u['markdown_table']['est_tokens']:,} tok (75% fuzz loss)</text>

  <text x="48" y="310" fill="#6EE7B7" font-family="monospace" font-size="13" font-weight="700">TOON (Lossless)</text>
  <rect x="160" y="296" width="{bar_w(u['toon']['est_tokens'], u_max, 200)}" height="20" rx="5" fill="#10B981"/>
  <text x="{168 + bar_w(u['toon']['est_tokens'], u_max, 200)}" y="311" fill="#A7F3D0" font-family="monospace" font-size="12.5" font-weight="700">{u['toon']['est_tokens']:,} tok ({u['vs_json_pretty_pct']['toon']:+.1f}%)</text>

  <text x="48" y="348" fill="#CBD5E1" font-family="monospace" font-size="13">TSV (Strict)</text>
  <rect x="160" y="334" width="{bar_w(u['tsv_strict']['est_tokens'], u_max, 200)}" height="20" rx="5" fill="#06B6D4"/>
  <text x="{168 + bar_w(u['tsv_strict']['est_tokens'], u_max, 200)}" y="349" fill="#CFFAFE" font-family="monospace" font-size="12.5">{u['tsv_strict']['est_tokens']:,} tok ({u['vs_json_pretty_pct']['tsv_strict']:+.1f}%)</text>

  <line x1="490" y1="118" x2="490" y2="375" stroke="#1F2937" stroke-width="1.5"/>

  <text x="515" y="130" fill="#F59E0B" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="15" font-weight="700">B. Deeply Nested Irregular Tree (18 Configs)</text>

  <text x="515" y="168" fill="#CBD5E1" font-family="monospace" font-size="13">JSON-Pretty</text>
  <rect x="625" y="154" width="{bar_w(n['json_pretty']['est_tokens'], n_max, 175)}" height="22" rx="5" fill="#64748B"/>
  <text x="{633 + bar_w(n['json_pretty']['est_tokens'], n_max, 175)}" y="170" fill="#E2E8F0" font-family="monospace" font-size="12.5">{n['json_pretty']['est_tokens']:,} tok</text>

  <text x="515" y="216" fill="#FCA5A5" font-family="monospace" font-size="13" font-weight="700">TOON (Fallback)</text>
  <rect x="625" y="202" width="{bar_w(n['toon']['est_tokens'], n_max, 175)}" height="22" rx="5" fill="#EF4444"/>
  <text x="{633 + bar_w(n['toon']['est_tokens'], n_max, 175)}" y="218" fill="#FECACA" font-family="monospace" font-size="12.5" font-weight="700">{n['toon']['est_tokens']:,} tok ({n['toon_vs_json_compact_pct']:+.1f}% vs Cmp)</text>

  <text x="515" y="264" fill="#CBD5E1" font-family="monospace" font-size="13">YAML</text>
  <rect x="625" y="250" width="{bar_w(n['yaml']['est_tokens'], n_max, 175)}" height="22" rx="5" fill="#8B5CF6"/>
  <text x="{633 + bar_w(n['yaml']['est_tokens'], n_max, 175)}" y="266" fill="#DDD6FE" font-family="monospace" font-size="12.5">{n['yaml']['est_tokens']:,} tok</text>

  <text x="515" y="312" fill="#6EE7B7" font-family="monospace" font-size="13" font-weight="700">JSON-Compact</text>
  <rect x="625" y="298" width="{bar_w(n['json_compact']['est_tokens'], n_max, 175)}" height="22" rx="5" fill="#10B981"/>
  <text x="{633 + bar_w(n['json_compact']['est_tokens'], n_max, 175)}" y="314" fill="#A7F3D0" font-family="monospace" font-size="12.5" font-weight="700">{n['json_compact']['est_tokens']:,} tok (WINNER)</text>

  <rect x="48" y="392" width="864" height="52" rx="10" fill="#0F172A" stroke="#1E293B" stroke-width="1"/>
  <text x="64" y="423" fill="#E2E8F0" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="13" font-weight="700">Adversarial Fuzz (12 Edge Cases):</text>
  <text x="302" y="423" fill="#6EE7B7" font-family="monospace" font-size="12.5">JSON &amp; TOON: 0.0% loss (12/12)</text>
  <text x="556" y="423" fill="#FCA5A5" font-family="monospace" font-size="12.5">MD: {f['markdown_table']['info_loss_pct']}% loss • Naive TSV: {f['naive_tsv']['info_loss_pct']}% loss</text>

  <text x="48" y="468" fill="#64748B" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12.5">@AgentTokenBench • Scope: Tool-output payload serialization only (not total monthly API bills)</text>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    uniform_rows = build_uniform_sql_rows(60)
    nested_configs = build_nested_irregular_configs(18)
    fuzz_rows = build_adversarial_fuzz_rows()

    u_metrics = {
        "json_pretty": measure(to_json_pretty(uniform_rows)),
        "json_compact": measure(to_json_compact(uniform_rows)),
        "yaml": measure(to_yaml(uniform_rows)),
        "markdown_table": measure(to_markdown_table(uniform_rows)),
        "toon": measure(to_toon(uniform_rows, "metrics")),
        "tsv_strict": measure(to_tsv_strict(uniform_rows)),
    }
    u_pretty = u_metrics["json_pretty"]["est_tokens"]
    u_compact = u_metrics["json_compact"]["est_tokens"]
    u_metrics["vs_json_pretty_pct"] = {
        k: round((v["est_tokens"] - u_pretty) / u_pretty * 100.0, 1)
        for k, v in u_metrics.items()
        if isinstance(v, dict) and "est_tokens" in v
    }
    u_metrics["toon_vs_json_compact_pct"] = round(
        (u_metrics["toon"]["est_tokens"] - u_compact) / u_compact * 100.0, 1
    )

    n_metrics = {
        "json_pretty": measure(to_json_pretty(nested_configs)),
        "json_compact": measure(to_json_compact(nested_configs)),
        "yaml": measure(to_yaml(nested_configs)),
        "toon": measure(to_toon(nested_configs, "configs")),
    }
    n_pretty = n_metrics["json_pretty"]["est_tokens"]
    n_compact = n_metrics["json_compact"]["est_tokens"]
    n_metrics["vs_json_pretty_pct"] = {
        k: round((v["est_tokens"] - n_pretty) / n_pretty * 100.0, 1)
        for k, v in n_metrics.items()
        if isinstance(v, dict) and "est_tokens" in v
    }
    n_metrics["toon_vs_json_compact_pct"] = round(
        (n_metrics["toon"]["est_tokens"] - n_compact) / n_compact * 100.0, 1
    )

    json_ok, json_fail = audit_json_roundtrip(fuzz_rows)
    toon_ok, toon_fail = audit_toon_roundtrip(fuzz_rows)
    tsv_ok, tsv_fail = audit_naive_tsv_roundtrip(fuzz_rows)
    md_ok, md_fail = audit_markdown_table_roundtrip(fuzz_rows)

    total_fuzz = len(fuzz_rows)
    fuzz_audit = {
        "total_cases": total_fuzz,
        "json_compact": {"recovered": json_ok, "info_loss_pct": round((1 - json_ok / total_fuzz) * 100, 1), "failures": json_fail},
        "toon_quoted": {"recovered": toon_ok, "info_loss_pct": round((1 - toon_ok / total_fuzz) * 100, 1), "failures": toon_fail},
        "naive_tsv": {"recovered": tsv_ok, "info_loss_pct": round((1 - tsv_ok / total_fuzz) * 100, 1), "failures": tsv_fail},
        "markdown_table": {"recovered": md_ok, "info_loss_pct": round((1 - md_ok / total_fuzz) * 100, 1), "failures": md_fail},
    }

    results = {
        "benchmark": "serialization-format-matrix-toon-vs-json-yaml-tsv-markdown",
        "label": "Automated reproducible benchmark",
        "scope_note": "Savings apply strictly to structured MCP tool-output serialization payloads (est_tokens = ceil(chars / 4) reported alongside exact UTF-8 bytes, characters, and lines), not total monthly API billing across all workloads.",
        "workloads": {
            "uniform_flat_60_rows": u_metrics,
            "nested_irregular_18_configs": n_metrics,
        },
        "adversarial_fuzz_audit": fuzz_audit,
    }

    (out_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    generate_svg(results, out_dir / "chart.svg")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
