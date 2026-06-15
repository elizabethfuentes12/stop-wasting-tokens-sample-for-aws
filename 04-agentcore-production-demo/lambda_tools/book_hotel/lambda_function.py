"""Book a hotel — returns clear SUCCESS/FAILED terminal states.

Clear terminal states prevent reasoning loops (demo 03 technique).
"""

import json
import os
import uuid

import boto3

_dynamodb = boto3.resource("dynamodb")
_hotels = _dynamodb.Table(os.environ["HOTELS_TABLE"])
_bookings = _dynamodb.Table(os.environ["BOOKINGS_TABLE"])


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    hotel_id = body.get("hotel_id", "")
    guest_name = body.get("guest_name", "")
    check_in = body.get("check_in", "")
    check_out = body.get("check_out", "")
    guests = body.get("guests", 1)

    if not all([hotel_id, guest_name, check_in, check_out]):
        return {
            "statusCode": 400,
            "body": "ERROR: hotel_id, guest_name, check_in, and check_out are required.",
        }

    hotel = _hotels.get_item(Key={"hotel_id": hotel_id}).get("Item")
    if not hotel:
        return {"statusCode": 404, "body": f"FAILED: Hotel '{hotel_id}' not found."}

    if int(hotel.get("available_rooms", 0)) <= 0:
        return {
            "statusCode": 409,
            "body": f"FAILED: No rooms available at {hotel['name']}. Hotel is sold out.",
        }

    booking_id = f"BK-{uuid.uuid4().hex[:8].upper()}"

    from datetime import datetime

    ci = datetime.fromisoformat(check_in)
    co = datetime.fromisoformat(check_out)
    nights = (co - ci).days
    if nights <= 0:
        return {"statusCode": 400, "body": "FAILED: Check-out must be after check-in."}

    total = int(hotel["price_per_night"]) * nights

    _bookings.put_item(
        Item={
            "booking_id": booking_id,
            "type": "hotel",
            "reference_id": hotel_id,
            "guest_name": guest_name,
            "check_in": check_in,
            "check_out": check_out,
            "nights": nights,
            "guests": guests,
            "hotel_name": hotel["name"],
            "city": hotel["city"],
            "total_price": total,
            "status": "CONFIRMED",
        }
    )

    _hotels.update_item(
        Key={"hotel_id": hotel_id},
        UpdateExpression="SET available_rooms = available_rooms - :one",
        ExpressionAttributeValues={":one": 1},
    )

    return {
        "statusCode": 200,
        "body": (
            f"SUCCESS: Hotel booked. Confirmation {booking_id}. "
            f"{hotel['name']} ({hotel['city']}) for {guest_name}, "
            f"{nights} night(s), {guests} guest(s). Total: ${total}."
        ),
    }
