"""The 6 tools the agent can use, plus the JSON schemas that describe them to the model.

Every tool returns a plain sentence. Bad input and "not found" also return a
sentence instead of raising an error, so the model can explain it to the customer.
"""

import secrets
from datetime import datetime, timezone

from db import connect

MAX_PASSENGERS = 9

REFUND_RULE = (
    "Refund rule: full refund if you cancel at least 24 hours before departure, "
    "otherwise only taxes are refunded. Refunds take 5 to 7 working days."
)

BAGGAGE_POLICY = {
    "economy": "1 cabin bag up to 7 kg and 1 checked bag up to 23 kg",
    "premium economy": "1 cabin bag up to 10 kg and 2 checked bags up to 23 kg each",
    "business": "2 cabin bags up to 7 kg each and 2 checked bags up to 32 kg each",
}

CASE_TYPES = ["refund", "complaint", "lost_baggage", "accessibility"]


def get_ticket_price(destination_city):
    """Return the fare to a city and the flights that go there."""
    city = str(destination_city).strip()
    if not city:
        return "Please provide a destination city."
    with connect() as connection:
        # COLLATE NOCASE makes "london" match "London".
        fare = connection.execute(
            "SELECT city, price FROM fares WHERE city = ? COLLATE NOCASE", (city,)
        ).fetchone()
        flights = connection.execute(
            "SELECT * FROM flights WHERE destination = ? COLLATE NOCASE ORDER BY date", (city,)
        ).fetchall()
        all_cities = connection.execute("SELECT city FROM fares ORDER BY city").fetchall()
    if fare is None:
        available = ", ".join(row["city"] for row in all_cities)
        return f"No fare found for {city}. We fly to: {available}."
    # Listing the flights here lets a customer continue with "book it".
    flight_text = "; ".join(
        f"{row['flight_no']} from {row['origin']} on {row['date']} ({row['status']})"
        for row in flights
    )
    return f"The fare to {fare['city']} is ${fare['price']} per passenger. Flights: {flight_text}."


def check_flight_status(flight_no):
    """Return the route, date and status of a flight."""
    flight = _find_flight(flight_no)
    if flight is None:
        return f"No flight found with number {flight_no}."
    return (
        f"Flight {flight['flight_no']} from {flight['origin']} to {flight['destination']} "
        f"on {flight['date']}: {flight['status']}."
    )


def book_flight(name, flight_no, passengers):
    """Save a booking and return its reference."""
    name = str(name).strip()
    if not name:
        return "Please provide the passenger name."
    try:
        passengers = int(passengers)
    except (TypeError, ValueError):
        return "The number of passengers must be a whole number."
    if not 1 <= passengers <= MAX_PASSENGERS:
        return f"The number of passengers must be between 1 and {MAX_PASSENGERS}."
    flight = _find_flight(flight_no)
    if flight is None:
        return f"No flight found with number {flight_no}."
    if flight["status"] in ("Cancelled", "Departed"):
        return f"Flight {flight['flight_no']} cannot be booked. Its status is: {flight['status']}."

    # Random, not 1, 2, 3..., so nobody can guess and cancel another person's booking.
    booking_ref = f"BK-{secrets.token_hex(3).upper()}"
    with connect() as connection:
        fare = connection.execute(
            "SELECT price FROM fares WHERE city = ?", (flight["destination"],)
        ).fetchone()
        connection.execute(
            "INSERT INTO bookings VALUES (?, ?, ?, ?, 'Confirmed')",
            (booking_ref, name, flight["flight_no"], passengers),
        )
    # The total is calculated here because models can make mistakes in arithmetic.
    return (
        f"Booking confirmed. Reference: {booking_ref}. {name}, flight {flight['flight_no']} "
        f"from {flight['origin']} to {flight['destination']} on {flight['date']}, "
        f"{passengers} passenger(s), total ${fare['price'] * passengers}."
    )


