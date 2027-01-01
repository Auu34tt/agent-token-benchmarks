#!/usr/bin/env python3
"""mcp_schema_slim.py — Zero-dependency MCP tool-schema slimmer & token-budget auditor.

Audits and compacts MCP `tools/list` JSON catalogs (Claude Code, OpenAI Codex,
Google Antigravity, Grok Build (Cursor), OpenCode) to cut startup prefix bloat
and prevent silent Prompt Cache misses caused by unsorted tool/key ordering.

Stdlib only (Python 3.11+). Zero network calls. Zero external dependencies.

Usage:
    python3 mcp_schema_slim.py --demo --audit
    python3 mcp_schema_slim.py tools_list.json --out tools_slim.json --verify
    python3 mcp_schema_slim.py tools_list.json --audit --strict --max-tokens 1500
    cat tools_list.json | python3 mcp_schema_slim.py - --compact > tools_slim.json
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

VERSION = "1.0.0"

# Docstring sections that duplicate JSON Schema parameter metadata
_DOCSTRING_CUT_RE = re.compile(
    r"(?:\n\s*(?:Args|Arguments|Parameters|Params|Returns|Raises|Yields|Examples?|Notes?)\s*:|\n\n)",
    re.IGNORECASE,
)


def est_tokens(text: str) -> int:
    """Deterministic char/4 token estimate (ceil(len(chars) / 4))."""
    return math.ceil(len(text) / 4)


def extract_tools_list(payload: Any) -> tuple[list[dict[str, Any]], str]:
    """Support raw list, {"tools": [...]}, or JSON-RPC {"result": {"tools": [...]}}."""
    if isinstance(payload, list):
        return payload, "list"
    if isinstance(payload, dict):
        if isinstance(payload.get("tools"), list):
            return payload["tools"], "tools_obj"
        result = payload.get("result")
        if isinstance(result, dict) and isinstance(result.get("tools"), list):
            return result["tools"], "jsonrpc"
    raise ValueError(
        "Unsupported JSON structure. Expected a list of tools, "
        '{"tools": [...]}, or JSON-RPC {"result": {"tools": [...]}}.'
    )


def wrap_tools_list(original: Any, tools: list[dict[str, Any]], shape: str) -> Any:
    if shape == "list":
        return tools
    if shape == "tools_obj":
        out = copy.deepcopy(original)
        out["tools"] = tools
        return out
    out = copy.deepcopy(original)
    out["result"]["tools"] = tools
    return out


def trim_description(desc: str, max_len: int) -> str:
    """Keep the first high-signal sentence and drop redundant Args:/Returns: blocks."""
    cleaned = _DOCSTRING_CUT_RE.split(desc, maxsplit=1)[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if max_len > 0 and len(cleaned) > max_len:
        cut = cleaned[: max_len - 1].rsplit(" ", 1)[0].rstrip(".,;:")
        cleaned = (cut if len(cut) >= max_len // 2 else cleaned[: max_len - 1]) + "…"
    return cleaned


def _is_nullable_single_type_anyof(any_of: Any) -> str | None:
    """Return T if anyOf is strictly [{"type": T}, {"type": "null"}] (in either order)."""
    if not isinstance(any_of, list) or len(any_of) != 2:
        return None
    types: list[str] = []
    for branch in any_of:
        if not isinstance(branch, dict):
            return None
        # Do not collapse if branch has extra constraints (e.g. $ref, enum, pattern, format, items)
        if set(branch.keys()) != {"type"} or not isinstance(branch.get("type"), str):
            return None
        types.append(branch["type"])
    if "null" in types:
        non_null = [t for t in types if t != "null"]
        if len(non_null) == 1:
            return non_null[0]
    return None


def _slim_schema_node(
    node: Any,
    *,
    strip_titles: bool,
    collapse_anyof: bool,
    preserve_null_type: bool,
    strip_default_null: bool,
    strip_additional_props: bool,
    max_desc: int,
    sort_keys: bool,
    stats: dict[str, int],
) -> Any:
    if isinstance(node, list):
        return [
            _slim_schema_node(
                item,
                strip_titles=strip_titles,
                collapse_anyof=collapse_anyof,
                preserve_null_type=preserve_null_type,
                strip_default_null=strip_default_null,
                strip_additional_props=strip_additional_props,
                max_desc=max_desc,
                sort_keys=sort_keys,
                stats=stats,
            )
            for item in node
        ]
    if not isinstance(node, dict):
        return node

    out: dict[str, Any] = {}
    keys = sorted(node.keys()) if sort_keys else list(node.keys())
    for k in keys:
        v = node[k]
        if strip_titles and k == "title" and isinstance(v, str):
            stats["titles_stripped"] += 1
            continue
        if strip_default_null and k == "default" and v is None:
            stats["default_nulls_stripped"] += 1
            continue
        if strip_additional_props and k == "additionalProperties" and v is False:
            stats["additional_props_stripped"] += 1
            continue
        if collapse_anyof and k == "anyOf":
            collapsed_type = _is_nullable_single_type_anyof(v)
            if collapsed_type is not None:
                out["type"] = [collapsed_type, "null"] if preserve_null_type else collapsed_type
                stats["anyof_collapsed"] += 1
                continue
        if k == "description" and isinstance(v, str) and max_desc > 0:
            trimmed = trim_description(v, max_desc)
            if len(trimmed) < len(v):
                stats["descriptions_trimmed"] += 1
            out[k] = trimmed
            continue
        if k == "properties" and isinstance(v, dict):
            prop_keys = sorted(v.keys()) if sort_keys else list(v.keys())
            out[k] = {
                pk: _slim_schema_node(
                    v[pk],
                    strip_titles=strip_titles,
                    collapse_anyof=collapse_anyof,
                    preserve_null_type=preserve_null_type,
                    strip_default_null=strip_default_null,
                    strip_additional_props=strip_additional_props,
                    max_desc=max_desc,
                    sort_keys=sort_keys,
                    stats=stats,
                )
                for pk in prop_keys
            }
            continue
        out[k] = _slim_schema_node(
            v,
            strip_titles=strip_titles,
            collapse_anyof=collapse_anyof,
            preserve_null_type=preserve_null_type,
            strip_default_null=strip_default_null,
            strip_additional_props=strip_additional_props,
            max_desc=max_desc,
            sort_keys=sort_keys,
            stats=stats,
        )
    return out


def slim_catalog(
    payload: Any,
    *,
    strip_titles: bool = True,
    collapse_anyof: bool = True,
    preserve_null_type: bool = False,
    strip_default_null: bool = True,
    strip_additional_props: bool = True,
    max_desc: int = 120,
    sort_tools: bool = True,
    sort_keys: bool = True,
) -> tuple[Any, dict[str, int]]:
    tools, shape = extract_tools_list(payload)
    stats = {
        "tool_count": len(tools),
        "titles_stripped": 0,
        "anyof_collapsed": 0,
        "default_nulls_stripped": 0,
        "additional_props_stripped": 0,
        "descriptions_trimmed": 0,
        "tools_reordered": 0,
    }

    slimmed_tools: list[dict[str, Any]] = []
    for tool in tools:
        t_out: dict[str, Any] = {}
        t_keys = sorted(tool.keys()) if sort_keys else list(tool.keys())
        for tk in t_keys:
            tv = tool[tk]
            if tk == "description" and isinstance(tv, str) and max_desc > 0:
                trimmed = trim_description(tv, max_desc)
                if len(trimmed) < len(tv):
                    stats["descriptions_trimmed"] += 1
                t_out[tk] = trimmed
            elif tk == "inputSchema" and isinstance(tv, dict):
                t_out[tk] = _slim_schema_node(
                    tv,
                    strip_titles=strip_titles,
                    collapse_anyof=collapse_anyof,
                    preserve_null_type=preserve_null_type,
                    strip_default_null=strip_default_null,
                    strip_additional_props=strip_additional_props,
                    max_desc=max_desc,
                    sort_keys=sort_keys,
                    stats=stats,
                )
            else:
                t_out[tk] = copy.deepcopy(tv)
        slimmed_tools.append(t_out)

    original_order = [t.get("name", "") for t in slimmed_tools]
    if sort_tools:
        slimmed_tools.sort(key=lambda t: str(t.get("name", "")))
        sorted_order = [t.get("name", "") for t in slimmed_tools]
        if original_order != sorted_order:
            stats["tools_reordered"] = 1

    return wrap_tools_list(payload, slimmed_tools, shape), stats


def _collect_schema_contract(schema: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Extract parameter names, required sets, enums, and numeric/pattern bounds."""
    contract: dict[str, Any] = {"params": set(), "required": set(), "enums": {}, "bounds": {}}
    if not isinstance(schema, dict):
        return contract
    for req in schema.get("required", []) or []:
        contract["required"].add(f"{prefix}{req}")
    props = schema.get("properties")
    if isinstance(props, dict):
        for pname, pdef in props.items():
            full = f"{prefix}{pname}"
            contract["params"].add(full)
            if isinstance(pdef, dict):
                if "enum" in pdef:
                    contract["enums"][full] = list(pdef["enum"])
                bounds = {
                    bk: pdef[bk]
                    for bk in ("minimum", "maximum", "minLength", "maxLength", "pattern")
                    if bk in pdef
                }
                if bounds:
                    contract["bounds"][full] = bounds
                if isinstance(pdef.get("properties"), dict):
                    sub = _collect_schema_contract(pdef, prefix=f"{full}.")
                    contract["params"].update(sub["params"])
                    contract["required"].update(sub["required"])
                    contract["enums"].update(sub["enums"])
                    contract["bounds"].update(sub["bounds"])
    return contract


