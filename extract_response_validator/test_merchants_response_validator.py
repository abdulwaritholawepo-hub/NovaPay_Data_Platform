import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest
from unittest.mock import patch

from extract_response_validator.merchants_response_validator import (
    merchants_response_validator,
)


@pytest.fixture
def valid_merchant():
    return {
        "merchant_id": 1,
        "merchant_name": "Nova Store",
        "category": "Retail",
        "email": "store@example.com",
        "phone_number": "08012345678",
        "city": "Lagos",
        "state": "Lagos",
        "account_number": "1234567890",
        "merchant_status": "Active",
        "created_at": "2026-01-01T10:00:00",
    }


@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_valid_merchant_response(mock_extractor, valid_merchant):
    mock_extractor.return_value = [valid_merchant]

    result = merchants_response_validator()

    assert result == [valid_merchant]
    mock_extractor.assert_called_once()


@pytest.mark.parametrize("field", ["category", "city", "state"])
@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_nullable_fields_accept_none(
    mock_extractor, valid_merchant, field
):
    valid_merchant[field] = None
    mock_extractor.return_value = [valid_merchant]

    result = merchants_response_validator()

    assert result == [valid_merchant]


@pytest.mark.parametrize("field", ["category", "city", "state"])
@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_nullable_fields_reject_empty_string(
    mock_extractor, valid_merchant, field
):
    valid_merchant[field] = ""
    mock_extractor.return_value = [valid_merchant]

    with pytest.raises(ValueError):
        merchants_response_validator()


@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_missing_required_field(mock_extractor, valid_merchant):
    valid_merchant.pop("merchant_name")
    mock_extractor.return_value = [valid_merchant]

    with pytest.raises(ValueError):
        merchants_response_validator()


@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_null_non_nullable_field(mock_extractor, valid_merchant):
    valid_merchant["merchant_status"] = None
    mock_extractor.return_value = [valid_merchant]

    with pytest.raises(ValueError):
        merchants_response_validator()


@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_empty_response(mock_extractor):
    mock_extractor.return_value = []

    with pytest.raises(ValueError):
        merchants_response_validator()


@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_extractor_returns_non_list(mock_extractor):
    mock_extractor.return_value = {"merchant_id": 1}

    with pytest.raises(TypeError):
        merchants_response_validator()


@patch("extract_response_validator.merchants_response_validator.extract_merchants")
def test_merchant_record_is_not_dictionary(mock_extractor):
    mock_extractor.return_value = ["invalid record"]

    with pytest.raises(TypeError):
        merchants_response_validator()
