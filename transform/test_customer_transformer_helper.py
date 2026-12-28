
from datetime import datetime, date, timedelta

import pytest

from transform.customer_transformer_helper import (
    INVALID_AGE,
    INVALID_CUSTOMER_ID,
    INVALID_ACCOUNT_NUMBER,
    INVALID_EMAIL_ADDRESS,
    INVALID_ACCOUNT_DATE,
    clean_transform_value,
    clean_customer_id,
    clean_wallet_balance,
    clean_account_number,
    clean_email,
    clean_account_status,
    clean_gender,
    clean_phone_number,
    clean_created_at_and_date_of_birth,
    calculate_age,
    get_customer_segment,
    calculate_account_tenure,
    get_wallet_segment,
    get_risk_details,
    get_full_name,
    get_customer_initials,
    get_customer_age_details,
    get_email_domain,
)


# =========================================================
# CLEAN TRANSFORM VALUE
# =========================================================

@pytest.mark.parametrize(
    "key,value,expected",
    [
        ("first_name", "john", "John"),
        ("last_name", "DOE", "Doe"),
        ("first_name", "  mary jane  ", "Mary Jane"),
        ("email", " JOHN@GMAIL.COM ", "john@gmail.com"),
        ("gender", "m", "Male"),
        ("gender", "f", "Female"),
        ("phone_number", "08012345678", "+2348012345678"),
        ("date_of_birth", "2000-01-15", date(2000, 1, 15)),
        ("wallet_balance", "1000", 1000.0),
        ("account_status", "active", "Active"),
        ("account_status", "disabled", "Inactive"),
    ],
)
def test_clean_transform_value_valid_values(key, value, expected):
    assert clean_transform_value(key, value) == expected


@pytest.mark.parametrize(
    "key,value",
    [
        ("email", None),
        ("email", ""),
        ("email", "N/A"),
        ("email", "invalid-email"),
        ("gender", None),
        ("gender", ""),
        ("gender", "Unknown"),
        ("phone_number", None),
        ("phone_number", ""),
        ("phone_number", "invalid-number"),
        ("date_of_birth", None),
        ("date_of_birth", ""),
        ("date_of_birth", "invalid-date"),
        ("wallet_balance", None),
        ("wallet_balance", "invalid"),
    ],
)
def test_invalid_optional_values_become_none(key, value):
    assert clean_transform_value(key, value) is None


def test_clean_transform_value_preserves_customer_record_fields():
    values = {
        "customer_id": 10,
        "first_name": "John",
        "last_name": "Doe",
        "phone_number": "invalid",
        "email": None,
        "gender": "Unknown",
        "date_of_birth": None,
    }

    cleaned = {
        key: clean_transform_value(key, value)
        for key, value in values.items()
    }

    assert cleaned["customer_id"] == 10
    assert cleaned["first_name"] == "John"
    assert cleaned["last_name"] == "Doe"
    assert cleaned["phone_number"] is None
    assert cleaned["email"] is None
    assert cleaned["gender"] is None
    assert cleaned["date_of_birth"] is None


def test_missing_customer_id_returns_none():
    assert clean_transform_value("customer_id", None) is None


def test_invalid_customer_id_returns_sentinel():
    assert clean_transform_value("customer_id", 0) == INVALID_CUSTOMER_ID


def test_missing_account_number_returns_sentinel():
    assert clean_transform_value(
        "account_number", None) == INVALID_ACCOUNT_NUMBER


def test_invalid_created_at_raises_value_error():
    with pytest.raises(ValueError):
        clean_transform_value("created_at", None)


# =========================================================
# CUSTOMER ID
# =========================================================

@pytest.mark.parametrize("value", [1, 10, 100, 999999])
def test_valid_customer_ids(value):
    assert clean_customer_id(value) == value


def test_none_customer_id_returns_none():
    assert clean_customer_id(None) is None