def verify_contract(original_payload: Any, slim_payload: Any) -> dict[str, Any]:
    """Verify 0% loss of tool names, parameter names, required sets, enums, and bounds."""
    orig_tools, _ = extract_tools_list(original_payload)
    slim_tools, _ = extract_tools_list(slim_payload)

    orig_map = {t["name"]: t for t in orig_tools if "name" in t}
    slim_map = {t["name"]: t for t in slim_tools if "name" in t}

    missing_tools = sorted(set(orig_map) - set(slim_map))
    extra_tools = sorted(set(slim_map) - set(orig_map))
    diffs: list[str] = []

    for name in sorted(set(orig_map) & set(slim_map)):
        oc = _collect_schema_contract(orig_map[name].get("inputSchema", {}))
        sc = _collect_schema_contract(slim_map[name].get("inputSchema", {}))
        if oc["params"] != sc["params"]:
            diffs.append(f"{name}: params mismatch")
        if oc["required"] != sc["required"]:
            diffs.append(f"{name}: required mismatch")
        if oc["enums"] != sc["enums"]:
            diffs.append(f"{name}: enum mismatch")
        if oc["bounds"] != sc["bounds"]:
            diffs.append(f"{name}: bounds mismatch")

    passed = not (missing_tools or extra_tools or diffs)
    return {
        "passed": passed,
        "tools_checked": len(orig_map),
        "missing_tools": missing_tools,
        "extra_tools": extra_tools,
        "contract_diffs": diffs,
    }


