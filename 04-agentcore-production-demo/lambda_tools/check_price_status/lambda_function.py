"""Check async price comparison job status (demo 02 technique).

Reads from DynamoDB AsyncJobs table. Returns PROCESSING or COMPLETED with results.
"""

import json
import os

import boto3

_dynamodb = boto3.resource("dynamodb")
_jobs = _dynamodb.Table(os.environ["ASYNC_JOBS_TABLE"])


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    job_id = body.get("job_id", "")
    if not job_id:
        return {"statusCode": 400, "body": "ERROR: job_id is required."}

    item = _jobs.get_item(Key={"job_id": job_id}).get("Item")
    if not item:
        return {"statusCode": 404, "body": f"FAILED: Job '{job_id}' not found."}

    if item["status"] == "PROCESSING":
        return {
            "statusCode": 200,
            "body": f"PROCESSING: Job {job_id} is still running. Try again in a few seconds.",
        }

    if item["status"] == "COMPLETED":
        return {
            "statusCode": 200,
            "body": f"COMPLETED: {item.get('result', 'No result available.')}",
        }

    return {
        "statusCode": 200,
        "body": f"Job {job_id} status: {item['status']}. {item.get('error', '')}",
    }
