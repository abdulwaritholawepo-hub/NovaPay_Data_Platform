from transform.merchant_transformer_helper import (
    cleaning_key_value,
    transform_email,
    transform_segment,
    transform_location,
    transform_is_active,
    transform_merchant_tenure,
    CATEGORY_SEGMENT,
    CATEGORY_MAPPING,
    CANONICAL_STATUSES,
    INVALID_MERCHANT_ID,
    INVALID_ACCOUNT_NUMBER,
    MISSING_VALUES
)
import pytest
from datetime import datetime, date, timedelta

# ---------------------------------------------------------
# cleaning_key_value: merchant ID
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value, expected",
    [
        (1, 1),
        (100, 100),
        (0, INVALID_MERCHANT_ID),
        (-1, INVALID_MERCHANT_ID),
        (True, INVALID_MERCHANT_ID),
        ("100", INVALID_MERCHANT_ID),
        (None, None)
    ]
)
def test_cleaning_merchant_id(value, expected):
    assert cleaning_key_value("merchant_id", value) == expected


# ---------------------------------------------------------
# cleaning_key_value: merchant name
# ---------------------------------------------------------

def test_cleaning_merchant_name():
    assert cleaning_key_value(
        "merchant_name", "  NovaPay  Merchant  "
    ) == "NovaPay Merchant"


@pytest.mark.parametrize(
    "value",
    [
        123,
        "",
        " ",
        "null",
        "None",
        "N/A",
        None
    ]
)
def test_invalid_or_missing_merchant_name_returns_none(value):
    assert cleaning_key_value(
        "merchant_name", value
    ) is None


# ---------------------------------------------------------
# cleaning_key_value: missing values
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value",
    ["", " ", "null", "NULL", "None", "none", "N/A", "NA", "-"]
)
def test_missing_optional_values_return_none(value):
    for key in (
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "merchant_status",
        "created_at"
    ):
        assert cleaning_key_value(key, value) is None


# ---------------------------------------------------------
# cleaning_key_value: category
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value, expected",
    [
        ("Supermarket", "Supermarket"),
        ("supermarket", "Supermarket"),
        ("E-commerce", "E-commerce"),
        ("ecommerce", "E-commerce"),
        ("e commerce", "E-commerce"),
        ("Telecom", "Telecom"),
        ("Transport", "Transport"),
        ("Unknown", None),
        (123, None),
        (None, None)
    ]
)
def test_cleaning_category(value, expected):
    assert cleaning_key_value("category", value) == expected


def test_category_segment_mapping_is_preserved():
    for category, segment in CATEGORY_SEGMENT.items():
        assert transform_segment(category) == segment


def test_category_mapping_is_preserved():
    assert CATEGORY_MAPPING["supermarket"] == "Supermarket"
    assert CATEGORY_MAPPING["ecommerce"] == "E-commerce"


def test_transform_segment_with_missing_category():
    assert transform_segment(None) is None


# ---------------------------------------------------------
# cleaning_key_value: email
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value, expected",
    [
        ("MERCHANT@GMAIL.COM", "merchant@gmail.com"),
        ("merchant@example.com", "merchant@example.com"),
        ("invalid-email", None),
        ("merchant@", None),
        ("@example.com", None),
        ("merchant@example", None),
        ("merchant@@example.com", None),
        (123, None),
        (None, None)
    ]
)
def test_cleaning_email(value, expected):
    assert cleaning_key_value("email", value) == expected


def test_transform_email_unique_address():
    seen_emails = set()

    result = transform_email(
        "merchant@gmail.com",
        seen_emails
    )

    assert result == (
        "merchant@gmail.com",
        "gmail.com",
        "Unique"
    )

    assert "merchant@gmail.com" in seen_emails


def test_transform_email_duplicate_address():
    seen_emails = {"merchant@gmail.com"}

    result = transform_email(
        "merchant@gmail.com",
        seen_emails
    )

    assert result == (
        "merchant@gmail.com",
        "gmail.com",
        "Duplicate"
    )


def test_transform_email_missing_address():
    assert transform_email(None, set()) == (None, None, None)


# ---------------------------------------------------------
# cleaning_key_value: phone number
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value, expected",
    [
        ("08012345678", "+2348012345678"),
        ("2348012345678", "+2348012345678"),
        ("+2348012345678", "+2348012345678"),
        ("080-1234-5678", "+2348012345678"),
        ("080 1234 5678", "+2348012345678"),
        ("(080)12345678", "+2348012345678"),
        ("invalid", None),
        ("07012345678", "+2347012345678"),
        ("08112345678", "+2348112345678"),
        ("09112345678", "+2349112345678"),
        ("1234567890", None),
        (1234567890, None),
        (None, None)
    ]
)
def test_cleaning_phone_number(value, expected):
    assert cleaning_key_value("phone_number", value) == expected


