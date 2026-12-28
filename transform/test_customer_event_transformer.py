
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
    assert transform_customer_events([]) == []


# TEST 2: One input event produces one output event
def test_one_event_transformation():
    records = create_test_records()[:1]

    actual = transform_customer_events(records)

    assert len(actual) == 1
    assert "transformed_customer" in actual[0]
    assert "event_metadata" in actual[0]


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


# TEST 4: Historical age calculation
def test_historical_age_calculation():
    actual = transform_customer_events(create_test_records())

    first_customer = actual[0]["transformed_customer"]
    second_customer = actual[1]["transformed_customer"]

    assert first_customer["age"] == 24
    assert second_customer["age"] == 25


# TEST 5: Historical account tenure calculation
def test_historical_account_tenure():
    actual = transform_customer_events(create_test_records())

    first_customer = actual[0]["transformed_customer"]
    second_customer = actual[1]["transformed_customer"]

    assert first_customer["account_tenure_days"] == 1991
    assert second_customer["account_tenure_days"] == 1992


# TEST 6: Event metadata preservation
def test_event_metadata_preservation():
    records = create_test_records()

    actual = transform_customer_events(records)

    for index, transformed_event in enumerate(actual):
        expected_metadata = records[index]["event_metadata"]

        assert transformed_event["event_metadata"] == expected_metadata
        assert len(transformed_event["event_metadata"]) == 5


# TEST 7: Multiple events for the same customer
def test_multiple_events_same_customer():
    actual = transform_customer_events(create_test_records())

    assert len(actual) == 2

    assert actual[0]["transformed_customer"]["customer_id"] == 19
    assert actual[1]["transformed_customer"]["customer_id"] == 19

    assert actual[0]["event_metadata"]["event_id"] == 101
    assert actual[1]["event_metadata"]["event_id"] == 102


# TEST 8: Input order preservation
def test_input_order_preservation():
    actual = transform_customer_events(create_test_records())

    actual_event_ids = [
        event["event_metadata"]["event_id"]
        for event in actual
    ]

    assert actual_event_ids == [101, 102]


# TEST 9: Input immutability
def test_input_immutability():
    records = create_test_records()
    original_records = deepcopy(records)

    transform_customer_events(records)

    assert records == original_records


# TEST 10: Optional email field quality
def test_optional_email_field_quality():
    for invalid_value in (None, "N/A"):
        records = create_test_records()[:1]
        records[0]["customer_snapshot"]["email"] = invalid_value

        actual = transform_customer_events(records)

        assert len(actual) == 1

        customer = actual[0]["transformed_customer"]

        assert customer["customer_id"] == 19
        assert customer["email"] is None
        assert customer["email_domain"] is None


# TEST 11: Optional date of birth field quality
def test_optional_date_of_birth_field_quality():
    for invalid_value in (None, "N/A"):
        records = create_test_records()[:1]
        records[0]["customer_snapshot"]["date_of_birth"] = invalid_value

        actual = transform_customer_events(records)

        assert len(actual) == 1

        customer = actual[0]["transformed_customer"]

        assert customer["customer_id"] == 19
        assert customer["date_of_birth"] is None
        assert customer["age"] == "Unknown"
        assert customer["is_adult"] is None
        assert customer["eligibility"] == "Not Eligible"
        assert customer["customer_segment"] == "Unknown"


# TEST 12: Optional gender field quality
def test_optional_gender_field_quality():
    for invalid_value in (None, "N/A"):
        records = create_test_records()[:1]
        records[0]["customer_snapshot"]["gender"] = invalid_value

        actual = transform_customer_events(records)

        assert len(actual) == 1

        customer = actual[0]["transformed_customer"]

        assert customer["customer_id"] == 19
        assert customer["gender"] is None


# TEST 13: Optional phone number field quality
def test_optional_phone_number_field_quality():
    for invalid_value in (None, "N/A"):
        records = create_test_records()[:1]
        records[0]["customer_snapshot"]["phone_number"] = invalid_value

        actual = transform_customer_events(records)

        assert len(actual) == 1

        customer = actual[0]["transformed_customer"]

        assert customer["customer_id"] == 19
        assert customer["phone_number"] is None


# TEST 14: Optional wallet balance field quality
def test_optional_wallet_balance_field_quality():
    for invalid_value in (None, "N/A"):
        records = create_test_records()[:1]
        records[0]["customer_snapshot"]["wallet_balance"] = invalid_value

        actual = transform_customer_events(records)

        assert len(actual) == 1

        customer = actual[0]["transformed_customer"]

        assert customer["customer_id"] == 19
        assert customer["wallet_balance"] is None
        assert customer["wallet_segment"] == "Unknown"
        assert customer["risk_level"] == "Unknown"
        assert customer["risk_flag"] == "Unknown"


# TEST 15: Invalid email normalization
def test_invalid_email_normalization():
    records = create_test_records()[:1]
    records[0]["customer_snapshot"]["email"] = "invalid-email"

    actual = transform_customer_events(records)

    assert len(actual) == 1

    customer = actual[0]["transformed_customer"]

    assert customer["email"] is None
    assert customer["email_domain"] is None


# TEST 16: Invalid date of birth normalization
def test_invalid_date_of_birth_normalization():
    records = create_test_records()[:1]
    records[0]["customer_snapshot"]["date_of_birth"] = "not-a-date"

    actual = transform_customer_events(records)

    assert len(actual) == 1

    customer = actual[0]["transformed_customer"]

    assert customer["date_of_birth"] is None
    assert customer["age"] == "Unknown"
    assert customer["is_adult"] is None
    assert customer["eligibility"] == "Not Eligible"
    assert customer["customer_segment"] == "Unknown"