def cancel_booking(booking_ref):
    """Mark a booking as cancelled and explain the refund rule."""
    booking_ref = str(booking_ref).strip().upper()
    with connect() as connection:
        booking = connection.execute(
            "SELECT status FROM bookings WHERE booking_ref = ?", (booking_ref,)
        ).fetchone()
        if booking is None:
            return f"No booking found with reference {booking_ref}."
        if booking["status"] == "Cancelled":
            return f"Booking {booking_ref} was already cancelled. {REFUND_RULE}"
        connection.execute(
            "UPDATE bookings SET status = 'Cancelled' WHERE booking_ref = ?", (booking_ref,)
        )
    return f"Booking {booking_ref} is now cancelled. {REFUND_RULE}"


def get_baggage_policy(cabin_class):
    """Return the baggage allowance for a cabin class."""
    cabin = str(cabin_class).strip().lower().replace("_", " ")
    if cabin not in BAGGAGE_POLICY:
        return f"Unknown cabin class. Choose one of: {', '.join(BAGGAGE_POLICY)}."
    return f"Baggage allowance in {cabin}: {BAGGAGE_POLICY[cabin]}."


def create_support_case(case_type, summary):
    """Save a support case and return its reference."""
    case_type = str(case_type).strip().lower().replace(" ", "_")
    summary = str(summary).strip()
    if case_type not in CASE_TYPES:
        return f"Unknown case type. Choose one of: {', '.join(CASE_TYPES)}."
    if not summary:
        return "Please provide a short summary of the problem."
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as connection:
        cursor = connection.execute(
            "INSERT INTO support_cases (type, summary, created_at) VALUES (?, ?, ?)",
            (case_type, summary, created_at),
        )
        # The reference comes from the row id, so it is unique and never changes.
        case_ref = f"AS-{cursor.lastrowid:05d}"
        connection.execute(
            "UPDATE support_cases SET case_ref = ? WHERE id = ?", (case_ref, cursor.lastrowid)
        )
    return f"Support case opened for {case_type.replace('_', ' ')}. Reference: {case_ref}."


def _find_flight(flight_no):
    """Find a flight, accepting input like "zz 101"."""
    flight_no = str(flight_no).replace(" ", "").upper()
    with connect() as connection:
        return connection.execute(
            "SELECT * FROM flights WHERE flight_no = ?", (flight_no,)
        ).fetchone()


TOOL_REGISTRY = {
    "get_ticket_price": get_ticket_price,
    "check_flight_status": check_flight_status,
    "book_flight": book_flight,
    "cancel_booking": cancel_booking,
    "get_baggage_policy": get_baggage_policy,
    "create_support_case": create_support_case,
}


def _schema(name, description, properties):
    """Build one tool schema in the format Groq expects. All parameters are required."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
            },
        },
    }


TOOL_SCHEMAS = [
    _schema(
        "get_ticket_price",
        "Get the fare to a destination city and the flights that go there.",
        {"destination_city": {"type": "string", "description": "City name, e.g. London"}},
    ),
    _schema(
        "check_flight_status",
        "Get the route, date and current status of a flight.",
        {"flight_no": {"type": "string", "description": "Flight number, e.g. ZZ101"}},
    ),
    _schema(
        "book_flight",
        "Book a flight. Only call this when the customer has given all the details.",
        {
            "name": {"type": "string", "description": "Name of the main passenger"},
            "flight_no": {"type": "string", "description": "Flight number, e.g. ZZ101"},
            "passengers": {"type": "integer", "description": "Number of passengers, 1 to 9"},
        },
    ),
    _schema(
        "cancel_booking",
        "Cancel an existing booking and get the refund rule.",
        {"booking_ref": {"type": "string", "description": "Booking reference, e.g. BK-1A2B3C"}},
    ),
    _schema(
        "get_baggage_policy",
        "Get the cabin and checked baggage allowance for a cabin class.",
        {"cabin_class": {"type": "string", "enum": list(BAGGAGE_POLICY)}},
    ),
    _schema(
        "create_support_case",
        "Open a support case for a refund, complaint, lost baggage or accessibility request.",
        {
            "case_type": {"type": "string", "enum": CASE_TYPES},
            "summary": {"type": "string", "description": "One sentence about the problem"},
        },
    ),
]
