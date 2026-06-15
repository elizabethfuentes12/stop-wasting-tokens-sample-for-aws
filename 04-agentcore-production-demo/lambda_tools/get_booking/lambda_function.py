"""Get booking details by ID."""

import json
import os

import boto3

_dynamodb = boto3.resource("dynamodb")
_bookings = _dynamodb.Table(os.environ["BOOKINGS_TABLE"])


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    booking_id = body.get("booking_id", "")
    if not booking_id:
        return {"statusCode": 400, "body": "ERROR: booking_id is required."}

    item = _bookings.get_item(Key={"booking_id": booking_id}).get("Item")
    if not item:
        return {"statusCode": 404, "body": f"FAILED: Booking '{booking_id}' not found."}

    if item.get("type") == "flight":
        return {
            "statusCode": 200,
            "body": (
                f"Booking {item['booking_id']} ({item['status']}): "
                f"{item['airline']} {item['route']} on {item['departure']} "
                f"for {item['passenger_name']} ({item['passengers']} pax). "
                f"Total: ${item['total_price']}."
            ),
        }

    return {
        "statusCode": 200,
        "body": (
            f"Booking {item['booking_id']} ({item['status']}): "
            f"{item['hotel_name']} ({item['city']}) "
            f"{item['check_in']} to {item['check_out']} ({item['nights']} nights) "
            f"for {item['guest_name']} ({item['guests']} guests). "
            f"Total: ${item['total_price']}."
        ),
    }
