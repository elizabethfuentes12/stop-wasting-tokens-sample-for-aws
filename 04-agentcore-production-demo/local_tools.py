"""Local Strands @tool versions for notebook testing.

Two sets of tools:
- Naive tools: return raw verbose data, sync price comparison (12s sleep)
- Optimized tools: same data but agent uses hooks to compress + async pattern

Both sets use the same DynamoDB tables seeded by seed_data.py.
"""

import json
import random
import time
import uuid
from datetime import datetime

from strands import tool

from config import (
    ASYNC_JOBS_TABLE,
    BOOKINGS_TABLE,
    FLIGHTS_TABLE,
    HOTELS_TABLE,
    get_dynamodb_resource,
)

_dynamodb = get_dynamodb_resource()
_flights = _dynamodb.Table(FLIGHTS_TABLE)
_hotels = _dynamodb.Table(HOTELS_TABLE)
_bookings = _dynamodb.Table(BOOKINGS_TABLE)
_jobs = _dynamodb.Table(ASYNC_JOBS_TABLE)


# ---------------------------------------------------------------------------
# Search tools (shared — verbose results trigger MemoryPointerHook)
# ---------------------------------------------------------------------------


@tool
def search_flights(origin: str = "", destination: str = "", max_price: int = 0) -> str:
    """Search for available flights between cities.

    Args:
        origin: Origin city name (e.g., 'New York', 'Paris')
        destination: Destination city name (e.g., 'Paris', 'Tokyo')
        max_price: Maximum ticket price in USD
    """
    if not any([origin, destination]):
        return "ERROR: Provide at least origin or destination."

    response = _flights.scan()
    flights = response.get("Items", [])

    matches = []
    for f in flights:
        if origin and origin.lower() not in f.get("origin", "").lower():
            continue
        if destination and destination.lower() not in f.get("destination", "").lower():
            continue
        if max_price and int(f.get("price", 0)) > max_price:
            continue
        matches.append(f)

    if not matches:
        return f"No flights found from '{origin}' to '{destination}'."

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
    return "\n".join(lines)


@tool
def search_hotels(
    city: str = "", country: str = "", max_price: int = 0, min_stars: int = 0
) -> str:
    """Search for available hotels in a city or country.

    Args:
        city: City name (e.g., 'Paris', 'Tokyo')
        country: Country name (e.g., 'France', 'Japan')
        max_price: Maximum price per night in USD
        min_stars: Minimum star rating (1-5)
    """
    if not any([city, country]):
        return "ERROR: Provide at least city or country."

    response = _hotels.scan()
    hotels = response.get("Items", [])

    matches = []
    for h in hotels:
        if city and city.lower() not in h.get("city", "").lower():
            continue
        if country and country.lower() not in h.get("country", "").lower():
            continue
        if max_price and int(h.get("price_per_night", 0)) > max_price:
            continue
        if min_stars and int(h.get("stars", 0)) < min_stars:
            continue
        matches.append(h)

    if not matches:
        return f"No hotels found in '{city or country}'."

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
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Naive-only tool: sync price comparison (slow, demonstrates timeout problem)
# ---------------------------------------------------------------------------


