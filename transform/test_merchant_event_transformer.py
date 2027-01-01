from transform.merchant_transformer_helper import transform_merchant_tenure
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
from copy import deepcopy
from datetime import datetime, date

import pytest

from transform import merchant_event_transformer as transformer

# ---------------------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------------------

def make_merchant_event(
    merchant_id=1,
    event_id=100,
    event_sequence=1,
    merchant_name="Test Merchant",
    category="Retail",
    email="merchant@example.com",
    phone_number="08012345678",
    city="Lagos",
    state="Lagos",
    account_number="1234567890",
    merchant_status="Active",
    created_at=datetime(2024, 1, 1, 10, 0, 0),
    effective_at=datetime(2024, 6, 1, 10, 0, 0),
):
    return {
        "merchant_snapshot": {
            "merchant_id": merchant_id,
            "merchant_name": merchant_name,
            "category": category,
            "email": email,
            "phone_number": phone_number,
            "city": city,
            "state": state,
            "account_number": account_number,
            "merchant_status": merchant_status,
            "created_at": created_at,
        },
        "event_metadata": {
            "event_id": event_id,
            "event_type": "merchant_update",
            "event_sequence": event_sequence,
            "effective_at": effective_at,
            "recorded_at": datetime(2024, 6, 1, 10, 5, 0),
            "merchant_id": merchant_id,
        },
    }


@pytest.fixture
def deterministic_helpers(monkeypatch):
    """
    Isolate event-transformer behaviour from the individual
    merchant cleaning and derivation helper implementations.
    """

    monkeypatch.setattr(
        transformer,
        "cleaning_key_value",
        lambda key, value: value
    )

    monkeypatch.setattr(
        transformer,
        "transform_segment",
        lambda category: (
            "Retail Segment" if category == "Retail" else None
        )
    )

    monkeypatch.setattr(
        transformer,
        "transform_location",
        lambda city, state: (
            f"{city}, {state}"
            if city is not None and state is not None
            else None
        )
    )

    monkeypatch.setattr(
        transformer,
        "transform_is_active",
        lambda status: (
            True if status == "Active"
            else False if status == "Inactive"
            else None
        )
    )


# ---------------------------------------------------------------------
# TENURE CALCULATION TESTS
# ---------------------------------------------------------------------

def test_calculate_merchant_tenure_with_datetime_reference():
    created_at = datetime(2024, 1, 1)
    reference_date = datetime(2024, 6, 1)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days == 152
    assert category == "New"


def test_calculate_merchant_tenure_with_date_reference():
    created_at = datetime(2024, 1, 1)
    reference_date = date(2024, 6, 1)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days == 152
    assert category == "New"


def test_calculate_merchant_tenure_new_category_boundary():
    created_at = datetime(2024, 1, 1)
    reference_date = date(2024, 12, 31)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days == 365
    assert category == "Established"


def test_calculate_merchant_tenure_established_category_boundary():
    created_at = datetime(2021, 1, 1)
    reference_date = date(2023, 12, 31)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days == 1094
    assert category == "Established"


def test_calculate_merchant_tenure_experienced_category_boundary():
    created_at = datetime(2020, 1, 1)
    reference_date = date(2024, 12, 29)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days == 1824
    assert category == "Experienced"


def test_calculate_merchant_tenure_veteran_category():
    created_at = datetime(2019, 1, 1)
    reference_date = date(2025, 1, 1)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days > 1824
    assert category == "Veteran"


def test_calculate_merchant_tenure_rejects_future_creation_date():
    created_at = datetime(2025, 1, 1)
    reference_date = date(2024, 1, 1)

    days, category = transformer.transform_merchant_tenure(
        created_at,
        reference_date
    )

    assert days is None
    assert category is None


def test_calculate_merchant_tenure_rejects_none_created_at():
    days, category = transformer.transform_merchant_tenure(
        None,
        date(2024, 6, 1)
    )

    assert days is None
    assert category is None


def test_calculate_merchant_tenure_rejects_invalid_reference_date():
    days, category = transformer.transform_merchant_tenure(
        datetime(2024, 1, 1),
        "2024-06-01"
    )

    assert days is None
    assert category is None


# ---------------------------------------------------------------------
# EMAIL TRANSFORMATION TESTS
# ---------------------------------------------------------------------

def test_transform_event_email_returns_domain():
    seen_email_owners = {}

    email, domain, duplicate = transformer.transform_event_email(
        email="merchant@example.com",
        merchant_id=1,
        seen_email_owners=seen_email_owners
    )

    assert email == "merchant@example.com"
    assert domain == "example.com"
    assert duplicate == "Unique"
    assert seen_email_owners == {
        "merchant@example.com": 1
    }


