
import pytest

from extract_response_validator.customer_response_validator import (
    customer_response_validator,
    customer_required_fields,
    customer_non_nullable_fields,
    customer_nullable_fields,
)


def valid_customer():
    return {
        "customer_id": 1,
        "first_name": "John",
        "last_name": "Doe",
        "phone_number": "08012345678",
        "email": "john@example.com",
        "created_at": "2024-01-15",
        "date_of_birth": "1995-06-20",
        "gender": "Male",
        "wallet_balance": 5000.00,
        "account_number": "1234567890",
        "account_status": "Active",
    }


# --------------------------------------------------
# Customer field configuration
# --------------------------------------------------

def test_customer_required_fields_configuration():
    assert len(customer_required_fields) == 11

    assert set(customer_required_fields) == {
        "customer_id",
        "first_name",
        "last_name",
        "phone_number",
        "email",
        "created_at",
        "date_of_birth",
        "gender",
        "wallet_balance",
        "account_number",
        "account_status",
    }


def test_customer_non_nullable_fields_configuration():
    assert set(customer_non_nullable_fields) == {
        "customer_id",
        "first_name",
        "last_name",
        "created_at",
        "account_number",
        "account_status",
    }


def test_customer_nullable_fields_configuration():
    assert set(customer_nullable_fields) == {
        "phone_number",
        "email",
        "date_of_birth",
        "gender",
        "wallet_balance",
    }


def test_all_customer_fields_are_classified():
    assert set(customer_required_fields) == (
        set(customer_non_nullable_fields)
        | set(customer_nullable_fields)
    )


def test_customer_field_classifications_do_not_overlap():
    assert not (
        set(customer_non_nullable_fields)
        & set(customer_nullable_fields)
    )


# --------------------------------------------------
# Successful customer validation
# --------------------------------------------------

def test_validates_customer_record():
    customer = valid_customer()

    result = customer_response_validator(data=[customer])

    assert result == [customer]


def test_validates_multiple_customer_records():
    customers = [
        valid_customer(),
        {
            **valid_customer(),
            "customer_id": 2,
            "first_name": "Jane",
            "email": "jane@example.com",
        },
    ]

    result = customer_response_validator(data=customers)

    assert len(result) == 2


# --------------------------------------------------
# Nullable customer fields
# --------------------------------------------------

@pytest.mark.parametrize("field", customer_nullable_fields)
def test_accepts_none_for_nullable_customer_fields(field):
    customer = valid_customer()
    customer[field] = None

    result = customer_response_validator(data=[customer])

    assert result[0][field] is None


@pytest.mark.parametrize("field", customer_nullable_fields)
@pytest.mark.parametrize("value", ["", "   ", "\t", "\n"])
def test_normalizes_empty_nullable_customer_fields(field, value):
    customer = valid_customer()
    customer[field] = value

    result = customer_response_validator(data=[customer])

    assert result[0][field] is None


def test_accepts_all_nullable_customer_fields_as_none():
    customer = valid_customer()

    for field in customer_nullable_fields:
        customer[field] = None

    result = customer_response_validator(data=[customer])

    for field in customer_nullable_fields:
        assert result[0][field] is None


# --------------------------------------------------
# Non-nullable customer fields
# --------------------------------------------------

@pytest.mark.parametrize("field", customer_non_nullable_fields)
def test_rejects_none_for_non_nullable_customer_fields(field):
    customer = valid_customer()
    customer[field] = None

    with pytest.raises(ValueError):
        customer_response_validator(data=[customer])


@pytest.mark.parametrize("field", customer_non_nullable_fields)
@pytest.mark.parametrize("value", ["", "   ", "\t", "\n"])
def test_rejects_empty_non_nullable_customer_fields(field, value):
    customer = valid_customer()
    customer[field] = value

    with pytest.raises(ValueError):
        customer_response_validator(data=[customer])


# --------------------------------------------------
# Required field presence
# --------------------------------------------------

@pytest.mark.parametrize("field", customer_required_fields)
def test_rejects_missing_customer_fields(field):
    customer = valid_customer()
    del customer[field]

    with pytest.raises(ValueError):
        customer_response_validator(data=[customer])


# --------------------------------------------------
# Default extraction execution path
# --------------------------------------------------

def test_calls_customer_extractor_when_data_is_not_supplied(monkeypatch):
    import extract_response_validator.customer_response_validator as validator_module

    expected_customer = valid_customer()

    monkeypatch.setattr(
        validator_module,
        "extract_customers",
        lambda: [expected_customer],
    )

    result = validator_module.customer_response_validator()

    assert result == [expected_customer]