@tool
def compare_prices_sync(origin: str, destination: str) -> str:
    """Compare prices across multiple providers (slow — takes 12+ seconds).

    Args:
        origin: Origin city name
        destination: Destination city name
    """
    time.sleep(12)  # Simulate slow external API calls

    response = _flights.scan()
    flights = response.get("Items", [])

    matches = [
        f
        for f in flights
        if origin.lower() in f.get("origin", "").lower()
        and destination.lower() in f.get("destination", "").lower()
    ]

    if not matches:
        return f"No flights found from {origin} to {destination}."

    matches.sort(key=lambda x: int(x.get("price", 0)))
    lines = [f"Price comparison: {len(matches)} flights found\n"]
    lines.append(f"{'Airline':<20} {'Price':>8} {'Duration':>10} {'Stops':>6}")
    lines.append("-" * 50)
    for f in matches:
        lines.append(
            f"{f['airline']:<20} ${f['price']:>7} {f['duration_hours']:>8.1f}h {f['stops']:>5}"
        )
    lines.append(f"\nBest price: {matches[0]['airline']} at ${matches[0]['price']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Optimized tools: async price comparison (demo 02 technique)
# ---------------------------------------------------------------------------

_local_jobs: dict = {}


@tool
def start_price_comparison(origin: str, destination: str) -> str:
    """Start async price comparison. Returns job ID immediately.

    Args:
        origin: Origin city name
        destination: Destination city name
    """
    job_id = f"JOB-{uuid.uuid4().hex[:8].upper()}"
    _local_jobs[job_id] = {"status": "PROCESSING", "origin": origin, "destination": destination}

    # Simulate async: store result immediately (in production, a worker Lambda does this)
    response = _flights.scan()
    flights = response.get("Items", [])

    matches = [
        f
        for f in flights
        if origin.lower() in f.get("origin", "").lower()
        and destination.lower() in f.get("destination", "").lower()
    ]

    if matches:
        matches.sort(key=lambda x: int(x.get("price", 0)))
        lines = [f"Price comparison: {len(matches)} flights found\n"]
        lines.append(f"{'Airline':<20} {'Price':>8} {'Duration':>10} {'Stops':>6}")
        lines.append("-" * 50)
        for f in matches:
            lines.append(
                f"{f['airline']:<20} ${f['price']:>7} {f['duration_hours']:>8.1f}h {f['stops']:>5}"
            )
        lines.append(f"\nBest price: {matches[0]['airline']} at ${matches[0]['price']}")
        _local_jobs[job_id]["result"] = "\n".join(lines)
    else:
        _local_jobs[job_id]["result"] = f"No flights found from {origin} to {destination}."

    _local_jobs[job_id]["status"] = "COMPLETED"

    return (
        f"JOB_STARTED: {job_id} — Price comparison is running in the background. "
        f"Use check_price_status with job_id='{job_id}' to get results."
    )


@tool
def check_price_status(job_id: str) -> str:
    """Check status of async price comparison job.

    Args:
        job_id: Job ID from start_price_comparison
    """
    job = _local_jobs.get(job_id)
    if not job:
        return f"FAILED: Job '{job_id}' not found."

    if job["status"] == "PROCESSING":
        return f"PROCESSING: Job {job_id} is still running. Try again in a few seconds."

    return f"COMPLETED: {job.get('result', 'No result available.')}"


# ---------------------------------------------------------------------------
# Booking tools (shared — clear SUCCESS/FAILED terminal states)
# ---------------------------------------------------------------------------


@tool
def book_flight(flight_id: str, passenger_name: str, passengers: int = 1) -> str:
    """Book a flight. Returns SUCCESS or FAILED.

    Args:
        flight_id: Flight ID from search results (e.g., 'FL-NYC-PAR-001')
        passenger_name: Full name of the passenger
        passengers: Number of passengers (default: 1)
    """
    flight = _flights.get_item(Key={"flight_id": flight_id}).get("Item")
    if not flight:
        return f"FAILED: Flight '{flight_id}' not found."

    available = int(flight.get("available_seats", 0))
    if available < passengers:
        return (
            f"FAILED: Not enough seats on {flight['airline']} {flight_id}. "
            f"Available: {available}, requested: {passengers}."
        )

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

    return (
        f"SUCCESS: Flight booked. Confirmation {booking_id}. "
        f"{flight['airline']} {flight['origin']} -> {flight['destination']} "
        f"for {passenger_name} ({passengers} passenger(s)). Total: ${total}."
    )


@tool
def book_hotel(
    hotel_id: str,
    guest_name: str,
    check_in: str,
    check_out: str,
    guests: int = 1,
) -> str:
    """Book a hotel room. Returns SUCCESS or FAILED.

    Args:
        hotel_id: Hotel ID from search results (e.g., 'grand-hotel-paris')
        guest_name: Full name of the guest
        check_in: Check-in date (YYYY-MM-DD)
        check_out: Check-out date (YYYY-MM-DD)
        guests: Number of guests (default: 1)
    """
    hotel = _hotels.get_item(Key={"hotel_id": hotel_id}).get("Item")
    if not hotel:
        return f"FAILED: Hotel '{hotel_id}' not found."

    if int(hotel.get("available_rooms", 0)) <= 0:
        return f"FAILED: No rooms available at {hotel['name']}. Hotel is sold out."

    ci = datetime.fromisoformat(check_in)
    co = datetime.fromisoformat(check_out)
    nights = (co - ci).days
    if nights <= 0:
        return "FAILED: Check-out must be after check-in."

    booking_id = f"BK-{uuid.uuid4().hex[:8].upper()}"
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

    return (
        f"SUCCESS: Hotel booked. Confirmation {booking_id}. "
        f"{hotel['name']} ({hotel['city']}) for {guest_name}, "
        f"{nights} night(s), {guests} guest(s). Total: ${total}."
    )


@tool
def get_booking(booking_id: str) -> str:
    """Get details of an existing booking by confirmation ID.

    Args:
        booking_id: Booking confirmation ID (e.g., 'BK-A1B2C3D4')
    """
    item = _bookings.get_item(Key={"booking_id": booking_id}).get("Item")
    if not item:
        return f"FAILED: Booking '{booking_id}' not found."

    if item.get("type") == "flight":
        return (
            f"Booking {item['booking_id']} ({item['status']}): "
            f"{item['airline']} {item['route']} on {item['departure']} "
            f"for {item['passenger_name']} ({item['passengers']} pax). "
            f"Total: ${item['total_price']}."
        )

    return (
        f"Booking {item['booking_id']} ({item['status']}): "
        f"{item['hotel_name']} ({item['city']}) "
        f"{item['check_in']} to {item['check_out']} ({item['nights']} nights) "
        f"for {item['guest_name']} ({item['guests']} guests). "
        f"Total: ${item['total_price']}."
    )


# ---------------------------------------------------------------------------
# Tool groups for notebook testing
# ---------------------------------------------------------------------------

# Part 1 (naive): all search/booking tools + sync price comparison
NAIVE_TOOLS = [search_flights, search_hotels, compare_prices_sync, book_flight, book_hotel, get_booking]

# Part 2 (optimized): all search/booking tools + async price comparison
OPTIMIZED_TOOLS = [
    search_flights,
    search_hotels,
    start_price_comparison,
    check_price_status,
    book_flight,
    book_hotel,
    get_booking,
]
