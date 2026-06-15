"""Local tools for the context overflow AgentCore demo.

These Strands tools run locally against the same DynamoDB SessionStore
that the Lambda tools use in production. They serve two purposes:
  1. Local testing before deploying to AgentCore
  2. Reference implementation mirroring the Lambda tool logic

State store: DynamoDB SessionStore table
  Partition key: session_id (provided by the caller)
  Sort key:      pointer    (e.g. "logs-payment-service")
  Attribute:     data       (JSON-encoded log events)
  TTL:           ttl        (Unix timestamp, 1 hour from write)

Flow: fetch_application_logs → analyze_error_patterns
                              → detect_latency_anomalies
                              → generate_incident_report

See demo 01 for the local agent.state version of the same pattern.
See lambda_tools/ for the production Lambda versions of these functions.
"""

import json
import os
import time
import secrets
from datetime import datetime, timedelta

import boto3
from strands import tool

from config import get_dynamodb_resource, SESSION_STORE_TABLE


# ── Shared log generation ─────────────────────────────────────────────────────

def _generate_log_events(app_name: str, hours: int, include_trace: bool = True) -> list:
    """Generate synthetic log events for demonstration."""
    log_levels = ["INFO", "WARN", "ERROR", "DEBUG"]
    services = ["api-gateway", "auth-service", "db-connector", "cache-layer"]
    logs = []
    base_time = datetime.now() - timedelta(hours=hours)

    for i in range(hours * 100):
        level = log_levels[secrets.randbelow(len(log_levels))]
        service = services[secrets.randbelow(len(services))]
        event = {
            "timestamp": (base_time + timedelta(seconds=i)).isoformat(),
            "level": level,
            "service": service,
            "message": f"Event {i} from {service}",
            "request_id": f"req-{i:08d}",
            "duration_ms": secrets.randbelow(4991) + 10,
            "status_code": [200, 201, 400, 404, 500, 503][secrets.randbelow(6)],
        }
        if include_trace and level == "ERROR":
            event["stack_trace"] = "\n".join(
                [f"  at module{j}.function{j}(file{j}.py:{secrets.randbelow(100) + 1})" for j in range(15)]
            )
        logs.append(event)

    return logs


def _store_in_dynamodb(session_id: str, pointer: str, data: list) -> None:
    """Write data to DynamoDB SessionStore with a 1-hour TTL."""
    dynamodb = get_dynamodb_resource()
    table = dynamodb.Table(SESSION_STORE_TABLE)
    table.put_item(
        Item={
            "session_id": session_id,
            "pointer": pointer,
            "data": json.dumps(data),
            "ttl": int(time.time()) + 3600,
        }
    )


def _load_from_dynamodb(session_id: str, pointer: str) -> list | None:
    """Read data from DynamoDB SessionStore. Returns None if not found."""
    dynamodb = get_dynamodb_resource()
    table = dynamodb.Table(SESSION_STORE_TABLE)
    response = table.get_item(Key={"session_id": session_id, "pointer": pointer})
    item = response.get("Item")
    if not item:
        return None
    return json.loads(item["data"])


# ── Tools (mirror of lambda_tools/) ──────────────────────────────────────────

@tool
def fetch_application_logs(app_name: str, session_id: str, hours: int = 24) -> str:
    """Fetch application logs and store them in DynamoDB SessionStore.

    The full log dataset is stored in DynamoDB — NOT returned to the LLM.
    Returns a short pointer string the agent passes to subsequent tools.
    This keeps large data out of the LLM context window entirely.

    Args:
        app_name:   Application name to fetch logs for (e.g. "payment-service")
        session_id: Session identifier used to namespace data in the store
        hours:      Hours of logs to fetch (default 24)
    """
    logs = _generate_log_events(app_name, hours)
    data_size = len(json.dumps(logs))
    pointer = f"logs-{app_name}"

    _store_in_dynamodb(session_id, pointer, logs)

    return (
        f"Fetched {len(logs)} log events for '{app_name}' ({data_size:,} bytes). "
        f"Data stored in SessionStore at pointer: '{pointer}'. "
        f"Pass pointer='{pointer}' and session_id='{session_id}' to analysis tools."
    )


