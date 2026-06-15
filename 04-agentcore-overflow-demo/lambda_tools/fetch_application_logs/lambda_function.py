"""Lambda: fetch_application_logs — generates logs and stores them in DynamoDB SessionStore.

The full log dataset NEVER enters the LLM context. The Lambda stores it in
DynamoDB and returns a short pointer string. Subsequent Lambdas resolve the
pointer from DynamoDB and process the full dataset directly.

This is the production equivalent of agent.state in demo 01. The key difference:
  demo 01: agent.state  — in-process RAM, one agent lifetime
  demo 04: DynamoDB     — external store, survives across Lambda invocations
"""

import json
import os
import secrets
import time
from datetime import datetime, timedelta

import boto3

dynamodb = boto3.resource("dynamodb")
session_table = dynamodb.Table(os.environ["SESSION_STORE_TABLE"])


def _generate_log_events(app_name: str, hours: int) -> list:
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
        if level == "ERROR":
            event["stack_trace"] = "\n".join(
                [f"  at module{j}.function{j}(file{j}.py:{secrets.randbelow(100) + 1})" for j in range(15)]
            )
        logs.append(event)
    return logs


def handler(event, context):
    body = json.loads(event["body"]) if isinstance(event.get("body"), str) else event

    app_name = body.get("app_name", "unknown-app")
    session_id = body.get("session_id", "default")
    hours = int(body.get("hours", 24))

    logs = _generate_log_events(app_name, hours)
    data_size = len(json.dumps(logs))
    pointer = f"logs-{app_name}"

    # Store in DynamoDB — NOT in the response body
    session_table.put_item(
        Item={
            "session_id": session_id,
            "pointer": pointer,
            "data": json.dumps(logs),
            "ttl": int(time.time()) + 3600,
        }
    )

    return {
        "statusCode": 200,
        "body": (
            f"Fetched {len(logs)} log events for '{app_name}' ({data_size:,} bytes). "
            f"Data stored in SessionStore at pointer: '{pointer}'. "
            f"Pass pointer='{pointer}' and session_id='{session_id}' to analysis tools."
        ),
    }
