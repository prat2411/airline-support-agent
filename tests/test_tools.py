"""Each tool: found, not found and bad input."""

import re

import pytest

import db
import tools


def read_one(sql, *values):
    with db.connect() as connection:
        return connection.execute(sql, values).fetchone()


def test_ticket_price_found_in_any_letter_case():
    answer = tools.get_ticket_price(" london ")
    assert "$650" in answer
    assert "ZZ101" in answer


def test_ticket_price_not_found_lists_cities():
    answer = tools.get_ticket_price("Atlantis")
    assert "No fare found" in answer
    assert "Paris" in answer


def test_ticket_price_empty_city():
    assert "provide a destination" in tools.get_ticket_price("  ")


def test_flight_status_found():
    assert "Delayed by 45 minutes" in tools.check_flight_status("zz 102")


@pytest.mark.parametrize("flight_no", ["ZZ999", "", None])
def test_flight_status_not_found(flight_no):
    assert "No flight found" in tools.check_flight_status(flight_no)


def test_book_flight_saves_booking():
    answer = tools.book_flight("Asha Rao", "ZZ101", 2)
    booking_ref = re.search(r"BK-[0-9A-F]{6}", answer).group()
    row = read_one("SELECT * FROM bookings WHERE booking_ref = ?", booking_ref)
    assert (row["name"], row["flight_no"], row["passengers"]) == ("Asha Rao", "ZZ101", 2)
    assert row["status"] == "Confirmed"
    assert "$1300" in answer  # 2 x 650


@pytest.mark.parametrize(
    "name, flight_no, passengers, expected",
    [
        ("", "ZZ101", 1, "passenger name"),
        ("Asha", "ZZ999", 1, "No flight found"),
        ("Asha", "ZZ101", 0, "between 1 and 9"),
        ("Asha", "ZZ101", 10, "between 1 and 9"),
        ("Asha", "ZZ101", "two", "whole number"),
        ("Asha", "ZZ104", 1, "Cancelled"),
        ("Asha", "ZZ108", 1, "Departed"),
    ],
)
def test_book_flight_rejects_bad_input(name, flight_no, passengers, expected):
    before = read_one("SELECT COUNT(*) FROM bookings")[0]
    assert expected in tools.book_flight(name, flight_no, passengers)
    assert read_one("SELECT COUNT(*) FROM bookings")[0] == before


def test_cancel_booking_updates_status_and_explains_refund():
    answer = tools.cancel_booking("bk-demo01")
    assert "now cancelled" in answer
    assert "24 hours" in answer
    row = read_one("SELECT status FROM bookings WHERE booking_ref = 'BK-DEMO01'")
    assert row["status"] == "Cancelled"


def test_cancel_booking_already_cancelled():
    assert "already cancelled" in tools.cancel_booking("BK-DEMO02")


@pytest.mark.parametrize("booking_ref", ["BK-NOPE", "", None])
def test_cancel_booking_not_found(booking_ref):
    assert "No booking found" in tools.cancel_booking(booking_ref)


def test_baggage_policy_found():
    assert "23 kg" in tools.get_baggage_policy("Economy")


@pytest.mark.parametrize("cabin_class", ["rooftop", "", None])
def test_baggage_policy_unknown_class(cabin_class):
    assert "Unknown cabin class" in tools.get_baggage_policy(cabin_class)


def test_support_case_reference_comes_from_row_id():
    first = tools.create_support_case("refund", "Same text")
    second = tools.create_support_case("Lost Baggage", "Same text")
    assert "AS-00001" in first
    assert "AS-00002" in second
    row = read_one("SELECT * FROM support_cases WHERE id = 2")
    assert (row["case_ref"], row["type"]) == ("AS-00002", "lost_baggage")


def test_support_case_bad_input():
    assert "Unknown case type" in tools.create_support_case("pizza", "Hungry")
    assert "short summary" in tools.create_support_case("refund", " ")


def test_every_tool_has_a_schema():
    names = [schema["function"]["name"] for schema in tools.TOOL_SCHEMAS]
    assert names == list(tools.TOOL_REGISTRY)
    assert len(names) == 6
