"""Search hotels — returns verbose results to demonstrate context overflow.

The large, detailed response triggers MemoryPointerHook in the optimized agent.
"""

import json
import os

import boto3

_dynamodb = boto3.resource("dynamodb")
_hotels = _dynamodb.Table(os.environ["HOTELS_TABLE"])


def handler(event, context):
    body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event

    city = body.get("city", "").lower()
    country = body.get("country", "").lower()
    max_price = body.get("max_price", 0)
    min_stars = body.get("min_stars", 0)

    if not any([city, country]):
        return {"statusCode": 400, "body": "ERROR: Provide at least city or country."}

    response = _hotels.scan()
    hotels = response.get("Items", [])

    matches = []
    for h in hotels:
        if city and city not in h.get("city", "").lower():
            continue
        if country and country not in h.get("country", "").lower():
            continue
        if max_price and int(h.get("price_per_night", 0)) > int(max_price):
            continue
        if min_stars and int(h.get("stars", 0)) < int(min_stars):
            continue
        matches.append(h)

    if not matches:
        return {"statusCode": 200, "body": f"No hotels found in '{city or country}'."}

    lines = [f"Found {len(matches)} hotels:\n"]
    for h in matches:
        lines.append(f"--- {h['name']} ({h['hotel_id']}) ---")
        lines.append(f"  City: {h['city']}, {h['country']}")
        lines.append(f"  Stars: {'*' * int(h['stars'])} ({h['stars']}-star)")
        lines.append(f"  Price: ${h['price_per_night']}/night")
        lines.append(f"  Amenities: {h.get('amenities', 'N/A')}")
        lines.append(f"  Description: {h.get('description', 'N/A')}")
        lines.append(f"  Available Rooms: {h['available_rooms']}")
        if int(h["available_rooms"]) == 0:
            lines.append("  ** SOLD OUT **")
        lines.append("")

    return {"statusCode": 200, "body": "\n".join(lines)}