@pytest.mark.parametrize(
    "value",
    [
        0,
        -1,
        -100,
        True,
        False,
        "123",
        "abc",
        12.5,
        [],
        {},
    ],
)
def test_invalid_customer_ids(value):
    assert clean_customer_id(value) == INVALID_CUSTOMER_ID


# =========================================================
# WALLET BALANCE
# =========================================================

@pytest.mark.parametrize(
    "value,expected",
    [
        (100, 100.0),
        (1000, 1000.0),
        ("1000", 1000.0),
        ("1,000", 1000.0),
        (1000.456, 1000.46),
        (0, 0.0),
        ("0", 0.0),
        (500000, 500000.0),
    ],
)
def test_valid_wallet_balances(value, expected):
    assert clean_wallet_balance(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "abc",
        -1,
        "-100",
        True,
        False,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_wallet_balances_become_none(value):
    assert clean_wallet_balance(value) is None


# =========================================================
# ACCOUNT NUMBER
# =========================================================

@pytest.mark.parametrize(
    "value,expected",
    [
        ("1234567890", "1234567890"),
        ("1234 567890", "1234567890"),
        ("1234-567890", "1234567890"),
        ("1234.567890", "1234567890"),
        ("1234,567890", "1234567890"),
        (" 1234567890 ", "1234567890"),
    ],
)
def test_valid_account_numbers(value, expected):
    assert clean_account_number(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "123456789",
        "12345678901",
        "ABCDEFGHIJ",
        "12345ABCDE",
        "123456789 ",
        1234567890,
        12345.6789,
    ],
)
def test_invalid_account_numbers(value):
    assert clean_account_number(value) == INVALID_ACCOUNT_NUMBER


# =========================================================
# EMAIL
# =========================================================

@pytest.mark.parametrize(
    "value,expected",
    [
        ("john@gmail.com", "john@gmail.com"),
        ("JOHN@GMAIL.COM", "john@gmail.com"),
        (" John@Yahoo.com ", "john@yahoo.com"),
        ("user.name@example.com", "user.name@example.com"),
        ("user123@company.org", "user123@company.org"),
    ],
)
def test_valid_emails(value, expected):
    assert clean_email(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        " ",
        "invalid-email",
        "john@",
        "@gmail.com",
        "john@gmail",
        "john@gmail.",
        "john@@gmail.com",
        "john gmail@gmail.com",
        "john@gmail .com",
        123,
        True,
    ],
)
def test_invalid_emails_become_none(value):
    assert clean_email(value) is None


# =========================================================
# ACCOUNT STATUS
# =========================================================

@pytest.mark.parametrize(
    "value,expected",
    [
        ("active", "Active"),
        ("ACTIVE", "Active"),
        ("enabled", "Active"),
        ("inactive", "Inactive"),
        ("INACTIVE", "Inactive"),
        ("disabled", "Inactive"),
        ("closed", "Closed"),
        ("CLOSED", "Closed"),
    ],
)
def test_valid_account_statuses(value, expected):
    assert clean_account_status(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "unknown",
        "pending",
        "suspended",
        123,
    ],
)
def test_invalid_account_status_returns_unknown(value):
    assert clean_account_status(value) == "Unknown"


# =========================================================
# GENDER
# =========================================================

@pytest.mark.parametrize(
    "value,expected",
    [
        ("male", "Male"),
        ("MALE", "Male"),
        ("m", "Male"),
        ("M", "Male"),
        ("female", "Female"),
        ("FEMALE", "Female"),
        ("f", "Female"),
        ("F", "Female"),
    ],
)
def test_valid_gender_values(value, expected):
    assert clean_gender(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "unknown",
        "other",
        123,
        True,
    ],
)
def test_invalid_gender_becomes_none(value):
    assert clean_gender(value) is None


def test_uppercase_m_is_valid_gender():
    assert clean_gender("M") == "Male"


# =========================================================
# PHONE NUMBER
# =========================================================

