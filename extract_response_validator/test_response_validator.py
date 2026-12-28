
import pytest

from extract_response_validator.response_validator import validate_extracts


DOMAIN = "customer"

REQUIRED_FIELDS = [
    "customer_id",
    "first_name",
    "phone_number",
    "email",
]

NON_NULLABLE_FIELDS = [
    "customer_id",
    "first_name",
]

NULLABLE_FIELDS = [
    "phone_number",
    "email",
]


def valid_customer():
    return {
        "customer_id": 1,
        "first_name": "John",
        "phone_number": "08012345678",
        "email": "john@example.com",
    }


def validate(data, nullable_fields=NULLABLE_FIELDS):
    return validate_extracts(
        extracts=data,
        domain=DOMAIN,
        required_fields=REQUIRED_FIELDS,
        non_nullable_fields=NON_NULLABLE_FIELDS,
        nullable_fields=nullable_fields,
    )


# --------------------------------------------------
# Structure validation
# --------------------------------------------------

def test_rejects_non_list_extracts():
    with pytest.raises(TypeError, match="data is not a list"):
        validate({})


def test_rejects_empty_extracts():
    with pytest.raises(ValueError, match="data is empty"):
        validate([])


def test_rejects_non_dictionary_record():
    with pytest.raises(TypeError, match="data is not a dictionary"):
        validate(["invalid record"])


def test_rejects_missing_nullable_field():
    customer = valid_customer()
    del customer["phone_number"]

    with pytest.raises(ValueError, match="phone_number is not present"):
        validate([customer])


def test_rejects_missing_non_nullable_field():
    customer = valid_customer()
    del customer["first_name"]

    with pytest.raises(ValueError, match="first_name is not present"):
        validate([customer])


# --------------------------------------------------
# Nullable field validation
# --------------------------------------------------

@pytest.mark.parametrize("value", [None, "", "   ", "\t", "\n"])
def test_accepts_and_normalizes_nullable_missing_values(value):
    customer = valid_customer()
    customer["phone_number"] = value

    result = validate([customer])

    assert result[0]["phone_number"] is None


def test_accepts_none_in_multiple_nullable_fields():
    customer = valid_customer()
    customer["phone_number"] = None
    customer["email"] = None

    result = validate([customer])

    assert result[0]["phone_number"] is None
    assert result[0]["email"] is None


def test_preserves_valid_nullable_values():
    customer = valid_customer()

    result = validate([customer])

    assert result[0]["phone_number"] == "08012345678"
    assert result[0]["email"] == "john@example.com"


# --------------------------------------------------
# Non-nullable field validation
# --------------------------------------------------

@pytest.mark.parametrize("value", [None, ""])
@pytest.mark.parametrize("field", NON_NULLABLE_FIELDS)
def test_rejects_empty_or_none_non_nullable_values(field, value):
    customer = valid_customer()
    customer[field] = value

    with pytest.raises(ValueError):
        validate([customer])


@pytest.mark.parametrize("field", NON_NULLABLE_FIELDS)
def test_rejects_whitespace_only_non_nullable_values(field):
    customer = valid_customer()
    customer[field] = "   "

    with pytest.raises(ValueError):
        validate([customer])


# --------------------------------------------------
# Field configuration validation
# --------------------------------------------------

def test_rejects_field_missing_from_both_configurations():
    with pytest.raises(ValueError):
        validate(
            [valid_customer()],
            nullable_fields=["phone_number"],
        )


def test_rejects_field_in_both_configurations():
    with pytest.raises(ValueError):
        validate_extracts(
            extracts=[valid_customer()],
            domain=DOMAIN,
            required_fields=REQUIRED_FIELDS,
            non_nullable_fields=NON_NULLABLE_FIELDS,
            nullable_fields=["phone_number", "email", "customer_id"],
        )


def test_rejects_nullable_field_not_in_required_fields():
    with pytest.raises(ValueError):
        validate_extracts(
            extracts=[valid_customer()],
            domain=DOMAIN,
            required_fields=REQUIRED_FIELDS,
            non_nullable_fields=NON_NULLABLE_FIELDS,
            nullable_fields=["phone_number", "unknown_field"],
        )


def test_rejects_non_nullable_field_not_in_required_fields():
    with pytest.raises(ValueError):
        validate_extracts(
            extracts=[valid_customer()],
            domain=DOMAIN,
            required_fields=REQUIRED_FIELDS,
            non_nullable_fields=["customer_id", "unknown_field"],
            nullable_fields=NULLABLE_FIELDS,
        )


# --------------------------------------------------
# Successful validation
# --------------------------------------------------

def test_returns_validated_extracts():
    customer = valid_customer()

    result = validate([customer])

    assert result == [customer]


def test_validates_multiple_customer_records():
    customers = [
        valid_customer(),
        {
            "customer_id": 2,
            "first_name": "Jane",
            "phone_number": None,
            "email": "jane@example.com",
        },
    ]

    result = validate(customers)

    assert len(result) == 2
    assert result[1]["phone_number"] is None
