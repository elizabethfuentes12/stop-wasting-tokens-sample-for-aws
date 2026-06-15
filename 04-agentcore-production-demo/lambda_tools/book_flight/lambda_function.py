"""Book a flight — returns clear SUCCESS/FAILED terminal states.

Clear terminal states prevent reasoning loops (demo 03 technique).
"""

import json
import os
import uuid

import boto3

_dynamodb = boto3.resource("dynamodb")
_flights = _dynamodb.Table(os.environ["FLIGHTS_TABLE"])
_bookings = _dynamodb.Table(os.environ["BOOKINGS_TABLE"])


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    flight_id = body.get("flight_id", "")
    passenger_name = body.get("passenger_name", "")
    passengers = body.get("passengers", 1)

    if not flight_id or not passenger_name:
        return {"statusCode": 400, "body": "ERROR: flight_id and passenger_name are required."}

    flight = _flights.get_item(Key={"flight_id": flight_id}).get("Item")
    if not flight:
        return {"statusCode": 404, "body": f"FAILED: Flight '{flight_id}' not found."}

    available = int(flight.get("available_seats", 0))
    if available < passengers:
        return {
            "statusCode": 409,
            "body": f"FAILED: Not enough seats on {flight['airline']} {flight_id}. "
            f"Available: {available}, requested: {passengers}.",
        }

    booking_id = f"BK-{uuid.uuid4().hex[:8].upper()}"
    total = int(flight["price"]) * passengers

    _bookings.put_item(
        Item={
            "booking_id": booking_id,
            "type": "flight",
            "reference_id": flight_id,
            "passenger_name": passenger_name,
            "passengers": passengers,
            "airline": flight["airline"],
            "route": f"{flight['origin']} -> {flight['destination']}",
            "departure": flight["departure"],
            "total_price": total,
            "status": "CONFIRMED",
        }
    )

    _flights.update_item(
        Key={"flight_id": flight_id},
        UpdateExpression="SET available_seats = available_seats - :n",
        ExpressionAttributeValues={":n": passengers},
    )

    return {
        "statusCode": 200,
        "body": (
            f"SUCCESS: Flight booked. Confirmation {booking_id}. "
            f"{flight['airline']} {flight['origin']} -> {flight['destination']} "
            f"for {passenger_name} ({passengers} passenger(s)). Total: ${total}."
        ),
    }
