
import pytest
from datetime import date, datetime, timedelta

from transform.customer_transformer_helper import (
    calculate_account_tenure,
    INVALID_ACCOUNT_DATE,
)


REFERENCE_DATE = date(2026, 12, 26)


# ---------------------------------------------------------
# Account tenure calculation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "days,expected_stage",
    [
        (0, "New Customer"),
        (1, "New Customer"),
        (30, "New Customer"),
        (31, "Growing Customer"),
        (180, "Growing Customer"),
        (181, "Established Customer"),
        (365, "Established Customer"),
        (366, "Loyal Customer"),
        (1095, "Loyal Customer"),
        (1096, "Veteran Customer"),
        (1500, "Veteran Customer"),
    ],
)
def test_calculate_account_tenure(days, expected_stage):
    created_at = datetime.combine(
        REFERENCE_DATE - timedelta(days=days),
        datetime.min.time()
    )

    tenure_days, lifetime_stage = calculate_account_tenure(
        created_at,
        None,
        REFERENCE_DATE
    )

    assert tenure_days == days
    assert lifetime_stage == expected_stage


# ---------------------------------------------------------
# Missing and invalid created_at
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "created_at",
    [
        None,
        "",
    ],
)
def test_calculate_account_tenure_missing_created_at(created_at):
    result = calculate_account_tenure(
        created_at,
        None,
        REFERENCE_DATE
    )

    assert result == (None, "Unknown")


@pytest.mark.parametrize(
    "created_at",
    [
        "2026-01-01",
        date(2026, 1, 1),
        20260101,
        True,
    ],
)
def test_calculate_account_tenure_invalid_created_at(created_at):
    result = calculate_account_tenure(
        created_at,
        None,
        REFERENCE_DATE
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


# ---------------------------------------------------------
# Date of birth validation
# ---------------------------------------------------------

def test_calculate_account_tenure_valid_date_of_birth():
    date_of_birth = date(2000, 1, 1)
    created_at = datetime(2020, 1, 1)

    tenure_days, lifetime_stage = calculate_account_tenure(
        created_at,
        date_of_birth,
        REFERENCE_DATE
    )

    assert tenure_days == (REFERENCE_DATE - created_at.date()).days
    assert lifetime_stage == "Veteran Customer"


@pytest.mark.parametrize(
    "date_of_birth",
    [
        "2000-01-01",
        datetime(2000, 1, 1),
        20000101,
        True,
    ],
)
def test_calculate_account_tenure_invalid_date_of_birth(date_of_birth):
    result = calculate_account_tenure(
        datetime(2020, 1, 1),
        date_of_birth,
        REFERENCE_DATE
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


def test_account_created_before_date_of_birth():
    created_at = datetime(2000, 1, 1)
    date_of_birth = date(2000, 1, 2)

    result = calculate_account_tenure(
        created_at,
        date_of_birth,
        REFERENCE_DATE
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


def test_account_created_on_date_of_birth():
    created_at = datetime(2000, 1, 1)
    date_of_birth = date(2000, 1, 1)

    tenure_days, lifetime_stage = calculate_account_tenure(
        created_at,
        date_of_birth,
        REFERENCE_DATE
    )

    assert tenure_days == (REFERENCE_DATE - created_at.date()).days
    assert lifetime_stage == "Veteran Customer"


# ---------------------------------------------------------
# Future account creation date
# ---------------------------------------------------------

def test_future_created_at_is_invalid():
    created_at = datetime(2026, 12, 27)

    result = calculate_account_tenure(
        created_at,
        None,
        REFERENCE_DATE
    )

    assert result == (INVALID_ACCOUNT_DATE, "Unknown")


# ---------------------------------------------------------
# Reference date handling
# ---------------------------------------------------------

def test_calculate_account_tenure_with_datetime_reference_date():
    reference_datetime = datetime(2026, 12, 26, 15, 30)
    created_at = datetime(2026, 12, 1)

    tenure_days, lifetime_stage = calculate_account_tenure(
        created_at,
        None,
        reference_datetime
    )

    assert tenure_days == 25
    assert lifetime_stage == "New Customer"


def test_calculate_account_tenure_without_reference_date(monkeypatch):
    monkeypatch.setattr(
        "transform.customer_transformer_helper.date",
        type(
            "FixedDate",
            (date,),
            {
                "today": classmethod(
                    lambda cls: REFERENCE_DATE
                )
            }
        )
    )

    created_at = datetime(2026, 12, 1)

    tenure_days, lifetime_stage = calculate_account_tenure(
        created_at,
        None
    )

    assert tenure_days == 25
    assert lifetime_stage == "New Customer"


def test_invalid_reference_date_type():
    with pytest.raises(TypeError, match="wrong data type"):
        calculate_account_tenure(
            datetime(2026, 1, 1),
            None,
            "2026-12-26"
        )


# ---------------------------------------------------------
# Leap-year handling
# ---------------------------------------------------------

def test_calculate_account_tenure_across_leap_year():
    created_at = datetime(2024, 2, 28)
    reference_date = date(2024, 3, 1)

    tenure_days, lifetime_stage = calculate_account_tenure(
        created_at,
        None,
        reference_date
    )

    assert tenure_days == 2
    assert lifetime_stage == "New Customer"
