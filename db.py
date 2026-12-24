import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "airline.db"

TABLES = """
CREATE TABLE IF NOT EXISTS fares (
    city TEXT PRIMARY KEY,
    price INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS flights (
    flight_no TEXT PRIMARY KEY,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    date TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    booking_ref TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    flight_no TEXT NOT NULL REFERENCES flights (flight_no),
    passengers INTEGER NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS support_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_ref TEXT,
    type TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

FARES = [
    ("London", 650),
    ("Paris", 750),
    ("Tokyo", 1200),
    ("Sydney", 1500),
    ("New York", 1000),
    ("Dubai", 400),
    ("Singapore", 500),
    ("Mumbai", 90),
]

FLIGHTS = [
    ("ZZ101", "Delhi", "London", 3, "On time"),
    ("ZZ102", "Delhi", "Paris", 2, "Delayed by 45 minutes"),
    ("ZZ103", "Delhi", "Tokyo", 5, "On time"),
    ("ZZ104", "Delhi", "Dubai", 1, "Cancelled"),
    ("ZZ105", "Mumbai", "Singapore", 4, "On time"),
    ("ZZ106", "Mumbai", "New York", 6, "On time"),
    ("ZZ107", "Delhi", "Mumbai", 2, "On time"),
    ("ZZ108", "Mumbai", "Sydney", 0, "Departed"),
]

BOOKINGS = [
    ("BK-DEMO01", "Test Passenger One", "ZZ101", 2, "Confirmed"),
    ("BK-DEMO02", "Test Passenger Two", "ZZ103", 1, "Cancelled"),
]


@contextmanager
def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db():
    today = date.today()
    flights = [
        (flight_no, origin, destination, (today + timedelta(days=days)).isoformat(), status)
        for flight_no, origin, destination, days, status in FLIGHTS
    ]
    with connect() as connection:
        connection.executescript(TABLES)
        connection.executemany("INSERT OR IGNORE INTO fares VALUES (?, ?)", FARES)
        connection.executemany("INSERT OR REPLACE INTO flights VALUES (?, ?, ?, ?, ?)", flights)
        connection.executemany("INSERT OR IGNORE INTO bookings VALUES (?, ?, ?, ?, ?)", BOOKINGS)