# TEST 17: Invalid gender normalization
def test_invalid_gender_normalization():
    records = create_test_records()[:1]
    records[0]["customer_snapshot"]["gender"] = "Unknown Gender"

    actual = transform_customer_events(records)

    assert len(actual) == 1

    customer = actual[0]["transformed_customer"]

    assert customer["gender"] is None


# TEST 18: Invalid phone number normalization
def test_invalid_phone_number_normalization():
    records = create_test_records()[:1]
    records[0]["customer_snapshot"]["phone_number"] = "not-a-phone"

    actual = transform_customer_events(records)

    assert len(actual) == 1

    customer = actual[0]["transformed_customer"]

    assert customer["phone_number"] is None


# TEST 19: Invalid wallet balance normalization
def test_invalid_wallet_balance_normalization():
    invalid_values = ("not-a-number", -100)

    for invalid_value in invalid_values:
        records = create_test_records()[:1]
        records[0]["customer_snapshot"]["wallet_balance"] = invalid_value

        actual = transform_customer_events(records)

        assert len(actual) == 1

        customer = actual[0]["transformed_customer"]

        assert customer["wallet_balance"] is None
        assert customer["wallet_segment"] == "Unknown"
        assert customer["risk_level"] == "Unknown"
        assert customer["risk_flag"] == "Unknown"


# TEST 20: All optional fields missing together
def test_all_optional_fields_missing():
    records = create_test_records()[:1]

    optional_fields = [
        "email",
        "date_of_birth",
        "gender",
        "phone_number",
        "wallet_balance"
    ]

    for field in optional_fields:
        records[0]["customer_snapshot"][field] = None

    actual = transform_customer_events(records)

    assert len(actual) == 1

    customer = actual[0]["transformed_customer"]

    assert customer["customer_id"] == 19

    for field in optional_fields:
        assert customer[field] is None

    assert customer["age"] == "Unknown"
    assert customer["is_adult"] is None
    assert customer["eligibility"] == "Not Eligible"
    assert customer["customer_segment"] == "Unknown"

    assert customer["account_tenure_days"] == 1991
    assert customer["customer_lifetime_stage"] == "Veteran Customer"

    assert customer["email_domain"] is None
    assert customer["wallet_segment"] == "Unknown"
    assert customer["risk_level"] == "Unknown"
    assert customer["risk_flag"] == "Unknown"


# TEST 21: Missing DOB does not prevent account tenure calculation
def test_missing_dob_preserves_account_tenure():
    records = create_test_records()[:1]
    records[0]["customer_snapshot"]["date_of_birth"] = None

    actual = transform_customer_events(records)

    customer = actual[0]["transformed_customer"]

    assert customer["date_of_birth"] is None
    assert customer["age"] == "Unknown"
    assert customer["account_tenure_days"] == 1991
    assert customer["customer_lifetime_stage"] == "Veteran Customer"


# TEST 22: Missing wallet balance does not affect customer retention
def test_missing_wallet_balance_preserves_customer():
    records = create_test_records()[:1]
    records[0]["customer_snapshot"]["wallet_balance"] = None

    actual = transform_customer_events(records)

    assert len(actual) == 1

    customer = actual[0]["transformed_customer"]

    assert customer["customer_id"] == 19
    assert customer["first_name"] == "Abdulwarith"
    assert customer["last_name"] == "Olawepo"
    assert customer["wallet_balance"] is None
    assert customer["wallet_segment"] == "Unknown"
    assert customer["risk_level"] == "Unknown"
    assert customer["risk_flag"] == "Unknown"


# TEST 23: Missing optional fields preserve event metadata
def test_missing_optional_fields_preserve_event_metadata():
    records = create_test_records()[:1]
    expected_metadata = deepcopy(records[0]["event_metadata"])

    for field in (
        "email",
        "date_of_birth",
        "gender",
        "phone_number",
        "wallet_balance"
    ):
        records[0]["customer_snapshot"][field] = None

    actual = transform_customer_events(records)

    assert len(actual) == 1
    assert actual[0]["event_metadata"] == expected_metadata


# TEST 24: Optional field failures do not modify input records
def test_optional_field_failures_preserve_input():
    records = create_test_records()

    records[0]["customer_snapshot"]["email"] = "N/A"
    records[0]["customer_snapshot"]["date_of_birth"] = None
    records[0]["customer_snapshot"]["gender"] = "N/A"
    records[0]["customer_snapshot"]["phone_number"] = None
    records[0]["customer_snapshot"]["wallet_balance"] = "N/A"

    original_records = deepcopy(records)

    transform_customer_events(records)

    assert records == original_records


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
    test_optional_email_field_quality()
    test_optional_date_of_birth_field_quality()
    test_optional_gender_field_quality()
    test_optional_phone_number_field_quality()
    test_optional_wallet_balance_field_quality()
    test_invalid_email_normalization()
    test_invalid_date_of_birth_normalization()
    test_invalid_gender_normalization()
    test_invalid_phone_number_normalization()
    test_invalid_wallet_balance_normalization()
    test_all_optional_fields_missing()
    test_missing_dob_preserves_account_tenure()
    test_missing_wallet_balance_preserves_customer()
    test_missing_optional_fields_preserve_event_metadata()
    test_optional_field_failures_preserve_input()

    print("\nAll customer event transformation tests passed!")