def audit_catalog(
    raw_text: str,
    payload: Any,
    slim_payload: Any,
    stats: dict[str, int],
    *,
    max_tokens: int,
    compact_output: bool,
) -> dict[str, Any]:
    slim_text = (
        json.dumps(slim_payload, separators=(",", ":"), ensure_ascii=False)
        if compact_output
        else json.dumps(slim_payload, indent=2, ensure_ascii=False)
    )
    orig_bytes = len(raw_text.encode("utf-8"))
    slim_bytes = len(slim_text.encode("utf-8"))
    orig_chars = len(raw_text)
    slim_chars = len(slim_text)
    orig_lines = raw_text.count("\n") + 1
    slim_lines = slim_text.count("\n") + 1
    orig_tok = est_tokens(raw_text)
    slim_tok = est_tokens(slim_text)
    byte_reduction_pct = round((1 - slim_bytes / orig_bytes) * 100, 1) if orig_bytes else 0.0
    tok_reduction_pct = round((1 - slim_tok / orig_tok) * 100, 1) if orig_tok else 0.0

    findings: list[dict[str, str]] = []
    if stats["tools_reordered"]:
        findings.append(
            {
                "rule": "CACHE-01",
                "severity": "error",
                "message": "Tool names are unsorted — non-deterministic registration order breaks Prompt Cache prefix hits (20x–40x read-to-write spike).",
            }
        )
    if stats["titles_stripped"]:
        findings.append(
            {
                "rule": "BLOAT-01",
                "severity": "warn",
                "message": f"{stats['titles_stripped']} redundant 'title' fields (Pydantic/FastMCP default noise).",
            }
        )
    if stats["anyof_collapsed"]:
        findings.append(
            {
                "rule": "BLOAT-02",
                "severity": "warn",
                "message": f"{stats['anyof_collapsed']} verbose anyOf:[T,null] wrappers collapsible to scalar types.",
            }
        )
    if stats["descriptions_trimmed"]:
        findings.append(
            {
                "rule": "BLOAT-03",
                "severity": "warn",
                "message": f"{stats['descriptions_trimmed']} oversized or Args:/Returns:-heavy descriptions trimmed.",
            }
        )
    if max_tokens > 0 and orig_tok > max_tokens:
        findings.append(
            {
                "rule": "BUDGET-01",
                "severity": "error",
                "message": f"Original catalog ({orig_tok:,} est. tokens) exceeds --max-tokens budget ({max_tokens:,}).",
            }
        )

    return {
        "tool_count": stats["tool_count"],
        "original": {
            "bytes": orig_bytes,
            "chars": orig_chars,
            "lines": orig_lines,
            "est_tokens": orig_tok,
        },
        "slimmed": {
            "bytes": slim_bytes,
            "chars": slim_chars,
            "lines": slim_lines,
            "est_tokens": slim_tok,
            "compact": compact_output,
        },
        "reduction": {
            "bytes_saved": orig_bytes - slim_bytes,
            "bytes_pct": byte_reduction_pct,
            "tokens_saved": orig_tok - slim_tok,
            "tokens_pct": tok_reduction_pct,
        },
        "transforms": stats,
        "findings": findings,
        "slim_text": slim_text,
    }