def test_transform_event_email_identifies_different_merchant():
    seen_email_owners = {
        "merchant@example.com": 1
    }

    email, domain, duplicate = transformer.transform_event_email(
        email="merchant@example.com",
        merchant_id=2,
        seen_email_owners=seen_email_owners
    )

    assert email == "merchant@example.com"
    assert domain == "example.com"
    assert duplicate == "Duplicate"


def test_transform_event_email_same_merchant_is_not_duplicate():
    seen_email_owners = {
        "merchant@example.com": 1
    }

    email, domain, duplicate = transformer.transform_event_email(
        email="merchant@example.com",
        merchant_id=1,
        seen_email_owners=seen_email_owners
    )

    assert email == "merchant@example.com"
    assert domain == "example.com"
    assert duplicate == "Unique"


def test_transform_event_email_none_is_preserved():
    seen_email_owners = {}

    email, domain, duplicate = transformer.transform_event_email(
        email=None,
        merchant_id=1,
        seen_email_owners=seen_email_owners
    )

    assert email is None
    assert domain is None
    assert duplicate is None
    assert seen_email_owners == {}


# ---------------------------------------------------------------------
# MAIN TRANSFORMER TESTS
# ---------------------------------------------------------------------

def test_transform_empty_event_list(deterministic_helpers):
    result = transformer.transform_merchant_events([])

    assert result == []


def test_transform_single_merchant_event(deterministic_helpers):
    event = make_merchant_event()

    result = transformer.transform_merchant_events([event])

    assert len(result) == 1

    transformed_event = result[0]

    assert "transformed_merchant" in transformed_event
    assert "event_metadata" in transformed_event

    merchant = transformed_event["transformed_merchant"]

    assert merchant["merchant_id"] == 1
    assert merchant["merchant_name"] == "Test Merchant"
    assert merchant["account_number"] == "1234567890"
    assert merchant["email"] == "merchant@example.com"
    assert merchant["email_domain"] == "example.com"
    assert merchant["duplicate_email"] == "Unique"
    assert merchant["segment"] == "Retail Segment"
    assert merchant["location"] == "Lagos, Lagos"
    assert merchant["is_active"] is True


def test_transform_preserves_event_metadata(deterministic_helpers):
    event = make_merchant_event()

    result = transformer.transform_merchant_events([event])

    assert result[0]["event_metadata"] == event["event_metadata"]


def test_transform_uses_effective_at_for_historical_tenure(
    deterministic_helpers
):
    event = make_merchant_event(
        created_at=datetime(2020, 1, 1),
        effective_at=datetime(2021, 1, 1)
    )

    result = transformer.transform_merchant_events([event])

    merchant = result[0]["transformed_merchant"]

    assert merchant["merchant_tenure_days"] == 366
    assert merchant["tenure_category"] == "Established"


def test_transform_preserves_nullable_fields(deterministic_helpers):
    event = make_merchant_event(
        merchant_name=None,
        category=None,
        email=None,
        phone_number=None,
        city=None,
        state=None,
        merchant_status=None,
        created_at=None
    )

    result = transformer.transform_merchant_events([event])

    merchant = result[0]["transformed_merchant"]

    assert merchant["merchant_name"] is None
    assert merchant["category"] is None
    assert merchant["email"] is None
    assert merchant["email_domain"] is None
    assert merchant["duplicate_email"] is None
    assert merchant["phone_number"] is None
    assert merchant["city"] is None
    assert merchant["state"] is None
    assert merchant["location"] is None
    assert merchant["merchant_status"] is None
    assert merchant["is_active"] is None
    assert merchant["created_at"] is None
    assert merchant["merchant_tenure_days"] is None
    assert merchant["tenure_category"] is None


def test_transform_preserves_input_records(deterministic_helpers):
    event = make_merchant_event()
    original_event = deepcopy(event)

    transformer.transform_merchant_events([event])

    assert event == original_event


def test_transform_multiple_events(deterministic_helpers):
    events = [
        make_merchant_event(
            merchant_id=1,
            event_id=100,
            event_sequence=1
        ),
        make_merchant_event(
            merchant_id=2,
            event_id=101,
            event_sequence=1,
            merchant_name="Second Merchant",
            email="second@example.com"
        ),
    ]

    result = transformer.transform_merchant_events(events)

    assert len(result) == 2

    assert (
        result[0]["transformed_merchant"]["merchant_id"]
        == 1
    )

    assert (
        result[1]["transformed_merchant"]["merchant_id"]
        == 2
    )


def test_transform_repeated_events_for_same_merchant(
    deterministic_helpers
):
    events = [
        make_merchant_event(
            merchant_id=1,
            event_id=100,
            event_sequence=1
        ),
        make_merchant_event(
            merchant_id=1,
            event_id=101,
            event_sequence=2
        ),
    ]

    result = transformer.transform_merchant_events(events)

    assert len(result) == 2

    assert (
        result[0]["transformed_merchant"]["duplicate_email"]
        == "Unique"
    )

    assert (
        result[1]["transformed_merchant"]["duplicate_email"]
        == "Unique"
    )


