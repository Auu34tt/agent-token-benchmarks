#!/usr/bin/env python3
"""
Benchmark #002: MCP Tool Schema Compression
Compares verbose JSON Schema (typical FastMCP/Pydantic output with redundant
title/default/anyOf-null wrappers & multi-line docstrings) against a
loss-audited collapsed schema (strip redundant titles, collapse anyOf:[T,null]
to T, compact JSON, tighten descriptions while preserving types/required/enums).

Automated reproducible benchmark — Python 3 stdlib only, zero external deps.
"""
import json
import math
import platform
import sys

# Synthetic but realistic 8-tool MCP catalog modeled on FastMCP/Pydantic exports
RAW_MCP_TOOLS = [
    {
        "name": "search_issues",
        "description": (
            "Search repository issues by keyword, status, label, or assignee.\n\n"
            "Args:\n"
            "    repo: Full repository identifier in owner/name format.\n"
            "    query: Free-text search string matched against title and body.\n"
            "    state: Filter by issue state (open, closed, or all).\n"
            "    labels: Optional list of label names to match.\n"
            "    assignee: Optional username of the assigned developer.\n"
            "    limit: Maximum number of issues to return (1-100).\n"
        ),
        "inputSchema": {
            "title": "search_issuesArguments",
            "type": "object",
            "properties": {
                "repo": {"title": "Repo", "type": "string", "description": "Full repository identifier in owner/name format"},
                "query": {"title": "Query", "type": "string", "description": "Free-text search string"},
                "state": {"title": "State", "anyOf": [{"type": "string", "enum": ["open", "closed", "all"]}, {"type": "null"}], "default": "open", "description": "Filter by issue state"},
                "labels": {"title": "Labels", "anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "null"}], "default": None, "description": "Optional list of label names"},
                "assignee": {"title": "Assignee", "anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "description": "Optional assigned username"},
                "limit": {"title": "Limit", "type": "integer", "default": 20, "description": "Maximum number of issues"}
            },
            "required": ["repo", "query"]
        }
    },
    {
        "name": "get_file_contents",
        "description": (
            "Read a UTF-8 file from a repository at a specific branch or commit SHA.\n\n"
            "Args:\n"
            "    repo: Repository in owner/name format.\n"
            "    path: Relative path to the file inside the repository.\n"
            "    ref: Optional branch, tag, or commit SHA (defaults to default branch).\n"
            "    start_line: Optional 1-indexed start line for partial reads.\n"
            "    end_line: Optional 1-indexed end line for partial reads.\n"
        ),
        "inputSchema": {
            "title": "get_file_contentsArguments",
            "type": "object",
            "properties": {
                "repo": {"title": "Repo", "type": "string", "description": "Repository in owner/name format"},
                "path": {"title": "Path", "type": "string", "description": "Relative file path"},
                "ref": {"title": "Ref", "anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "description": "Optional branch, tag, or commit SHA"},
                "start_line": {"title": "Start Line", "anyOf": [{"type": "integer"}, {"type": "null"}], "default": None, "description": "Optional 1-indexed start line"},
                "end_line": {"title": "End Line", "anyOf": [{"type": "integer"}, {"type": "null"}], "default": None, "description": "Optional 1-indexed end line"}
            },
            "required": ["repo", "path"]
        }
    },
    {
        "name": "create_pull_request",
        "description": (
            "Open a new pull request between two branches in the target repository.\n\n"
            "Args:\n"
            "    repo: Repository in owner/name format.\n"
            "    title: Short pull request title.\n"
            "    head: Source branch containing changes.\n"
            "    base: Target branch to merge into.\n"
            "    body: Optional Markdown description of changes.\n"
            "    draft: Whether to open as a draft pull request.\n"
        ),
        "inputSchema": {
            "title": "create_pull_requestArguments",
            "type": "object",
            "properties": {
                "repo": {"title": "Repo", "type": "string", "description": "Repository in owner/name format"},
                "title": {"title": "Title", "type": "string", "description": "Pull request title"},
                "head": {"title": "Head", "type": "string", "description": "Source branch"},
                "base": {"title": "Base", "type": "string", "default": "main", "description": "Target branch"},
                "body": {"title": "Body", "anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "description": "Optional Markdown description"},
                "draft": {"title": "Draft", "type": "boolean", "default": False, "description": "Open as draft PR"}
            },
            "required": ["repo", "title", "head"]
        }
    },
    {
        "name": "run_sql_query",
        "description": (
            "Execute a read-only SQL SELECT query against the configured analytics database.\n\n"
            "Args:\n"
            "    sql: Read-only SQL SELECT statement.\n"
            "    database: Optional database alias if multiple are configured.\n"
            "    timeout_ms: Optional query timeout in milliseconds.\n"
            "    max_rows: Maximum number of rows to return.\n"
        ),
        "inputSchema": {
            "title": "run_sql_queryArguments",
            "type": "object",
            "properties": {
                "sql": {"title": "Sql", "type": "string", "description": "Read-only SQL SELECT statement"},
                "database": {"title": "Database", "anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "description": "Optional database alias"},
                "timeout_ms": {"title": "Timeout Ms", "anyOf": [{"type": "integer"}, {"type": "null"}], "default": 5000, "description": "Optional timeout in ms"},
                "max_rows": {"title": "Max Rows", "type": "integer", "default": 100, "description": "Maximum rows to return"}
            },
            "required": ["sql"]
        }
    },
    {
        "name": "send_channel_post",
        "description": (
            "Publish an HTML or plain-text message to a configured messaging channel.\n\n"
            "Args:\n"
            "    channel_id: Target channel handle or numeric ID.\n"
            "    text: Message body content.\n"
            "    parse_mode: Optional formatting mode (HTML or Markdown).\n"
            "    silent: Send without notification sound.\n"
            "    disable_preview: Disable link preview card.\n"
        ),
        "inputSchema": {
            "title": "send_channel_postArguments",
            "type": "object",
            "properties": {
                "channel_id": {"title": "Channel Id", "type": "string", "description": "Target channel handle or numeric ID"},
                "text": {"title": "Text", "type": "string", "description": "Message body content"},
                "parse_mode": {"title": "Parse Mode", "anyOf": [{"type": "string", "enum": ["HTML", "Markdown"]}, {"type": "null"}], "default": "HTML", "description": "Formatting mode"},
                "silent": {"title": "Silent", "type": "boolean", "default": False, "description": "Send silently"},
                "disable_preview": {"title": "Disable Preview", "type": "boolean", "default": False, "description": "Disable link preview"}
            },
            "required": ["channel_id", "text"]
        }
    },
    {
        "name": "list_deployments",
        "description": (
            "List recent deployments for a service or environment.\n\n"
            "Args:\n"
            "    service: Service or worker name.\n"
            "    environment: Optional environment name (production, staging, preview).\n"
            "    limit: Maximum number of deployment records.\n"
        ),
        "inputSchema": {
            "title": "list_deploymentsArguments",
            "type": "object",
            "properties": {
                "service": {"title": "Service", "type": "string", "description": "Service or worker name"},
                "environment": {"title": "Environment", "anyOf": [{"type": "string", "enum": ["production", "staging", "preview"]}, {"type": "null"}], "default": None, "description": "Optional environment filter"},
                "limit": {"title": "Limit", "type": "integer", "default": 10, "description": "Max records"}
            },
            "required": ["service"]
        }
    },
    {
        "name": "fetch_logs",
        "description": (
            "Fetch structured runtime logs for a service within a lookback window.\n\n"
            "Args:\n"
            "    service: Target service name.\n"
            "    level: Optional minimum log level (debug, info, warn, error).\n"
            "    since_minutes: Minutes of history to fetch.\n"
            "    search: Optional substring filter.\n"
        ),
        "inputSchema": {
            "title": "fetch_logsArguments",
            "type": "object",
            "properties": {
                "service": {"title": "Service", "type": "string", "description": "Target service name"},
                "level": {"title": "Level", "anyOf": [{"type": "string", "enum": ["debug", "info", "warn", "error"]}, {"type": "null"}], "default": "info", "description": "Minimum log level"},
                "since_minutes": {"title": "Since Minutes", "type": "integer", "default": 30, "description": "Lookback window in minutes"},
                "search": {"title": "Search", "anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "description": "Optional substring filter"}
            },
            "required": ["service"]
        }
    },
    {
        "name": "upsert_cache_entry",
        "description": (
            "Write or overwrite a key-value entry in the project KV store.\n\n"
            "Args:\n"
            "    namespace: KV namespace identifier.\n"
            "    key: Cache key string.\n"
            "    value: String payload to store.\n"
            "    ttl_seconds: Optional expiration TTL in seconds.\n"
        ),
        "inputSchema": {
            "title": "upsert_cache_entryArguments",
            "type": "object",
            "properties": {
                "namespace": {"title": "Namespace", "type": "string", "description": "KV namespace identifier"},
                "key": {"title": "Key", "type": "string", "description": "Cache key string"},
                "value": {"title": "Value", "type": "string", "description": "String payload"},
                "ttl_seconds": {"title": "Ttl Seconds", "anyOf": [{"type": "integer"}, {"type": "null"}], "default": None, "description": "Optional expiration TTL"}
            },
            "required": ["namespace", "key", "value"]
        }
    }
]


def collapse_schema(schema: dict) -> dict:
    """Strip Pydantic 'title', collapse anyOf:[T, null] -> T (preserving enums/items),
    and drop redundant null defaults."""
    out = {}
    for k, v in schema.items():
        if k == "title":
            continue
        if k == "anyOf" and isinstance(v, list):
            non_null = [x for x in v if not (isinstance(x, dict) and x.get("type") == "null")]
            if len(non_null) == 1 and isinstance(non_null[0], dict):
                out.update(collapse_schema(non_null[0]))
                continue
        if k == "default" and v is None:
            continue
        if k == "properties" and isinstance(v, dict):
            out[k] = {pk: collapse_schema(pv) for pk, pv in v.items()}
        elif k == "items" and isinstance(v, dict):
            out[k] = collapse_schema(v)
        elif k == "required" and isinstance(v, list) and not v:
            continue
        else:
            out[k] = v
    return out


def collapse_tool(tool: dict) -> dict:
    """Keep first docstring sentence (before Args:) and collapse inputSchema."""
    first_para = tool["description"].split("\n\n")[0].strip()
    schema = collapse_schema(tool["inputSchema"])
    return {"name": tool["name"], "description": first_para, "inputSchema": schema}


def measure(text: str) -> dict:
    return {
        "lines": len(text.splitlines()),
        "chars": len(text),
        "utf8_bytes": len(text.encode("utf-8")),
        "est_tokens_ceil_chars_div_4": math.ceil(len(text) / 4),
    }


def extract_contract(tools: list) -> dict:
    """Extract semantic contract to verify info-loss."""
    contract = {}
    for t in tools:
        props = t["inputSchema"].get("properties", {})
        p_info = {}
        for pk, pv in props.items():
            if "anyOf" in pv:
                non_null = [x for x in pv["anyOf"] if x.get("type") != "null"][0]
                ptype = non_null.get("type")
                enum = non_null.get("enum")
            else:
                ptype = pv.get("type")
                enum = pv.get("enum")
            p_info[pk] = {"type": ptype, "enum": enum}
        contract[t["name"]] = {
            "required": sorted(t["inputSchema"].get("required", [])),
            "params": p_info,
        }
    return contract


def main():
    before_str = json.dumps(RAW_MCP_TOOLS, indent=2)
    collapsed_tools = [collapse_tool(t) for t in RAW_MCP_TOOLS]
    after_pretty_str = json.dumps(collapsed_tools, indent=2)
    after_compact_str = json.dumps(collapsed_tools, separators=(",", ":"))

    m_before = measure(before_str)
    m_pretty = measure(after_pretty_str)
    m_compact = measure(after_compact_str)

    # Info-loss check
    c_before = extract_contract(RAW_MCP_TOOLS)
    c_after = extract_contract(collapsed_tools)
    contract_identical = (c_before == c_after)

    # Check explicitly dropped semantic signals
    null_markers_before = before_str.count('"type": "null"')
    null_markers_after = after_compact_str.count('"type":"null"')
    args_constraints_dropped = [
        "limit range (1-100) from search_issues docstring",
        "explicit nullable signal (anyOf null) if a strict validator requires it",
        "default-branch fallback note from get_file_contents docstring",
    ]

    pct_pretty = round((1 - m_pretty["chars"] / m_before["chars"]) * 100, 1)
    pct_compact = round((1 - m_compact["chars"] / m_before["chars"]) * 100, 1)

    results = {
        "benchmark_id": "002",
        "title": "MCP Schema anyOf-to-String Collapse & Docstring Snapshotter",
        "environment": {
            "python": sys.version.split()[0],
            "os": platform.platform(),
            "tokenizer_note": "est_tokens uses ceil(chars/4); exact bytes & chars also reported",
            "tool_count": len(RAW_MCP_TOOLS),
        },
        "before_pretty_raw_mcp": m_before,
        "after_collapsed_pretty": {**m_pretty, "char_reduction_pct": pct_pretty},
        "after_collapsed_compact": {**m_compact, "char_reduction_pct": pct_compact},
        "info_loss_check": {
            "tool_names_required_types_enums_identical": contract_identical,
            "null_anyof_wrappers_removed": null_markers_before - null_markers_after,
            "dropped_docstring_hints": args_constraints_dropped,
        },
        "sample_tool_before_lines": before_str.splitlines()[:14],
        "sample_tool_after_compact_snippet": after_compact_str[:280],
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
