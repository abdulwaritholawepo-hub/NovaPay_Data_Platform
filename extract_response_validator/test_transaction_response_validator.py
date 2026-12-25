import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest
from unittest.mock import patch

from extract_response_validator.transaction_response_validator import (
    transaction_response_validator,
)


@pytest.fixture
def valid_transaction():
    return {
        "transaction_id": 1,
        "sender_id": 10,
        "receiver_id": 20,
        "receiver_type": "customer",
        "amount": 5000.00,
        "currency": "NGN",
        "payment_method": "card",
        "transaction_category": "transfer",
        "transaction_direction": "debit",
        "status": "successful",
        "reference_number": "NVP123456",
        "narration": "Customer transfer",
        "created_at": "2026-01-01T10:00:00",
    }


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_valid_transaction_response(mock_extractor, valid_transaction):
    mock_extractor.return_value = [valid_transaction]

    result = transaction_response_validator()

    assert result == [valid_transaction]
    mock_extractor.assert_called_once()


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_nullable_narration_accepts_none(
    mock_extractor, valid_transaction
):
    valid_transaction["narration"] = None
    mock_extractor.return_value = [valid_transaction]

    result = transaction_response_validator()

    assert result == [valid_transaction]


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_nullable_narration_rejects_empty_string(
    mock_extractor, valid_transaction
):
    valid_transaction["narration"] = ""
    mock_extractor.return_value = [valid_transaction]

    with pytest.raises(ValueError):
        transaction_response_validator()


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_missing_required_field(mock_extractor, valid_transaction):
    valid_transaction.pop("reference_number")
    mock_extractor.return_value = [valid_transaction]

    with pytest.raises(ValueError):
        transaction_response_validator()


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_null_non_nullable_field(mock_extractor, valid_transaction):
    valid_transaction["status"] = None
    mock_extractor.return_value = [valid_transaction]

    with pytest.raises(ValueError):
        transaction_response_validator()


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_empty_response(mock_extractor):
    mock_extractor.return_value = []

    with pytest.raises(ValueError):
        transaction_response_validator()


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_extractor_returns_non_list(mock_extractor):
    mock_extractor.return_value = {"transaction_id": 1}

    with pytest.raises(TypeError):
        transaction_response_validator()


@patch("extract_response_validator.transaction_response_validator.extract_transactions")
def test_transaction_record_is_not_dictionary(mock_extractor):
    mock_extractor.return_value = ["invalid record"]

    with pytest.raises(TypeError):
        transaction_response_validator()
