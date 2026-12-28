
from unittest.mock import patch

import pytest

from transform.merchants_transformation import transform_merchants


@pytest.fixture
def valid_merchant():
    return {
        "merchant_id": 1,
        "merchant_name": "Shoprite Ikeja",
        "category": "Supermarket",
        "email": "shoprite@example.com",
        "phone_number": "+2348012345678",
        "city": "Ikeja",
        "state": "Lagos",
        "account_number": "1234567890",
        "merchant_status": "Active",
        "created_at": "2024-01-15T10:30:00",
    }


@patch("transform.merchants_transformation.merchants_response_validator")
def test_supplied_data_is_passed_to_response_validator(
    mock_validator,
    valid_merchant,
):
    mock_validator.return_value = [valid_merchant]

    transform_merchants(merchant_data=[valid_merchant])

    mock_validator.assert_called_once_with(
        data=[valid_merchant]
    )


@patch("transform.merchants_transformation.merchants_response_validator")
def test_invalid_supplied_data_is_rejected_by_response_validator(
    mock_validator,
    valid_merchant,
):
    mock_validator.side_effect = ValueError(
        "Invalid merchant response"
    )

    with pytest.raises(
        ValueError,
        match="Invalid merchant response",
    ):
        transform_merchants(merchant_data=[valid_merchant])

    mock_validator.assert_called_once_with(
        data=[valid_merchant]
    )


@patch("transform.merchants_transformation.merchants_response_validator")
def test_validated_data_is_used_for_transformation(
    mock_validator,
    valid_merchant,
):
    validated_merchant = valid_merchant.copy()
    validated_merchant["merchant_name"] = "Validated Merchant"

    mock_validator.return_value = [validated_merchant]

    result = transform_merchants(
        merchant_data=[valid_merchant]
    )

    mock_validator.assert_called_once_with(
        data=[valid_merchant]
    )

    assert isinstance(result, list)
    assert result[0]["merchant_name"] == "Validated Merchant"