@pytest.mark.parametrize(
    "value,expected",
    [
        ("08012345678", "+2348012345678"),
        ("07012345678", "+2347012345678"),
        ("08112345678", "+2348112345678"),
        ("09012345678", "+2349012345678"),
        ("09112345678", "+2349112345678"),
        ("2348012345678", "+2348012345678"),
        ("+2348012345678", "+2348012345678"),
        ("080-1234-5678", "+2348012345678"),
        ("080 1234 5678", "+2348012345678"),
        ("(080)12345678", "+2348012345678"),
    ],
)
def test_valid_nigerian_phone_numbers(value, expected):
    assert clean_phone_number(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        " ",
        "1234567890",
        "0801234567",
        "080123456789",
        "+234801234567",
        "+23480123456789",
        "+1234567890123",
        "abc",
        "080-ABC-5678",
        8012345678,
        True,
    ],
)
def test_invalid_phone_numbers_return_none(value):
    assert clean_phone_number(value) is None


def test_070_nigerian_phone_number_is_accepted():
    assert clean_phone_number("07012345678") == "+2347012345678"


# =========================================================
# CREATION DATE AND DATE OF BIRTH
# =========================================================

def test_created_at_accepts_datetime():
    value = datetime(2020, 1, 15, 10, 30, 0)

    assert clean_created_at_and_date_of_birth(
        value,
        "created_at"
    ) == value


def test_created_at_accepts_valid_iso_string():
    result = clean_created_at_and_date_of_birth(
        "2020-01-15T10:30:00",
        "created_at"
    )

    assert result == datetime(2020, 1, 15, 10, 30, 0)


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "2020-01-15",
        "15-01-2020",
        123,
        date(2020, 1, 15),
    ],
)
def test_invalid_created_at_raises_value_error(value):
    with pytest.raises(ValueError):
        clean_created_at_and_date_of_birth(
            value,
            "created_at"
        )


def test_dob_accepts_datetime():
    value = datetime(2000, 1, 15, 10, 30)

    assert clean_created_at_and_date_of_birth(
        value,
        "date_of_birth"
    ) == date(2000, 1, 15)


def test_dob_accepts_date():
    value = date(2000, 1, 15)

    assert clean_created_at_and_date_of_birth(
        value,
        "date_of_birth"
    ) == value


def test_dob_accepts_valid_string():
    assert clean_created_at_and_date_of_birth(
        "2000-01-15",
        "date_of_birth"
    ) == date(2000, 1, 15)


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "15-01-2000",
        "2000/01/15",
        "2000-13-01",
        123,
    ],
)
def test_invalid_dob_becomes_none(value):
    assert clean_created_at_and_date_of_birth(
        value,
        "date_of_birth"
    ) is None


# =========================================================
# AGE
# =========================================================

@pytest.mark.parametrize(
    "dob,reference_date,expected",
    [
        (date(2000, 1, 1), date(2025, 1, 1), 25),
        (date(2000, 1, 2), date(2025, 1, 1), 24),
        (date(2000, 1, 1), date(2025, 1, 2), 25),
        (date(2007, 6, 15), date(2025, 6, 15), 18),
        (date(2007, 6, 16), date(2025, 6, 15), 17),
        (date(1905, 1, 1), date(2025, 1, 1), 120),
    ],
)
def test_calculate_age(dob, reference_date, expected):
    assert calculate_age(dob, reference_date) == expected


def test_calculate_age_accepts_datetime():
    assert calculate_age(
        datetime(2000, 1, 1),
        date(2025, 1, 1)
    ) == 25


def test_calculate_age_without_reference_date():
    today = date.today()

    expected = (
        today.year - 2000
        - ((today.month, today.day) < (1, 1))
    )

    assert calculate_age(date(2000, 1, 1)) == expected


@pytest.mark.parametrize(
    "dob",
    [
        None,
        "2000-01-01",
        "invalid",
        123,
        date(1900, 1, 1),
        date(2026, 1, 1),
    ],
)
def test_invalid_dates_of_birth_return_invalid_age(dob):
    assert calculate_age(
        dob,
        date(2025, 1, 1)
    ) == INVALID_AGE


