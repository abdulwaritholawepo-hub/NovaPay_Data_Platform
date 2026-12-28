
import pytest

from extract_response_validator.merchants_response_validator import (
    merchants_response_validator,
)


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


def test_supplied_merchant_data_passes_validation(valid_merchant):
    result = merchants_response_validator(data=[valid_merchant])

    assert result == [valid_merchant]


def test_multiple_supplied_merchants_pass_validation(valid_merchant):
    second_merchant = valid_merchant.copy()
    second_merchant.update({
        "merchant_id": 2,
        "merchant_name": "Jumia Online Store",
        "email": "jumia@example.com",
        "phone_number": "+2348098765432",
        "account_number": "1234567891",
    })

    result = merchants_response_validator(
        data=[valid_merchant, second_merchant]
    )

    assert len(result) == 2
    assert result[0]["merchant_id"] == 1
    assert result[1]["merchant_id"] == 2


def test_nullable_fields_accept_none(valid_merchant):
    merchant = valid_merchant.copy()
    merchant["category"] = None
    merchant["city"] = None
    merchant["state"] = None

    result = merchants_response_validator(data=[merchant])

    assert result[0]["category"] is None
    assert result[0]["city"] is None
    assert result[0]["state"] is None


def test_nullable_fields_must_still_be_present(valid_merchant):
    merchant = valid_merchant.copy()
    del merchant["category"]

    with pytest.raises(
        ValueError,
        match="category is not present in the merchant data",
    ):
        merchants_response_validator(data=[merchant])


@pytest.mark.parametrize(
    "field",
    [
        "merchant_id",
        "merchant_name",
        "email",
        "phone_number",
        "account_number",
        "merchant_status",
        "created_at",
    ],
)
def test_missing_non_nullable_field_is_rejected(valid_merchant, field):
    merchant = valid_merchant.copy()
    del merchant[field]

    with pytest.raises(
        ValueError,
        match=f"{field} is not present in the merchant data",
    ):
        merchants_response_validator(data=[merchant])


@pytest.mark.parametrize(
    "field",
    [
        "merchant_id",
        "merchant_name",
        "email",
        "phone_number",
        "account_number",
        "merchant_status",
        "created_at",
    ],
)
def test_none_non_nullable_field_is_rejected(valid_merchant, field):
    merchant = valid_merchant.copy()
    merchant[field] = None

    with pytest.raises(ValueError):
        merchants_response_validator(data=[merchant])


@pytest.mark.parametrize(
    "field",
    [
        "merchant_id",
        "merchant_name",
        "email",
        "phone_number",
        "account_number",
        "merchant_status",
        "created_at",
    ],
)
def test_empty_non_nullable_field_is_rejected(valid_merchant, field):
    merchant = valid_merchant.copy()
    merchant[field] = ""

    with pytest.raises(ValueError):
        merchants_response_validator(data=[merchant])


@pytest.mark.parametrize(
    "field",
    ["category", "city", "state"],
)
def test_empty_nullable_field_is_rejected(valid_merchant, field):
    merchant = valid_merchant.copy()
    merchant[field] = ""

    with pytest.raises(ValueError):
        merchants_response_validator(data=[merchant])


def test_empty_input_list_is_rejected():
    with pytest.raises(
        ValueError,
        match="Extracted merchant data is empty",
    ):
        merchants_response_validator(data=[])


def test_non_list_input_is_rejected(valid_merchant):
    with pytest.raises(
        TypeError,
        match="merchant data is not a list",
    ):
        merchants_response_validator(data=valid_merchant)


def test_non_dictionary_record_is_rejected():
    with pytest.raises(
        TypeError,
        match="merchant data is not a dictionary",
    ):
        merchants_response_validator(data=["invalid merchant record"])
