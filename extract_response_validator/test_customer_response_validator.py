import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest
from unittest.mock import patch

from extract_response_validator.customer_response_validator import (
    customer_response_validator,
)


@pytest.fixture
def valid_customer():
    return {
        "customer_id": 1,
        "first_name": "John",
        "last_name": "Doe",
        "phone_number": "08012345678",
        "email": "john@example.com",
        "created_at": "2026-01-01T10:00:00",
        "date_of_birth": "1995-05-10",
        "gender": "Male",
        "wallet_balance": 5000.00,
        "account_number": "1234567890",
        "account_status": "Active",
    }


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_valid_customer_response(mock_extractor, valid_customer):
    mock_extractor.return_value = [valid_customer]

    result = customer_response_validator()

    assert result == [valid_customer]
    mock_extractor.assert_called_once()


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_customer_missing_required_field(mock_extractor, valid_customer):
    valid_customer.pop("email")
    mock_extractor.return_value = [valid_customer]

    with pytest.raises(ValueError):
        customer_response_validator()


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_customer_null_non_nullable_field(mock_extractor, valid_customer):
    valid_customer["account_status"] = None
    mock_extractor.return_value = [valid_customer]

    with pytest.raises(ValueError):
        customer_response_validator()


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_customer_empty_non_nullable_field(mock_extractor, valid_customer):
    valid_customer["first_name"] = ""
    mock_extractor.return_value = [valid_customer]

    with pytest.raises(ValueError):
        customer_response_validator()


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_customer_empty_response(mock_extractor):
    mock_extractor.return_value = []

    with pytest.raises(ValueError):
        customer_response_validator()


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_customer_extractor_returns_non_list(mock_extractor):
    mock_extractor.return_value = {"customer_id": 1}

    with pytest.raises(TypeError):
        customer_response_validator()


@patch("extract_response_validator.customer_response_validator.extract_customers")
def test_customer_record_is_not_dictionary(mock_extractor):
    mock_extractor.return_value = ["invalid record"]

    with pytest.raises(TypeError):
        customer_response_validator()
