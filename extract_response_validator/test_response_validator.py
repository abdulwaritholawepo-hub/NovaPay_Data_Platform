from extract_response_validator.response_validator import validate_extracts
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest


# --------------------------------------------------
# Test data
# --------------------------------------------------

REQUIRED_FIELDS = [
    "customer_id",
    "first_name",
    "account_status",
    "phone_number",
]

NON_NULLABLE_FIELDS = [
    "customer_id",
    "first_name",
    "account_status",
]

NULLABLE_FIELDS = [
    "phone_number",
]


VALID_CUSTOMER = {
    "customer_id": 1,
    "first_name": "Maryam",
    "account_status": "Active",
    "phone_number": None,
}


# --------------------------------------------------
# 1. Valid input tests
# --------------------------------------------------

def test_valid_extracts_are_returned():
    extracts = [VALID_CUSTOMER.copy()]

    result = validate_extracts(
        extracts,
        "customer",
        REQUIRED_FIELDS,
        NON_NULLABLE_FIELDS,
        NULLABLE_FIELDS,
    )

    assert result == extracts


def test_nullable_field_accepts_none():
    extracts = [VALID_CUSTOMER.copy()]

    result = validate_extracts(
        extracts,
        "customer",
        REQUIRED_FIELDS,
        NON_NULLABLE_FIELDS,
        NULLABLE_FIELDS,
    )

    assert result[0]["phone_number"] is None


def test_nullable_field_accepts_valid_value():
    customer = VALID_CUSTOMER.copy()
    customer["phone_number"] = "08030123456"

    extracts = [customer]

    result = validate_extracts(
        extracts,
        "customer",
        REQUIRED_FIELDS,
        NON_NULLABLE_FIELDS,
        NULLABLE_FIELDS,
    )

    assert result[0]["phone_number"] == "08030123456"


def test_non_nullable_fields_accept_valid_values():
    extracts = [VALID_CUSTOMER.copy()]

    result = validate_extracts(
        extracts,
        "customer",
        REQUIRED_FIELDS,
        NON_NULLABLE_FIELDS,
        NULLABLE_FIELDS,
    )

    assert result[0]["customer_id"] == 1
    assert result[0]["first_name"] == "Maryam"
    assert result[0]["account_status"] == "Active"


def test_zero_is_not_rejected():
    required_fields = ["transaction_id", "amount"]
    non_nullable_fields = ["transaction_id", "amount"]

    extracts = [{
        "transaction_id": 0,
        "amount": 0,
    }]

    result = validate_extracts(
        extracts,
        "transaction",
        required_fields,
        non_nullable_fields,
    )

    assert result[0]["transaction_id"] == 0
    assert result[0]["amount"] == 0


def test_false_is_not_rejected():
    required_fields = ["customer_id", "is_active"]
    non_nullable_fields = ["customer_id", "is_active"]

    extracts = [{
        "customer_id": 1,
        "is_active": False,
    }]

    result = validate_extracts(
        extracts,
        "customer",
        required_fields,
        non_nullable_fields,
    )

    assert result[0]["is_active"] is False


# --------------------------------------------------
# 2. Extract-level validation tests
# --------------------------------------------------

def test_non_list_extracts_raise_type_error():
    with pytest.raises(TypeError):
        validate_extracts(
            {},
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


def test_empty_extracts_raise_value_error():
    with pytest.raises(ValueError, match="empty"):
        validate_extracts(
            [],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


def test_non_dictionary_record_raises_type_error():
    extracts = ["invalid record"]

    with pytest.raises(TypeError):
        validate_extracts(
            extracts,
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


# --------------------------------------------------
# 3. Required-field presence tests
# --------------------------------------------------

def test_missing_nullable_field_raises_value_error():
    customer = VALID_CUSTOMER.copy()
    del customer["phone_number"]

    with pytest.raises(ValueError, match="phone_number"):
        validate_extracts(
            [customer],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


def test_missing_non_nullable_field_raises_value_error():
    customer = VALID_CUSTOMER.copy()
    del customer["first_name"]

    with pytest.raises(ValueError, match="first_name"):
        validate_extracts(
            [customer],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


# --------------------------------------------------
# 4. NULL and empty-string validation tests
# --------------------------------------------------

def test_none_in_non_nullable_field_raises_value_error():
    customer = VALID_CUSTOMER.copy()
    customer["account_status"] = None

    with pytest.raises(ValueError, match="NULL"):
        validate_extracts(
            [customer],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


def test_empty_string_in_nullable_field_raises_value_error():
    customer = VALID_CUSTOMER.copy()
    customer["phone_number"] = ""

    with pytest.raises(ValueError, match="empty value"):
        validate_extracts(
            [customer],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


def test_empty_string_in_non_nullable_field_raises_value_error():
    customer = VALID_CUSTOMER.copy()
    customer["first_name"] = ""

    with pytest.raises(ValueError, match="empty value"):
        validate_extracts(
            [customer],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            NULLABLE_FIELDS,
        )


# --------------------------------------------------
# 5. Field classification configuration tests
# --------------------------------------------------

def test_required_field_missing_from_both_classification_lists():
    non_nullable_fields = [
        "customer_id",
        "first_name",
    ]

    with pytest.raises(ValueError):
        validate_extracts(
            [VALID_CUSTOMER.copy()],
            "customer",
            REQUIRED_FIELDS,
            non_nullable_fields,
            NULLABLE_FIELDS,
        )


def test_required_field_in_both_classification_lists():
    nullable_fields = [
        "phone_number",
        "first_name",
    ]

    with pytest.raises(ValueError):
        validate_extracts(
            [VALID_CUSTOMER.copy()],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            nullable_fields,
        )


def test_nullable_field_not_in_required_fields():
    nullable_fields = [
        "phone_number",
        "email",
    ]

    with pytest.raises(ValueError):
        validate_extracts(
            [VALID_CUSTOMER.copy()],
            "customer",
            REQUIRED_FIELDS,
            NON_NULLABLE_FIELDS,
            nullable_fields,
        )


def test_non_nullable_field_not_in_required_fields():
    non_nullable_fields = [
        "customer_id",
        "first_name",
        "account_status",
        "email",
    ]

    with pytest.raises(ValueError):
        validate_extracts(
            [VALID_CUSTOMER.copy()],
            "customer",
            REQUIRED_FIELDS,
            non_nullable_fields,
            NULLABLE_FIELDS,
        )


# --------------------------------------------------
# 6. Default nullable_fields behaviour
# --------------------------------------------------

def test_nullable_fields_default_to_empty_list():
    required_fields = [
        "customer_id",
        "first_name",
    ]

    non_nullable_fields = [
        "customer_id",
        "first_name",
    ]

    extracts = [{
        "customer_id": 1,
        "first_name": "Maryam",
    }]

    result = validate_extracts(
        extracts,
        "customer",
        required_fields,
        non_nullable_fields,
    )

    assert result == extracts
