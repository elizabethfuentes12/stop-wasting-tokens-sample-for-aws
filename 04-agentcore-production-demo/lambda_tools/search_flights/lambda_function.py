"""Search flights — returns verbose results to demonstrate context overflow.

The large, detailed response triggers MemoryPointerHook in the optimized agent.
The naive agent receives the full result in its context window.
"""

import json
import os

import boto3

_dynamodb = boto3.resource("dynamodb")
_flights = _dynamodb.Table(os.environ["FLIGHTS_TABLE"])


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    origin = body.get("origin", "").lower()
    destination = body.get("destination", "").lower()
    max_price = body.get("max_price", 0)

    if not any([origin, destination]):
        return {"statusCode": 400, "body": "ERROR: Provide at least origin or destination."}

    response = _flights.scan()
    flights = response.get("Items", [])

    matches = []
    for f in flights:
        if origin and origin not in f.get("origin", "").lower():
            continue
        if destination and destination not in f.get("destination", "").lower():
            continue
        if max_price and int(f.get("price", 0)) > int(max_price):
            continue
        matches.append(f)

    if not matches:
        return {"statusCode": 200, "body": f"No flights found from '{origin}' to '{destination}'."}

    # Intentionally verbose formatting — each flight includes all fields
    lines = [f"Found {len(matches)} flights:\n"]
    for f in matches:
        lines.append(f"--- {f['airline']} ({f['flight_id']}) ---")
        lines.append(f"  Route: {f['origin']} -> {f['destination']}")
        lines.append(f"  Departure: {f['departure']}")
        lines.append(f"  Arrival: {f['arrival']}")
        lines.append(f"  Duration: {f['duration_hours']} hours")
        lines.append(f"  Price: ${f['price']} ({f['class']})")
        lines.append(f"  Stops: {f['stops']}")
        if f.get("stopover"):
            lines.append(f"  Stopover: {f['stopover']}")
        lines.append(f"  Aircraft: {f['aircraft']}")
        lines.append(f"  Baggage: {f['baggage']}")
        lines.append(f"  Meal: {f['meal']}")
        lines.append(f"  WiFi: {'Yes' if f.get('wifi') else 'No'}")
        lines.append(f"  Seat Pitch: {f['seat_pitch']}")
        lines.append(f"  Available Seats: {f['available_seats']}")
        lines.append("")

    return {"statusCode": 200, "body": "\n".join(lines)}
