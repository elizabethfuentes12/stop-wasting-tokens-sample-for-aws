"""Lambda: analyze_error_patterns — reads logs from DynamoDB SessionStore.

Retrieves the full log dataset using the pointer and session_id, processes it
entirely inside the Lambda, and returns only a compact JSON summary to the agent.
The raw log data never enters the LLM context.
"""

import json
import os

import boto3

dynamodb = boto3.resource("dynamodb")
session_table = dynamodb.Table(os.environ["SESSION_STORE_TABLE"])


def handler(event, context):
    body = json.loads(event["body"]) if isinstance(event.get("body"), str) else event

    pointer = body.get("pointer", "")
    session_id = body.get("session_id", "default")
    threshold = int(body.get("threshold", 10))

    response = session_table.get_item(Key={"session_id": session_id, "pointer": pointer})
    item = response.get("Item")
    if not item:
        return {
            "statusCode": 404,
            "body": f"Error: pointer '{pointer}' not found for session '{session_id}'",
        }

    logs = json.loads(item["data"])
    error_logs = [log for log in logs if log["level"] == "ERROR"]

    service_errors: dict[str, int] = {}
    for log in error_logs:
        service_errors[log["service"]] = service_errors.get(log["service"], 0) + 1

    result = {
        "total_events": len(logs),
        "total_errors": len(error_logs),
        "error_rate_pct": round(len(error_logs) / len(logs) * 100, 2) if logs else 0,
        "by_service": service_errors,
        "high_frequency": {svc: c for svc, c in service_errors.items() if c >= threshold},
        "data_source": f"DynamoDB SessionStore — pointer '{pointer}' ({len(item['data']):,} bytes, never in LLM context)",
    }

    return {"statusCode": 200, "body": json.dumps(result, indent=2)}
