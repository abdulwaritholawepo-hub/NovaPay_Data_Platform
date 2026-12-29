import logging
from datetime import datetime
import pytest
from transform.merchants_transformation import transform_merchants


@pytest.fixture
def valid_merchant():
    return {
        "merchant_id": 1,
        "merchant_name": "Nova Supermarket",
        "category": "Supermarket",
        "email": "nova@example.com",
        "phone_number": "08012345678",
        "city": "Lagos",
        "state": "Lagos",
        "account_number": "1234567890",
        "merchant_status": "Active",
        "created_at": datetime(2020, 1, 1)
    }


@pytest.fixture
def mock_validator(monkeypatch):

    def validator(data):
        return data

    monkeypatch.setattr(
        "transform.merchants_transformation.merchants_response_validator",
        validator
    )


def test_valid_merchant_is_transformed(
    valid_merchant,
    mock_validator
):

    result = transform_merchants([valid_merchant])

    assert len(result) == 1

    merchant = result[0]

    assert merchant["merchant_id"] == 1
    assert merchant["merchant_name"] == "Nova Supermarket"
    assert merchant["category"] == "Supermarket"
    assert merchant["segment"] == "Retail"
    assert merchant["email"] == "nova@example.com"
    assert merchant["email_domain"] == "example.com"
    assert merchant["duplicate_email"] == "Unique"
    assert merchant["phone_number"] == "+2348012345678"
    assert merchant["location"] == "Lagos, Lagos"
    assert merchant["merchant_status"] == "Active"
    assert merchant["is_active"] is True
    assert merchant["merchant_tenure_days"] >= 0
    assert merchant["tenure_category"] is not None


def test_missing_optional_fields_do_not_reject_merchant(
    valid_merchant,
    mock_validator
):

    valid_merchant.update({
        "category": None,
        "email": None,
        "phone_number": None,
        "city": None,
        "state": None
    })

    result = transform_merchants([valid_merchant])

    assert len(result) == 1

    merchant = result[0]

    assert merchant["category"] is None
    assert merchant["segment"] is None
    assert merchant["email"] is None
    assert merchant["email_domain"] is None
    assert merchant["duplicate_email"] is None
    assert merchant["phone_number"] is None
    assert merchant["city"] is None
    assert merchant["state"] is None
    assert merchant["location"] is None


def test_invalid_optional_fields_do_not_reject_merchant(
    valid_merchant,
    mock_validator
):

    valid_merchant.update({
        "category": "Unknown Category",
        "email": "invalid-email",
        "phone_number": "invalid-phone",
        "city": None,
        "state": None
    })

    result = transform_merchants([valid_merchant])

    assert len(result) == 1

    merchant = result[0]

    assert merchant["category"] is None
    assert merchant["segment"] is None
    assert merchant["email"] is None
    assert merchant["email_domain"] is None
    assert merchant["duplicate_email"] is None
    assert merchant["phone_number"] is None


def test_optional_field_quality_issues_are_logged(
    valid_merchant,
    mock_validator,
    caplog
):

    valid_merchant.update({
        "category": None,
        "email": None,
        "phone_number": None,
        "city": None,
        "state": None
    })

    with caplog.at_level(
        logging.WARNING,
        logger="transform.merchants_transformation"
    ):

        result = transform_merchants([valid_merchant])

    assert len(result) == 1

    expected_logged_fields = [
        "category",
        "segment",
        "email",
        "email_domain",
        "duplicate_email",
        "phone_number",
        "city",
        "state",
        "location"
    ]

    for field in expected_logged_fields:
        assert f"field={field}" in caplog.text


def test_duplicate_email_is_retained_and_flagged(
    valid_merchant,
    mock_validator
):

    second_merchant = valid_merchant.copy()

    second_merchant.update({
        "merchant_id": 2,
        "merchant_name": "Nova Transport",
        "category": "Transport",
        "account_number": "9876543210"
    })

    result = transform_merchants([
        valid_merchant,
        second_merchant
    ])

    assert len(result) == 2

    assert result[0]["duplicate_email"] == "Unique"
    assert result[1]["duplicate_email"] == "Duplicate"

    assert result[0]["email"] == result[1]["email"]


