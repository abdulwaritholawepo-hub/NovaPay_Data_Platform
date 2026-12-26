
import pytest
from datetime import date, datetime

from transform.customer_transformer_helper import (
    calculate_age,
    get_customer_segment,
    get_customer_age_details,
    INVALID_AGE,
)


REFERENCE_DATE = date(2026, 12, 26)


# ---------------------------------------------------------
# Age calculation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "date_of_birth,expected",
    [
        (date(2000, 1, 1), 26),
        (date(2000, 12, 26), 26),
        (date(2000, 12, 27), 25),
        (date(2008, 12, 26), 18),
        (date(2009, 12, 26), 17),
        (datetime(2000, 1, 1, 10, 30), 26),
    ],
)
def test_calculate_age(date_of_birth, expected):
    result = calculate_age(date_of_birth, REFERENCE_DATE)

    assert result == expected


def test_calculate_age_on_exact_birthday():
    result = calculate_age(
        date(2008, 12, 26),
        REFERENCE_DATE
    )

    assert result == 18


def test_calculate_age_before_birthday():
    result = calculate_age(
        date(2008, 12, 27),
        REFERENCE_DATE
    )

    assert result == 17


# ---------------------------------------------------------
# Invalid age handling
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "date_of_birth",
    [
        None,
        "2000-01-01",
        20000101,
        True,
        date(2027, 1, 1),
        date(1900, 1, 1),
    ],
)
def test_calculate_age_invalid_date_of_birth(date_of_birth):
    result = calculate_age(date_of_birth, REFERENCE_DATE)

    assert result == INVALID_AGE


def test_calculate_age_invalid_reference_date_type():
    with pytest.raises(TypeError, match="wrong datatype"):
        calculate_age(
            date(2000, 1, 1),
            "2026-12-26"
        )


# ---------------------------------------------------------
# Customer segment boundaries
# ---------------------------------------------------------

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
    ],
)
def test_get_customer_segment(age, expected):
    result = get_customer_segment(age)

    assert result == expected


@pytest.mark.parametrize(
    "age",
    [
        None,
        -1,
        121,
        150,
    ],
)
def test_get_customer_segment_invalid_age(age):
    result = get_customer_segment(age)

    assert result == "Unknown"


# ---------------------------------------------------------
# Adult status and eligibility
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "date_of_birth,expected",
    [
        (date(2009, 12, 26), False),
        (date(2008, 12, 26), True),
        (date(2000, 1, 1), True),
    ],
)
def test_get_customer_age_details_adult_status(
    date_of_birth,
    expected
):
    age, is_adult, eligibility, segment = get_customer_age_details(
        date_of_birth,
        REFERENCE_DATE
    )

    assert is_adult is expected


@pytest.mark.parametrize(
    "date_of_birth,expected",
    [
        (date(2009, 12, 26), "Not Eligible"),
        (date(2008, 12, 26), "Eligible"),
        (date(2000, 1, 1), "Eligible"),
    ],
)
def test_get_customer_age_details_eligibility(
    date_of_birth,
    expected
):
    age, is_adult, eligibility, segment = get_customer_age_details(
        date_of_birth,
        REFERENCE_DATE
    )

    assert eligibility == expected


# ---------------------------------------------------------
# Customer age details and segment derivation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "date_of_birth,expected",
    [
        (date(2020, 1, 1), "Minor"),
        (date(2008, 12, 26), "Young Adult"),
        (date(2000, 1, 1), "Adult"),
        (date(1980, 1, 1), "Middle Aged"),
        (date(1960, 1, 1), "Senior"),
    ],
)
def test_get_customer_age_details_segment(
    date_of_birth,
    expected
):
    age, is_adult, eligibility, segment = get_customer_age_details(
        date_of_birth,
        REFERENCE_DATE
    )

    assert segment == expected


# ---------------------------------------------------------
# Missing and invalid date-of-birth fallbacks
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "date_of_birth",
    [
        None,
        "invalid-date",
        date(2027, 1, 1),
        date(1900, 1, 1),
    ],
)
def test_get_customer_age_details_invalid_dob(date_of_birth):
    result = get_customer_age_details(
        date_of_birth,
        REFERENCE_DATE
    )

    assert result == (
        "Unknown" if date_of_birth is None else INVALID_AGE,
        None,
        "Not Eligible",
        "Unknown",
    )


# ---------------------------------------------------------
# Complete derived-field output
# ---------------------------------------------------------

def test_get_customer_age_details_adult_customer():
    result = get_customer_age_details(
        date(2000, 1, 1),
        REFERENCE_DATE
    )

    assert result == (
        26,
        True,
        "Eligible",
        "Adult",
    )


def test_get_customer_age_details_minor_customer():
    result = get_customer_age_details(
        date(2010, 1, 1),
        REFERENCE_DATE
    )

    assert result == (
        16,
        False,
        "Not Eligible",
        "Minor",
    )


def test_get_customer_age_details_missing_dob():
    result = get_customer_age_details(
        None,
        REFERENCE_DATE
    )

    assert result == (
        "Unknown",
        None,
        "Not Eligible",
        "Unknown",
    )
