import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, datetime
from copy import deepcopy

from transform.customer_event_transformer import transform_customer_events


def create_test_event(event_id, event_sequence, event_type, effective_at):
    customer_snapshot = {
        "customer_id": 19,
        "first_name": " Abdulwarith ",
        "last_name": " Olawepo ",
        "gender": "Male",
        "date_of_birth": date(2000, 6, 15),
        "phone_number": "08012345678",
        "email": " ABDULWARITH@GMAIL.COM ",
        "wallet_balance": 150000,
        "account_number": "0123456789",
        "account_status": "Active",
        "created_at": datetime(2020, 1, 1, 9, 15, 0)
    }

    event_metadata = {
        "event_id": event_id,
        "event_type": event_type,
        "event_sequence": event_sequence,
        "effective_at": effective_at,
        "recorded_at": datetime(2025, 6, 16, 10, 0, 0)
    }

    return {
        "customer_snapshot": customer_snapshot,
        "event_metadata": event_metadata
    }


def create_test_records():
    return [
        create_test_event(
            event_id=101,
            event_sequence=1,
            event_type="customer_insert",
            effective_at=datetime(2025, 6, 14, 10, 0, 0)
        ),
        create_test_event(
            event_id=102,
            event_sequence=2,
            event_type="customer_update",
            effective_at=datetime(2025, 6, 15, 10, 0, 0)
        )
    ]


# TEST 1: Empty input
def test_empty_input():
    actual = transform_customer_events([])

    assert actual == []

    print("PASS: Empty input")


# TEST 2: One input event produces one output event
def test_one_event_transformation():
    records = create_test_records()[:1]

    actual = transform_customer_events(records)

    assert len(actual) == 1

    assert "transformed_customer" in actual[0]
    assert "event_metadata" in actual[0]

    print("PASS: One event transformation")


# TEST 3: Customer snapshot cleaning and derived attributes
def test_customer_snapshot_transformation():
    records = create_test_records()[:1]

    actual = transform_customer_events(records)

    customer = actual[0]["transformed_customer"]

    assert customer["first_name"] == "Abdulwarith"
    assert customer["last_name"] == "Olawepo"
    assert customer["full_name"] == "Abdulwarith Olawepo"
    assert customer["customer_initials"] == "AO"

    assert customer["email"] == "abdulwarith@gmail.com"
    assert customer["email_domain"] == "gmail.com"

    assert customer["phone_number"] == "+2348012345678"
    assert customer["account_number"] == "0123456789"

    assert customer["wallet_balance"] == 150000.0
    assert customer["wallet_segment"] == "High Value"

    assert customer["account_status"] == "Active"

    print("PASS: Customer snapshot transformation")


# TEST 4: Historical age calculation
def test_historical_age_calculation():
    records = create_test_records()

    actual = transform_customer_events(records)

    first_customer = actual[0]["transformed_customer"]
    second_customer = actual[1]["transformed_customer"]

    # Customer turns 25 on 15 June 2025.
    assert first_customer["age"] == 24
    assert second_customer["age"] == 25

    print("PASS: Historical age calculation")


# TEST 5: Historical account tenure calculation
def test_historical_account_tenure():
    records = create_test_records()

    actual = transform_customer_events(records)

    first_customer = actual[0]["transformed_customer"]
    second_customer = actual[1]["transformed_customer"]

    assert first_customer["account_tenure_days"] == 1991
    assert second_customer["account_tenure_days"] == 1992

    print("PASS: Historical account tenure calculation")


# TEST 6: Event metadata preservation
def test_event_metadata_preservation():
    records = create_test_records()

    actual = transform_customer_events(records)

    for index, transformed_event in enumerate(actual):
        expected_metadata = records[index]["event_metadata"]

        assert transformed_event["event_metadata"] == expected_metadata

        assert len(transformed_event["event_metadata"]) == 5

    print("PASS: Event metadata preservation")


# TEST 7: Multiple events for the same customer
def test_multiple_events_same_customer():
    records = create_test_records()

    actual = transform_customer_events(records)

    assert len(actual) == 2

    first_customer = actual[0]["transformed_customer"]
    second_customer = actual[1]["transformed_customer"]

    assert first_customer["customer_id"] == 19
    assert second_customer["customer_id"] == 19

    assert actual[0]["event_metadata"]["event_id"] == 101
    assert actual[1]["event_metadata"]["event_id"] == 102

    print("PASS: Multiple events for the same customer")


# TEST 8: Input order preservation
def test_input_order_preservation():
    records = create_test_records()

    actual = transform_customer_events(records)

    expected_event_ids = [101, 102]

    actual_event_ids = [
        event["event_metadata"]["event_id"]
        for event in actual
    ]

    assert actual_event_ids == expected_event_ids

    print("PASS: Input order preservation")


# TEST 9: Input immutability
def test_input_immutability():
    records = create_test_records()

    original_records = deepcopy(records)

    transform_customer_events(records)

    assert records == original_records

    print("PASS: Input immutability")


# RUN ALL TESTS
if __name__ == "__main__":

    test_empty_input()
    test_one_event_transformation()
    test_customer_snapshot_transformation()
    test_historical_age_calculation()
    test_historical_account_tenure()
    test_event_metadata_preservation()
    test_multiple_events_same_customer()
    test_input_order_preservation()
    test_input_immutability()

    print("\nAll customer event transformation tests passed!")