def test_transform_identifies_duplicate_email_across_merchants(
    deterministic_helpers
):
    events = [
        make_merchant_event(
            merchant_id=1,
            event_id=100,
            email="shared@example.com"
        ),
        make_merchant_event(
            merchant_id=2,
            event_id=101,
            email="shared@example.com"
        ),
    ]

    result = transformer.transform_merchant_events(events)

    assert (
        result[0]["transformed_merchant"]["duplicate_email"]
        == "Unique"
    )

    assert (
        result[1]["transformed_merchant"]["duplicate_email"]
        == "Duplicate"
    )


def test_transform_output_follows_merchant_column_order(
    deterministic_helpers
):
    event = make_merchant_event()

    result = transformer.transform_merchant_events([event])

    merchant = result[0]["transformed_merchant"]

    assert list(merchant.keys()) == transformer.MERCHANT_COLUMN_ORDER


def test_transform_does_not_include_scd2_managed_columns(
    deterministic_helpers
):
    event = make_merchant_event()

    result = transformer.transform_merchant_events([event])

    merchant = result[0]["transformed_merchant"]

    assert "merchant_key" not in merchant
    assert "valid_from" not in merchant
    assert "valid_to" not in merchant
    assert "is_current" not in merchant


def test_transform_keeps_event_sequence_in_metadata(
    deterministic_helpers
):
    event = make_merchant_event(event_sequence=7)

    result = transformer.transform_merchant_events([event])

    assert result[0]["event_metadata"]["event_sequence"] == 7

    assert (
        "event_sequence"
        not in result[0]["transformed_merchant"]
    )


# ---------------------------------------------------------------------
# INVALID INPUT TESTS
# ---------------------------------------------------------------------

def test_transform_rejects_invalid_snapshot_structure():
    event = {
        "merchant_snapshot": None,
        "event_metadata": {
            "effective_at": datetime(2024, 6, 1)
        }
    }

    with pytest.raises(
        ValueError,
        match="Merchant event is missing a valid merchant_snapshot"
    ):
        transformer.transform_merchant_events([event])


def test_transform_rejects_invalid_metadata_structure():
    event = {
        "merchant_snapshot": {},
        "event_metadata": None
    }

    with pytest.raises(
        ValueError,
        match="Merchant event is missing valid event_metadata"
    ):
        transformer.transform_merchant_events([event])


def test_transform_rejects_invalid_effective_at(deterministic_helpers):
    event = make_merchant_event()

    event["event_metadata"]["effective_at"] = "2024-06-01"

    with pytest.raises(
        ValueError,
        match="invalid effective_at"
    ):
        transformer.transform_merchant_events([event])


def test_transform_rejects_none_merchant_id(deterministic_helpers):
    event = make_merchant_event(merchant_id=None)

    with pytest.raises(
        ValueError,
        match="invalid merchant_id"
    ):
        transformer.transform_merchant_events([event])


def test_transform_rejects_invalid_merchant_id(deterministic_helpers):
    event = make_merchant_event(merchant_id="INVALID")

    monkeypatch_value = transformer.INVALID_MERCHANT_ID

    # Simulate the cleaning helper identifying an invalid merchant ID.
    original_cleaner = transformer.cleaning_key_value

    def fake_cleaner(key, value):
        if key == "merchant_id":
            return monkeypatch_value

        return original_cleaner(key, value)

    # The test uses pytest's monkeypatch fixture through the
    # explicit fixture argument below.
    transformer.cleaning_key_value = fake_cleaner

    try:
        with pytest.raises(
            ValueError,
            match="invalid merchant_id"
        ):
            transformer.transform_merchant_events([event])
    finally:
        transformer.cleaning_key_value = original_cleaner


def test_transform_rejects_none_account_number(deterministic_helpers):
    event = make_merchant_event(account_number=None)

    with pytest.raises(
        ValueError,
        match="invalid account_number"
    ):
        transformer.transform_merchant_events([event])


def test_transform_rejects_invalid_account_number(deterministic_helpers):
    event = make_merchant_event(account_number="INVALID")

    original_cleaner = transformer.cleaning_key_value

    def fake_cleaner(key, value):
        if key == "account_number":
            return transformer.INVALID_ACCOUNT_NUMBER

        return value

    transformer.cleaning_key_value = fake_cleaner

    try:
        with pytest.raises(
            ValueError,
            match="invalid account_number"
        ):
            transformer.transform_merchant_events([event])
    finally:
        transformer.cleaning_key_value = original_cleaner