# ---------------------------------------------------------
# cleaning_key_value: city and state
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "key, value, expected",
    [
        ("city", "  lagos  ", "Lagos"),
        ("city", "abuja", "Abuja"),
        ("city", 123, None),
        ("state", "lagos", "Lagos"),
        ("state", "fct", "Federal Capital Territory"),
        ("state", "rivers", "Rivers"),
        ("state", 123, None),
        ("city", None, None),
        ("state", None, None)
    ]
)
def test_cleaning_city_and_state(key, value, expected):
    assert cleaning_key_value(key, value) == expected


def test_transform_location_with_valid_values():
    assert transform_location(
        "Lagos",
        "Lagos"
    ) == "Lagos, Lagos"


def test_transform_location_with_missing_city():
    assert transform_location(None, "Lagos") is None


def test_transform_location_with_missing_state():
    assert transform_location("Lagos", None) is None


# ---------------------------------------------------------
# cleaning_key_value: account number
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value, expected",
    [
        ("1234567890", "1234567890"),
        ("1234 567 890", "1234567890"),
        ("1234-567-890", "1234567890"),
        ("1234.567.890", "1234567890"),
        ("1234,567,890", "1234567890"),
        ("123456789", INVALID_ACCOUNT_NUMBER),
        ("12345678901", INVALID_ACCOUNT_NUMBER),
        ("12345ABCDE", INVALID_ACCOUNT_NUMBER),
        (1234567890, INVALID_ACCOUNT_NUMBER),
        (None, None)
    ]
)
def test_cleaning_account_number(value, expected):
    assert cleaning_key_value(
        "account_number",
        value
    ) == expected


# ---------------------------------------------------------
# cleaning_key_value: merchant status
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "value, expected",
    [
        ("Active", "Active"),
        ("active", "Active"),
        ("INACTIVE", "Inactive"),
        ("suspended", "Suspended"),
        ("Unknown", None),
        ("Pending", None),
        (123, None),
        (None, None)
    ]
)
def test_cleaning_merchant_status(value, expected):
    assert cleaning_key_value(
        "merchant_status",
        value
    ) == expected


def test_canonical_statuses_are_preserved():
    assert CANONICAL_STATUSES == [
        "Active",
        "Inactive",
        "Suspended"
    ]


def test_transform_is_active():
    assert transform_is_active("Active") is True
    assert transform_is_active("Inactive") is False
    assert transform_is_active("Suspended") is False
    assert transform_is_active(None) is None
    assert transform_is_active("Unknown") is None


# ---------------------------------------------------------
# cleaning_key_value: created_at
# ---------------------------------------------------------

def test_cleaning_created_at_from_string():
    result = cleaning_key_value(
        "created_at",
        "2024-01-15T10:30:00"
    )

    assert result == datetime(2024, 1, 15, 10, 30, 0)


def test_cleaning_created_at_from_datetime():
    value = datetime(2024, 1, 15, 10, 30, 0)

    assert cleaning_key_value("created_at", value) == value


@pytest.mark.parametrize(
    "value",
    [
        "invalid-date",
        "2024-13-15T10:30:00",
        "2024-01-15",
        123
    ]
)
def test_invalid_created_at_returns_none(value):
    assert cleaning_key_value(
        "created_at",
        value
    ) is None


def test_missing_created_at():
    assert cleaning_key_value("created_at", None) is None


# ---------------------------------------------------------
# transform_merchant_tenure
# ---------------------------------------------------------

def test_transform_merchant_tenure_new():
    created_at = datetime.combine(
        date.today() - timedelta(days=100),
        datetime.min.time()
    )

    assert transform_merchant_tenure(created_at) == (
        100,
        "New"
    )


def test_transform_merchant_tenure_established():
    created_at = datetime.combine(
        date.today() - timedelta(days=500),
        datetime.min.time()
    )

    assert transform_merchant_tenure(created_at) == (
        500,
        "Established"
    )


def test_transform_merchant_tenure_experienced():
    created_at = datetime.combine(
        date.today() - timedelta(days=1200),
        datetime.min.time()
    )

    assert transform_merchant_tenure(created_at) == (
        1200,
        "Experienced"
    )


def test_transform_merchant_tenure_veteran():
    created_at = datetime.combine(
        date.today() - timedelta(days=2000),
        datetime.min.time()
    )

    assert transform_merchant_tenure(created_at) == (
        2000,
        "Veteran"
    )


def test_transform_merchant_tenure_missing_created_at():
    assert transform_merchant_tenure(None) == (None, None)


def test_transform_merchant_tenure_invalid_created_at():
    assert transform_merchant_tenure(
        "Invalid created at"
    ) == (None, None)


def test_transform_merchant_tenure_future_created_at():
    created_at = datetime.combine(
        date.today() + timedelta(days=10),
        datetime.min.time()
    )

    assert transform_merchant_tenure(created_at) == (
        None,
        None
    )