def test_duplicate_merchant_id_is_skipped(
    valid_merchant,
    mock_validator
):

    second_merchant = valid_merchant.copy()

    second_merchant.update({
        "merchant_name": "Another Merchant",
        "account_number": "9876543210"
    })

    result = transform_merchants([
        valid_merchant,
        second_merchant
    ])

    assert len(result) == 1
    assert result[0]["merchant_id"] == 1


def test_duplicate_account_number_is_skipped(
    valid_merchant,
    mock_validator
):

    second_merchant = valid_merchant.copy()

    second_merchant.update({
        "merchant_id": 2,
        "merchant_name": "Another Merchant"
    })

    result = transform_merchants([
        valid_merchant,
        second_merchant
    ])

    assert len(result) == 1
    assert result[0]["merchant_id"] == 1


# ---------------------------------------------------------
# Non-nullable Gold fields
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "field,value",
    [
        ("merchant_id", None),
        ("account_number", None)
    ]
)
def test_missing_non_nullable_fields_are_rejected(
    valid_merchant,
    mock_validator,
    field,
    value
):

    valid_merchant[field] = value

    result = transform_merchants([valid_merchant])

    assert result == []


def test_invalid_merchant_id_is_rejected(
    valid_merchant,
    mock_validator
):

    valid_merchant["merchant_id"] = -1

    result = transform_merchants([valid_merchant])

    assert result == []


def test_invalid_essential_account_number_is_rejected(
    valid_merchant,
    mock_validator
):

    valid_merchant["account_number"] = "12345"

    result = transform_merchants([valid_merchant])

    assert result == []


# ---------------------------------------------------------
# Nullable Gold fields
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "field,expected_fields",
    [
        (
            "merchant_name",
            ["merchant_name"]
        ),
        (
            "merchant_status",
            ["merchant_status", "is_active"]
        ),
        (
            "created_at",
            [
                "created_at",
                "merchant_tenure_days",
                "tenure_category"
            ]
        )
    ]
)
def test_missing_nullable_fields_do_not_reject_merchant(
    valid_merchant,
    mock_validator,
    field,
    expected_fields
):

    valid_merchant[field] = None

    result = transform_merchants([valid_merchant])

    assert len(result) == 1

    merchant = result[0]

    for output_field in expected_fields:
        assert merchant[output_field] is None


def test_invalid_merchant_status_does_not_reject_merchant(
    valid_merchant,
    mock_validator
):

    valid_merchant["merchant_status"] = "Unknown"

    result = transform_merchants([valid_merchant])

    assert len(result) == 1

    merchant = result[0]

    assert merchant["merchant_status"] is None
    assert merchant["is_active"] is None


def test_invalid_created_at_does_not_reject_merchant(
    valid_merchant,
    mock_validator
):

    valid_merchant["created_at"] = "not-a-date"

    result = transform_merchants([valid_merchant])

    assert len(result) == 1

    merchant = result[0]

    assert merchant["created_at"] is None
    assert merchant["merchant_tenure_days"] is None
    assert merchant["tenure_category"] is None


def test_inactive_merchant_is_transformed_correctly(
    valid_merchant,
    mock_validator
):

    valid_merchant["merchant_status"] = "Inactive"

    result = transform_merchants([valid_merchant])

    assert len(result) == 1
    assert result[0]["merchant_status"] == "Inactive"
    assert result[0]["is_active"] is False


def test_suspended_merchant_is_transformed_correctly(
    valid_merchant,
    mock_validator
):

    valid_merchant["merchant_status"] = "Suspended"

    result = transform_merchants([valid_merchant])

    assert len(result) == 1
    assert result[0]["merchant_status"] == "Suspended"
    assert result[0]["is_active"] is False


def test_output_uses_merchant_column_order(
    valid_merchant,
    mock_validator
):

    from transform.merchant_transformer_helper import (
        MERCHANT_COLUMN_ORDER
    )

    result = transform_merchants([valid_merchant])

    assert list(result[0].keys()) == MERCHANT_COLUMN_ORDER



