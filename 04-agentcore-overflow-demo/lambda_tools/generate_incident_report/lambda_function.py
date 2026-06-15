"""Lambda: generate_incident_report — combines error and latency analysis summaries.

Both inputs are small JSON summaries from previous Lambdas.
The raw log data was never passed through the LLM context at any point.
"""

import json
from datetime import datetime


def handler(event, context):
    body = json.loads(event["body"]) if isinstance(event.get("body"), str) else event

    error_analysis = body.get("error_analysis", "{}")
    latency_analysis = body.get("latency_analysis", "{}")

    try:
        errors = json.loads(error_analysis) if isinstance(error_analysis, str) else error_analysis
        latency = json.loads(latency_analysis) if isinstance(latency_analysis, str) else latency_analysis
    except json.JSONDecodeError as e:
        return {"statusCode": 400, "body": f"Error: could not parse inputs — {e}"}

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

    return {"statusCode": 200, "body": json.dumps(report, indent=2)}
