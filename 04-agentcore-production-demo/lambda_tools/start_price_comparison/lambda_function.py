"""Start async price comparison — returns job ID immediately (demo 02 technique).

Creates a job record in DynamoDB and asynchronously invokes a worker Lambda.
The agent receives the job ID in <1 second instead of waiting 12+ seconds.
"""

import json
import os
import uuid
from datetime import datetime

import boto3

_dynamodb = boto3.resource("dynamodb")
_jobs = _dynamodb.Table(os.environ["ASYNC_JOBS_TABLE"])
_lambda = boto3.client("lambda")


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    origin = body.get("origin", "")
    destination = body.get("destination", "")

    if not origin or not destination:
        return {"statusCode": 400, "body": "ERROR: origin and destination are required."}

    job_id = f"JOB-{uuid.uuid4().hex[:8].upper()}"

    _jobs.put_item(
        Item={
            "job_id": job_id,
            "status": "PROCESSING",
            "origin": origin,
            "destination": destination,
            "created_at": datetime.now().isoformat(),
        }
    )

    # Invoke worker Lambda asynchronously
    worker_arn = os.environ.get("PRICE_WORKER_FUNCTION_ARN", "")
    if worker_arn:
        _lambda.invoke(
            FunctionName=worker_arn,
            InvocationType="Event",  # Async invocation
            Payload=json.dumps({"job_id": job_id, "origin": origin, "destination": destination}),
        )

    return {
        "statusCode": 200,
        "body": (
            f"JOB_STARTED: {job_id} — Price comparison for {origin} to {destination} "
            f"is running in the background. Use check_price_status with job_id='{job_id}' "
            f"to get results."
        ),
    }
