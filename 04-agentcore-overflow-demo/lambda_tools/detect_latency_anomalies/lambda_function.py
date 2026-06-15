"""Lambda: detect_latency_anomalies — reads logs from DynamoDB SessionStore.

Computes p95 latency and identifies anomalous requests from the full log dataset.
Returns a compact summary — the raw data never enters the LLM context.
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
    percentile = int(body.get("percentile", 95))

    response = session_table.get_item(Key={"session_id": session_id, "pointer": pointer})
    item = response.get("Item")
    if not item:
        return {
            "statusCode": 404,
            "body": f"Error: pointer '{pointer}' not found for session '{session_id}'",
        }

    logs = json.loads(item["data"])
    durations = sorted([log["duration_ms"] for log in logs])
    p_index = int(len(durations) * percentile / 100)
    p_value = durations[p_index] if durations else 0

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

    return {"statusCode": 200, "body": json.dumps(result, indent=2)}
