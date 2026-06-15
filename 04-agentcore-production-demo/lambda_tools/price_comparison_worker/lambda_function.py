"""Async worker that performs the actual price comparison.

Invoked asynchronously by start_price_comparison Lambda.
Simulates a slow external API call (multiple providers), then writes results to DynamoDB.
"""

import json
import os
import time

import boto3

_dynamodb = boto3.resource("dynamodb")
_jobs = _dynamodb.Table(os.environ["ASYNC_JOBS_TABLE"])
_flights = _dynamodb.Table(os.environ["FLIGHTS_TABLE"])


def handler(event, context):
    job_id = event.get("job_id", "")
    origin = event.get("origin", "").lower()
    destination = event.get("destination", "").lower()

    if not job_id:
        return

    try:
        # Simulate slow external API calls to multiple providers
        time.sleep(8)

        # Query actual flight data
        response = _flights.scan()
        flights = response.get("Items", [])

        matches = []
        for f in flights:
            if origin and origin not in f.get("origin", "").lower():
                continue
            if destination and destination not in f.get("destination", "").lower():
                continue
            matches.append(f)

        if not matches:
            result = f"No flights found from {origin} to {destination}."
        else:
            matches.sort(key=lambda x: int(x.get("price", 0)))
            lines = [f"Price comparison: {len(matches)} flights found\n"]
            lines.append(f"{'Airline':<20} {'Price':>8} {'Duration':>10} {'Stops':>6}")
            lines.append("-" * 50)
            for f in matches:
                lines.append(
                    f"{f['airline']:<20} ${f['price']:>7} {f['duration_hours']:>8.1f}h {f['stops']:>5}"
                )
            lines.append(f"\nBest price: {matches[0]['airline']} at ${matches[0]['price']}")
            result = "\n".join(lines)

        _jobs.update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :s, #r = :r",
            ExpressionAttributeNames={"#s": "status", "#r": "result"},
            ExpressionAttributeValues={":s": "COMPLETED", ":r": result},
        )

    except Exception as e:
        _jobs.update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :s, #e = :e",
            ExpressionAttributeNames={"#s": "status", "#e": "error"},
            ExpressionAttributeValues={":s": "FAILED", ":e": str(e)},
        )
