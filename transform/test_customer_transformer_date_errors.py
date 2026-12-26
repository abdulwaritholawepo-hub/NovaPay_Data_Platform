import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import logging
import pytest

from transform import customer_transformer as transformer


@pytest.fixture
def valid_customer():
    return {
        "customer_id": 101,
        "first_name": "John",
        "last_name": "Doe",
        "phone_number": "08012345678",
        "email": "john.doe@example.com",
        "account_number": "1234567890",
        "created_at": "2024-01-15T10:30:00",
        "date_of_birth": "1990-05-20",
        "gender": "Male",
        "wallet_balance": 0.0,
        "account_status": "Active",
    }


@pytest.fixture(autouse=True)
def bypass_response_validator(monkeypatch):
    """
    Isolate transformer tests from response-validator behaviour.
    """
    monkeypatch.setattr(
        transformer,
        "customer_response_validator",
        lambda data: data
    )


def test_valid_customer_with_valid_dates(
    valid_customer,
    caplog
):
    caplog.set_level(logging.INFO)

    result = transformer.transform_customers(
        customer_data=[valid_customer]
    )

    assert len(result) == 1
    assert result[0]["customer_id"] == 101

    assert (
        "total=1 | successful=1 | skipped=0"
        in caplog.text
    )


@pytest.mark.parametrize(
    "date_field, invalid_date",
    [
        ("created_at", "15-01-2024"),
        ("date_of_birth", "20-05-1990"),
    ]
)
def test_invalid_source_date_is_skipped(
    valid_customer,
    date_field,
    invalid_date,
    caplog
):
    caplog.set_level(logging.INFO)

    valid_customer[date_field] = invalid_date

    result = transformer.transform_customers(
        customer_data=[valid_customer]
    )

    assert result == []

    assert (
        "total=1 | successful=0 | skipped=1"
        in caplog.text
    )

    assert f"field={date_field}" in caplog.text


@pytest.mark.parametrize(
    "date_field, invalid_date",
    [
        ("created_at", "15-01-2024"),
        ("date_of_birth", "20-05-1990"),
    ]
)
def test_valid_customer_after_invalid_date_customer_is_transformed(
    valid_customer,
    date_field,
    invalid_date,
    caplog
):
    caplog.set_level(logging.INFO)

    invalid_customer = valid_customer.copy()
    invalid_customer["customer_id"] = 101
    invalid_customer["account_number"] = "1111111111"
    invalid_customer["email"] = "invalid@example.com"
    invalid_customer[date_field] = invalid_date

    next_valid_customer = valid_customer.copy()
    next_valid_customer["customer_id"] = 102
    next_valid_customer["account_number"] = "2222222222"
    next_valid_customer["email"] = "valid@example.com"

    result = transformer.transform_customers(
        customer_data=[
            invalid_customer,
            next_valid_customer
        ]
    )

    assert len(result) == 1
    assert result[0]["customer_id"] == 102

    assert (
        "total=2 | successful=1 | skipped=1"
        in caplog.text
    )

    assert f"field={date_field}" in caplog.text
