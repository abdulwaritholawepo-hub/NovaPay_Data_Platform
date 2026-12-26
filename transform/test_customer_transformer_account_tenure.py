
import sys
import os
from datetime import date, timedelta

import pytest

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

import transform.customer_transformer as transformer

from transform.customer_transformer_helper import (
    INVALID_ACCOUNT_DATE,
)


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
def mock_customer_validator(monkeypatch):
    monkeypatch.setattr(
        transformer,
        "customer_response_validator",
        lambda data: data
    )


def test_valid_account_tenure_produces_successful_record(
    valid_customer,
    caplog
):
    result = transformer.transform_customers(
        customer_data=[valid_customer]
    )

    assert len(result) == 1

    customer = result[0]

    assert customer["customer_id"] == 101
    assert isinstance(customer["account_tenure_days"], int)
    assert customer["account_tenure_days"] >= 0
    assert customer["customer_lifetime_stage"] != "Unknown"

    assert "Transformation completed" in caplog.text
    assert "total=1 | successful=1 | skipped=0" in caplog.text


def test_future_created_at_is_skipped(
    valid_customer,
    caplog
):
    future_date = date.today() + timedelta(days=1)

    valid_customer["created_at"] = (
        future_date.strftime("%Y-%m-%d") + "T10:30:00"
    )

    result = transformer.transform_customers(
        customer_data=[valid_customer]
    )

    assert result == []

    assert "invalid/missing account_tenure_days" in caplog.text
    assert "total=1 | successful=0 | skipped=1" in caplog.text


def test_created_at_before_date_of_birth_is_skipped(
    valid_customer,
    caplog
):
    valid_customer["created_at"] = "1989-01-01T10:30:00"

    result = transformer.transform_customers(
        customer_data=[valid_customer]
    )

    assert result == []

    assert "invalid/missing account_tenure_days" in caplog.text
    assert "total=1 | successful=0 | skipped=1" in caplog.text


def test_invalid_tenure_does_not_reserve_customer_id_or_account_number(
    valid_customer,
    caplog
):
    invalid_customer = valid_customer.copy()

    future_date = date.today() + timedelta(days=1)

    invalid_customer["created_at"] = (
        future_date.strftime("%Y-%m-%d") + "T10:30:00"
    )

    valid_customer["customer_id"] = invalid_customer["customer_id"]
    valid_customer["account_number"] = invalid_customer["account_number"]

    result = transformer.transform_customers(
        customer_data=[
            invalid_customer,
            valid_customer
        ]
    )

    assert len(result) == 1

    assert result[0]["customer_id"] == 101
    assert result[0]["account_number"] == "1234567890"

    assert "invalid/missing account_tenure_days" in caplog.text
    assert "duplicate customer_id" not in caplog.text
    assert "duplicate account_number" not in caplog.text

    assert "total=2 | successful=1 | skipped=1" in caplog.text


def test_valid_record_after_invalid_tenure_record_is_processed(
    valid_customer,
    caplog
):
    invalid_customer = valid_customer.copy()

    future_date = date.today() + timedelta(days=1)

    invalid_customer["created_at"] = (
        future_date.strftime("%Y-%m-%d") + "T10:30:00"
    )

    valid_customer["customer_id"] = 102
    valid_customer["account_number"] = "9876543210"

    result = transformer.transform_customers(
        customer_data=[
            invalid_customer,
            valid_customer
        ]
    )

    assert len(result) == 1
    assert result[0]["customer_id"] == 102

    assert "total=2 | successful=1 | skipped=1" in caplog.text