@tool
def analyze_error_patterns(pointer: str, session_id: str, threshold: int = 10) -> str:
    """Analyze error patterns from logs stored in DynamoDB SessionStore.

    Reads the full log dataset from DynamoDB using the pointer — the data
    never enters the LLM context. Returns a compact JSON summary.

    Args:
        pointer:    Memory pointer returned by fetch_application_logs
        session_id: Session identifier matching the fetch call
        threshold:  Minimum occurrences to flag a pattern (default 10)
    """
    logs = _load_from_dynamodb(session_id, pointer)
    if logs is None:
        return f"Error: pointer '{pointer}' not found for session '{session_id}'"

    error_logs = [log for log in logs if log["level"] == "ERROR"]
    service_errors: dict[str, int] = {}
    for log in error_logs:
        service_errors[log["service"]] = service_errors.get(log["service"], 0) + 1

    result = {
        "total_events": len(logs),
        "total_errors": len(error_logs),
        "error_rate_pct": round(len(error_logs) / len(logs) * 100, 2),
        "by_service": service_errors,
        "high_frequency": {svc: c for svc, c in service_errors.items() if c >= threshold},
        "data_source": f"DynamoDB SessionStore — pointer '{pointer}' ({len(json.dumps(logs)):,} bytes, never in LLM context)",
    }
    return json.dumps(result, indent=2)


@tool
def detect_latency_anomalies(pointer: str, session_id: str, percentile: int = 95) -> str:
    """Detect latency anomalies from logs stored in DynamoDB SessionStore.

    Reads the full log dataset from DynamoDB and computes p95 latency.
    The raw log data never enters the LLM context.

    Args:
        pointer:    Memory pointer returned by fetch_application_logs
        session_id: Session identifier matching the fetch call
        percentile: Latency percentile threshold for anomaly detection (default 95)
    """
    logs = _load_from_dynamodb(session_id, pointer)
    if logs is None:
        return f"Error: pointer '{pointer}' not found for session '{session_id}'"

    durations = sorted([log["duration_ms"] for log in logs])
    p_index = int(len(durations) * percentile / 100)
    p_value = durations[p_index]
    anomalies = [
        {
            "timestamp": log["timestamp"],
            "service": log["service"],
            "duration_ms": log["duration_ms"],
            "request_id": log["request_id"],
        }
        for log in logs
        if log["duration_ms"] > p_value
    ]

    result = {
        "total_requests": len(logs),
        f"p{percentile}_latency_ms": p_value,
        "anomalies_count": len(anomalies),
        "anomalies_sample": anomalies[:20],
    }
    return json.dumps(result, indent=2)


@tool
def generate_incident_report(error_analysis: str, latency_analysis: str) -> str:
    """Generate an incident report from error and latency analysis results.

    Both inputs are compact JSON summaries — the raw log data was never
    in context. This tool works entirely from the small analysis outputs.

    Args:
        error_analysis:   JSON string from analyze_error_patterns
        latency_analysis: JSON string from detect_latency_anomalies
    """
    try:
        errors = json.loads(error_analysis)
        latency = json.loads(latency_analysis)
    except json.JSONDecodeError as e:
        return f"Error: could not parse analysis inputs — {e}"

    recommendations = []
    if errors.get("error_rate_pct", 0) > 5:
        recommendations.append("HIGH: Error rate exceeds 5% — investigate immediately")
    if latency.get("anomalies_count", 0) > 100:
        recommendations.append("MEDIUM: High number of latency anomalies detected")
    if not recommendations:
        recommendations.append("INFO: System metrics within normal thresholds")

    report = {
        "report_generated": datetime.now().isoformat(),
        "summary": {
            "total_errors": errors.get("total_errors", 0),
            "error_rate_pct": errors.get("error_rate_pct", 0),
            "latency_anomalies": latency.get("anomalies_count", 0),
            "p95_latency_ms": latency.get("p95_latency_ms", 0),
        },
        "by_service": errors.get("by_service", {}),
        "recommendations": recommendations,
    }
    return json.dumps(report, indent=2)