def build_demo_catalog() -> dict[str, Any]:
    """Generate a realistic 24-tool Pydantic/FastMCP-style catalog (intentionally unsorted)."""
    specs = [
        ("github_create_issue", "Create a new GitHub issue in the target repository.\n\nArgs:\n  repo: Owner and repo slug.\n  title: Short issue title.\n  body: Markdown issue body.\n  labels: Optional list of labels.\nReturns:\n  JSON object with issue number and URL.", [("repo", "string", True, "Repository slug in owner/name format."), ("title", "string", True, "Title of the issue to open."), ("body", "string", False, "Detailed Markdown body of the issue."), ("assignee", "string", False, "Optional GitHub handle to assign.")]),
        ("db_query_readonly", "Execute a read-only SQL query against the analytics warehouse.\n\nArgs:\n  sql: Parameterized SELECT query.\n  limit: Max rows to return.\nReturns:\n  Rows array and column metadata.", [("sql", "string", True, "Read-only SQL SELECT statement."), ("limit", "integer", False, "Maximum number of rows to fetch."), ("timeout_ms", "integer", False, "Query timeout in milliseconds.")]),
        ("slack_post_message", "Post a formatted message to a Slack channel or thread.\n\nArgs:\n  channel: Channel ID.\n  text: Message content.\n  thread_ts: Optional parent thread timestamp.\nReturns:\n  Slack API delivery receipt.", [("channel", "string", True, "Target Slack channel ID."), ("text", "string", True, "Plain or mrkdwn formatted message text."), ("thread_ts", "string", False, "Optional thread timestamp for replies.")]),
        ("ci_trigger_workflow", "Dispatch a GitHub Actions workflow run on a branch or tag.\n\nArgs:\n  workflow: Workflow filename.\n  ref: Git branch or tag.\nReturns:\n  Queued run identifier.", [("workflow", "string", True, "Workflow YAML filename."), ("ref", "string", True, "Git branch or tag reference."), ("environment", "string", False, "Optional deployment environment name.")]),
        ("sentry_list_issues", "List unresolved Sentry error groups filtered by project and query.\n\nArgs:\n  project: Sentry project slug.\n  query: Search filter string.\nReturns:\n  List of issue summaries.", [("project", "string", True, "Sentry project slug."), ("query", "string", False, "Sentry search syntax filter."), ("cursor", "string", False, "Pagination cursor token.")]),
        ("docker_inspect_container", "Inspect runtime metadata, health status, and env keys for a container.\n\nArgs:\n  container_id: Container ID or name.\nReturns:\n  Container inspection summary.", [("container_id", "string", True, "Docker container ID or name."), ("include_logs", "boolean", False, "Whether to attach last 20 log lines.")]),
        ("k8s_get_pod_logs", "Fetch recent stdout/stderr logs from a Kubernetes pod container.\n\nArgs:\n  namespace: K8s namespace.\n  pod: Pod name.\nReturns:\n  Log tail text.", [("namespace", "string", True, "Kubernetes namespace."), ("pod", "string", True, "Pod name."), ("container", "string", False, "Specific container name if multi-container."), ("tail_lines", "integer", False, "Number of trailing log lines.")]),
        ("stripe_get_invoice", "Retrieve invoice status, line items, and payment state from Stripe.\n\nArgs:\n  invoice_id: Stripe invoice ID.\nReturns:\n  Invoice summary object.", [("invoice_id", "string", True, "Stripe invoice identifier (in_...)."), ("expand_customer", "boolean", False, "Expand customer summary fields.")]),
        ("linear_update_issue", "Update status, priority, or assignee on an existing Linear issue.\n\nArgs:\n  issue_id: Linear issue key.\n  state: Target workflow state.\nReturns:\n  Updated issue record.", [("issue_id", "string", True, "Linear issue key such as ENG-412."), ("state", "string", False, "Target workflow state name."), ("priority", "integer", False, "Priority level 0-4.")]),
        ("redis_get_key_ttl", "Check remaining TTL and memory footprint for a Redis key.\n\nArgs:\n  key: Exact Redis key name.\nReturns:\n  TTL in seconds and byte size.", [("key", "string", True, "Exact Redis key string."), ("db_index", "integer", False, "Logical Redis database index.")]),
        ("aws_s3_head_object", "Read metadata, ETag, and content length of an S3 object without downloading it.\n\nArgs:\n  bucket: S3 bucket name.\n  key: Object key path.\nReturns:\n  Object headers.", [("bucket", "string", True, "S3 bucket name."), ("key", "string", True, "S3 object key path."), ("version_id", "string", False, "Optional S3 object version ID.")]),
        ("pg_explain_query", "Run EXPLAIN (FORMAT JSON) on a SELECT statement without executing writes.\n\nArgs:\n  sql: SQL query to analyze.\nReturns:\n  Query planner cost breakdown.", [("sql", "string", True, "SELECT query to inspect with EXPLAIN."), ("buffers", "boolean", False, "Include buffer hit statistics.")]),
        ("github_list_prs", "List open or merged pull requests in a repository with optional author filter.\n\nArgs:\n  repo: Owner and repo slug.\n  state: PR state filter.\nReturns:\n  Pull request summaries.", [("repo", "string", True, "Repository slug in owner/name format."), ("state", "string", False, "PR state filter."), ("author", "string", False, "Optional PR author username.")]),
        ("jira_search_issues", "Search Jira issues using a JQL expression and return key fields.\n\nArgs:\n  jql: Jira Query Language filter.\n  max_results: Result cap.\nReturns:\n  Matching Jira issues.", [("jql", "string", True, "JQL filter string."), ("max_results", "integer", False, "Maximum issues to return."), ("next_page_token", "string", False, "Pagination token.")]),
        ("datadog_query_metrics", "Query Datadog timeseries metrics over a relative time window.\n\nArgs:\n  query: Datadog metric expression.\n  window_minutes: Lookback window.\nReturns:\n  Aggregated points.", [("query", "string", True, "Datadog metric query expression."), ("window_minutes", "integer", False, "Lookback window in minutes."), ("rollup_sec", "integer", False, "Rollup bucket interval in seconds.")]),
        ("cloudflare_list_workers", "List deployed Cloudflare Workers scripts and their latest deployment timestamps.\n\nArgs:\n  account_id: Cloudflare account ID.\nReturns:\n  Worker deployment summaries.", [("account_id", "string", True, "Cloudflare account identifier."), ("prefix", "string", False, "Optional script name prefix filter.")]),
        ("vercel_get_deployment", "Inspect build status, commit SHA, and preview URL for a Vercel deployment.\n\nArgs:\n  deployment_id: Deployment ID or URL.\nReturns:\n  Deployment metadata.", [("deployment_id", "string", True, "Vercel deployment ID or hostname."), ("include_events", "boolean", False, "Include build log summary events.")]),
        ("notion_search_pages", "Search workspace Notion pages by title or keyword filter.\n\nArgs:\n  query: Search keywords.\n  page_size: Number of hits.\nReturns:\n  Page IDs and titles.", [("query", "string", True, "Search query text."), ("page_size", "integer", False, "Maximum number of pages to return."), ("start_cursor", "string", False, "Pagination cursor.")]),
        ("pagerduty_list_incidents", "Fetch active or acknowledged PagerDuty incidents for an escalation service.\n\nArgs:\n  service_id: PagerDuty service ID.\nReturns:\n  Incident list.", [("service_id", "string", True, "PagerDuty service ID."), ("urgency", "string", False, "Urgency filter high or low."), ("since", "string", False, "ISO-8601 start timestamp.")]),
        ("git_log_compact", "Return compact commit history for a repository path or branch.\n\nArgs:\n  ref: Branch or commit SHA.\n  limit: Max commits.\nReturns:\n  Commit summaries.", [("ref", "string", False, "Branch, tag, or commit SHA."), ("path", "string", False, "Optional file or directory path."), ("limit", "integer", False, "Maximum commits to return.")]),
        ("npm_audit_summary", "Run dependency vulnerability summary against a package-lock.json manifest.\n\nArgs:\n  manifest_path: Path to lockfile.\nReturns:\n  Severity counts and advisory IDs.", [("manifest_path", "string", True, "Relative path to package-lock.json."), ("min_severity", "string", False, "Minimum severity threshold.")]),
        ("pytest_run_targeted", "Run pytest on a specific test node or file and return failure-only summary.\n\nArgs:\n  target: Test file or node ID.\nReturns:\n  Compact failure summary.", [("target", "string", True, "Pytest file path or node selector."), ("keyword", "string", False, "Optional -k expression filter."), ("maxfail", "integer", False, "Stop after N failures.")]),
        ("openapi_find_endpoint", "Locate an OpenAPI operation by path prefix or HTTP method.\n\nArgs:\n  spec_path: Path to OpenAPI file.\n  method: HTTP verb.\nReturns:\n  Matching endpoint signatures.", [("spec_path", "string", True, "Path to OpenAPI YAML/JSON file."), ("method", "string", False, "HTTP method filter."), ("tag", "string", False, "Optional OpenAPI tag name.")]),
        ("search_code_symbols", "Search indexed functions, classes, and interfaces across the repository.\n\nArgs:\n  query: Symbol name or substring.\n  language: Optional language filter.\nReturns:\n  Symbol locations.", [("query", "string", True, "Symbol name or prefix to search."), ("language", "string", False, "Optional programming language filter."), ("limit", "integer", False, "Maximum results to return.")]),
    ]

    tools: list[dict[str, Any]] = []
    for name, desc, params in specs:
        properties: dict[str, Any] = {}
        required: list[str] = []
        for pname, ptype, is_req, pdesc in params:
            title = pname.replace("_", " ").title()
            if is_req:
                required.append(pname)
                pobj: dict[str, Any] = {
                    "title": title,
                    "type": ptype,
                    "description": pdesc,
                }
            else:
                pobj = {
                    "title": title,
                    "anyOf": [{"type": ptype}, {"type": "null"}],
                    "default": None,
                    "description": pdesc,
                }
            if pname == "state":
                pobj["enum"] = ["open", "closed", "all"]
            if pname == "min_severity":
                pobj["enum"] = ["low", "moderate", "high", "critical"]
            if pname == "limit":
                pobj["minimum"] = 1
                pobj["maximum"] = 500
            properties[pname] = pobj

        tools.append(
            {
                "name": name,
                "description": desc,
                "inputSchema": {
                    "title": f"{name}_Arguments",
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
            }
        )
    return {"tools": tools}


def format_report(report: dict[str, Any], verify_res: dict[str, Any] | None, fmt: str) -> str:
    if fmt == "json":
        out = {k: v for k, v in report.items() if k != "slim_text"}
        if verify_res is not None:
            out["verify"] = verify_res
        return json.dumps(out, indent=2)

    o = report["original"]
    s = report["slimmed"]
    r = report["reduction"]
    t = report["transforms"]

    if fmt == "markdown":
        lines = [
            f"### MCP Schema Slim Audit ({report['tool_count']} tools)",
            "",
            "| Metric | Original | Slimmed | Delta |",
            "| :--- | ---: | ---: | ---: |",
            f"| UTF-8 Bytes | {o['bytes']:,} | {s['bytes']:,} | **-{r['bytes_pct']}%** ({-r['bytes_saved']:,} B) |",
            f"| Est. Tokens (`ceil(chars/4)`) | {o['est_tokens']:,} | {s['est_tokens']:,} | **-{r['tokens_pct']}%** ({-r['tokens_saved']:,} tok) |",
            f"| Lines | {o['lines']:,} | {s['lines']:,} | {s['lines'] - o['lines']:,} |",
            "",
            f"- Titles stripped: `{t['titles_stripped']}` · `anyOf` collapsed: `{t['anyof_collapsed']}` · `default:null` stripped: `{t['default_nulls_stripped']}` · Descriptions trimmed: `{t['descriptions_trimmed']}`",
        ]
        if verify_res is not None:
            status = "PASS (0% contract loss)" if verify_res["passed"] else "FAIL"
            lines.append(f"- Contract verification (`--verify`): **{status}** ({verify_res['tools_checked']} tools checked)")
        for f in report["findings"]:
            lines.append(f"- `[{f['severity'].upper()} {f['rule']}]` {f['message']}")
        return "\n".join(lines)

    lines = [
        f"mcp_schema_slim v{VERSION} — {report['tool_count']} tools audited",
        f"  Original : {o['bytes']:,} B | {o['lines']:,} lines | ~{o['est_tokens']:,} est. tokens",
        f"  Slimmed  : {s['bytes']:,} B | {s['lines']:,} lines | ~{s['est_tokens']:,} est. tokens ({'compact' if s['compact'] else 'pretty'})",
        f"  Saved    : -{r['bytes_pct']}% bytes (-{r['bytes_saved']:,} B) | -{r['tokens_pct']}% est. tokens (-{r['tokens_saved']:,} tok)",
        f"  Cleanup  : titles={t['titles_stripped']}, anyOf={t['anyof_collapsed']}, default_null={t['default_nulls_stripped']}, addlProps={t['additional_props_stripped']}, descs={t['descriptions_trimmed']}, reordered={bool(t['tools_reordered'])}",
    ]
    if verify_res is not None:
        status = "PASS (0% loss: all tools, params, required, enums & bounds intact)" if verify_res["passed"] else f"FAIL ({verify_res['contract_diffs']})"
        lines.append(f"  Verify   : {status}")
    if report["findings"]:
        lines.append("  Findings :")
        for f in report["findings"]:
            lines.append(f"    [{f['severity'].upper():5s}] {f['rule']}: {f['message']}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="mcp_schema_slim.py",
        description="Zero-dependency MCP tool-schema slimmer & token-budget auditor.",
    )
    p.add_argument("input", nargs="?", help="Path to MCP tools/list JSON file, or '-' for stdin.")
    p.add_argument("--demo", action="store_true", help="Run against a built-in realistic 24-tool MCP catalog.")
    p.add_argument("--out", help="Write slimmed JSON catalog to this file path.")
    p.add_argument("--audit", action="store_true", help="Print audit summary instead of raw slimmed JSON.")
    p.add_argument("--verify", action="store_true", help="Verify 0% loss of tool names, params, required, enums & bounds.")
    p.add_argument("--strict", action="store_true", help="Exit 1 on cache-order errors, budget violations, or verify failures.")
    p.add_argument("--max-tokens", type=int, default=0, help="Fail --strict if original catalog exceeds this token budget.")
    p.add_argument("--max-desc", type=int, default=120, help="Max description length after stripping Args:/Returns: (0 = disable).")
    p.add_argument("--pretty", action="store_true", help="Pretty-print slimmed JSON (default is compact single-line JSON).")
    p.add_argument("--preserve-null-type", action="store_true", help='Collapse anyOf:[T,null] to ["T","null"] instead of "T".')
    p.add_argument("--keep-titles", action="store_true", help="Keep JSON Schema 'title' fields.")
    p.add_argument("--no-sort", action="store_true", help="Do not sort tool names or property keys.")
    p.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="Audit report output format.")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.demo:
        payload = build_demo_catalog()
        raw_text = json.dumps(payload, indent=2, ensure_ascii=False)
    elif args.input == "-":
        raw_text = sys.stdin.read()
        payload = json.loads(raw_text)
    elif args.input:
        raw_text = Path(args.input).read_text(encoding="utf-8")
        payload = json.loads(raw_text)
    else:
        print("Error: provide an input JSON file, '-', or --demo.", file=sys.stderr)
        return 2

    slim_payload, stats = slim_catalog(
        payload,
        strip_titles=not args.keep_titles,
        collapse_anyof=True,
        preserve_null_type=args.preserve_null_type,
        strip_default_null=True,
        strip_additional_props=True,
        max_desc=args.max_desc,
        sort_tools=not args.no_sort,
        sort_keys=not args.no_sort,
    )

    verify_res = verify_contract(payload, slim_payload) if args.verify else None
    report = audit_catalog(
        raw_text,
        payload,
        slim_payload,
        stats,
        max_tokens=args.max_tokens,
        compact_output=not args.pretty,
    )

    if args.out:
        Path(args.out).write_text(report["slim_text"] + "\n", encoding="utf-8")

    if args.audit or args.out or args.verify:
        print(format_report(report, verify_res, args.format))
    else:
        print(report["slim_text"])

    if args.strict:
        has_error = any(f["severity"] == "error" for f in report["findings"])
        verify_failed = verify_res is not None and not verify_res["passed"]
        if has_error or verify_failed:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