def test_calculate_age_rejects_invalid_reference_date():
    with pytest.raises(TypeError):
        calculate_age(
            date(2000, 1, 1),
            "2025-01-01"
        )


# =========================================================
# CUSTOMER SEGMENT
# =========================================================

@pytest.mark.parametrize(
    "age,expected",
    [
        (0, "Minor"),
        (17, "Minor"),
        (18, "Young Adult"),
        (25, "Young Adult"),
        (26, "Adult"),
        (40, "Adult"),
        (41, "Middle Aged"),
        (60, "Middle Aged"),
        (61, "Senior"),
        (120, "Senior"),
        (-1, "Unknown"),
        (121, "Unknown"),
        (None, "Unknown"),
    ],
)
def test_customer_segments(age, expected):
    assert get_customer_segment(age) == expected


# =========================================================
# ACCOUNT TENURE
# =========================================================

def test_missing_created_at_returns_unknown():
    assert calculate_account_tenure(
        None,
        None,
        date(2025, 1, 1)
    ) == (None, "Unknown")


def test_invalid_created_at_type_returns_invalid_account_date():
    assert calculate_account_tenure(
        "2020-01-01",
        None,
        date(2025, 1, 1)
    ) == (INVALID_ACCOUNT_DATE, "Unknown")


def test_account_tenure_accepts_missing_dob():
    result = calculate_account_tenure(
        datetime(2020, 1, 1),
        None,
        date(2025, 1, 1)
    )

    assert result == (1827, "Veteran Customer")


@pytest.mark.parametrize(
    "days,expected_stage",
    [
        (0, "New Customer"),
        (30, "New Customer"),
        (31, "Growing Customer"),
        (180, "Growing Customer"),
        (181, "Established Customer"),
        (365, "Established Customer"),
        (366, "Loyal Customer"),
        (1095, "Loyal Customer"),
        (1096, "Veteran Customer"),
    ],
)
def test_account_tenure_lifetime_stages(days, expected_stage):
    reference_date = date(2025, 1, 1)

    created_at = datetime.combine(
        reference_date - timedelta(days=days),
        datetime.min.time()
    )

    result = calculate_account_tenure(
        created_at,
        None,
        reference_date
    )

    assert result == (days, expected_stage)


def test_account_creation_before_dob_is_invalid():
    result = calculate_account_tenure(
        datetime(1999, 1, 1),
        date(2000, 1, 1),
        date(2025, 1, 1)
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


def test_account_creation_in_future_is_invalid():
    result = calculate_account_tenure(
        datetime(2026, 1, 1),
        None,
        date(2025, 1, 1)
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


def test_invalid_dob_type_returns_invalid_account_date():
    result = calculate_account_tenure(
        datetime(2020, 1, 1),
        "2000-01-01",
        date(2025, 1, 1)
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


def test_invalid_reference_date_raises_type_error():
    with pytest.raises(TypeError):
        calculate_account_tenure(
            datetime(2020, 1, 1),
            None,
            "2025-01-01"
        )


# =========================================================
# WALLET SEGMENT
# =========================================================

@pytest.mark.parametrize(
    "balance,expected",
    [
        (0, "Low Value"),
        (10000, "Low Value"),
        (10000.01, "Medium Value"),
        (100000, "Medium Value"),
        (100000.01, "High Value"),
        (500000, "High Value"),
        (500000.01, "Premium"),
        (1000000, "Premium"),
        (None, "Unknown"),
    ],
)
def test_wallet_segments(balance, expected):
    assert get_wallet_segment(balance) == expected


# =========================================================
# RISK DETAILS
# =========================================================

@pytest.mark.parametrize(
    "status,balance,expected",
    [
        ("Inactive", 8000000, ("Very High", "Review Required")),
        ("Inactive", 9000000, ("Very High", "Review Required")),
        ("Inactive", 500001, ("High", "Review Required")),
        ("Inactive", 500000, ("Medium", "Normal")),
        ("Inactive", 100000, ("Medium", "Normal")),
        ("Active", 100000, ("Low", "Normal")),
        ("Active", 100001, ("Medium", "Normal")),
        ("Active", 500000, ("Medium", "Normal")),
        ("Active", 500001, ("Low", "Normal")),
        ("Active", 8000000, ("Low", "Normal")),
        ("Closed", 100000, ("Unknown", "Unknown")),
        ("Unknown", 100000, ("Unknown", "Unknown")),
        ("Active", None, ("Unknown", "Unknown")),
        ("Inactive", None, ("Unknown", "Unknown")),
    ],
)
def test_risk_details(status, balance, expected):
    assert get_risk_details(status, balance) == expected


# =========================================================
# CUSTOMER NAME AND INITIALS
# =========================================================

@pytest.mark.parametrize(
    "first,last,expected",
    [
        ("John", "Doe", "John Doe"),
        ("Mary", "Jane", "Mary Jane"),
        ("A", "B", "A B"),
    ],
)
def test_get_full_name(first, last, expected):
    assert get_full_name(first, last) == expected


@pytest.mark.parametrize(
    "first,last",
    [
        (None, "Doe"),
        ("John", None),
        ("", "Doe"),
        ("John", ""),
    ],
)
def test_missing_name_returns_unknown(first, last):
    assert get_full_name(first, last) == "Unknown"


@pytest.mark.parametrize(
    "first,last,expected",
    [
        ("John", "Doe", "JD"),
        ("mary", "jane", "MJ"),
        ("A", "B", "AB"),
    ],
)
def test_get_customer_initials(first, last, expected):
    assert get_customer_initials(first, last) == expected


@pytest.mark.parametrize(
    "first,last",
    [
        (None, "Doe"),
        ("John", None),
        ("", "Doe"),
        ("John", ""),
    ],
)
def test_missing_initials_return_unknown(first, last):
    assert get_customer_initials(first, last) == "Unknown"


# =========================================================
# CUSTOMER AGE DETAILS
# =========================================================

def test_missing_dob_returns_unknown_age_details():
    assert get_customer_age_details(None) == (
        "Unknown",
        None,
        "Not Eligible",
        "Unknown",
    )


def test_invalid_dob_returns_invalid_age_details():
    assert get_customer_age_details(
        "invalid",
        date(2025, 1, 1)
    ) == (
        INVALID_AGE,
        None,
        "Not Eligible",
        "Unknown",
    )


def test_minor_customer_age_details():
    assert get_customer_age_details(
        date(2010, 1, 1),
        date(2025, 1, 1)
    ) == (
        15,
        False,
        "Not Eligible",
        "Minor",
    )


def test_adult_customer_age_details():
    assert get_customer_age_details(
        date(2000, 1, 1),
        date(2025, 1, 1)
    ) == (
        25,
        True,
        "Eligible",
        "Young Adult",
    )


def test_exactly_18_is_eligible():
    assert get_customer_age_details(
        date(2007, 1, 1),
        date(2025, 1, 1)
    ) == (
        18,
        True,
        "Eligible",
        "Young Adult",
    )


# =========================================================
# EMAIL DOMAIN
# =========================================================

@pytest.mark.parametrize(
    "email,expected",
    [
        ("john@gmail.com", "gmail.com"),
        ("mary@yahoo.com", "yahoo.com"),
        ("user@company.org", "company.org"),
        ("user.name@example.co.uk", "example.co.uk"),
    ],
)
def test_get_email_domain(email, expected):
    assert get_email_domain(email) == expected


@pytest.mark.parametrize(
    "email",
    [
        None,
        "",
        INVALID_EMAIL_ADDRESS,
        "invalid-email",
        "john@@gmail.com",
        123,
    ],
)
def test_invalid_email_domain_returns_none(email):
    assert get_email_domain(email) is None


def test_email_domain_does_not_validate_email_format():
    assert get_email_domain("john@gmail") == "gmail"
