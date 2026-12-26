
import pytest

from transform.customer_transformer_helper import (
    clean_wallet_balance,
    get_wallet_segment,
)


# ---------------------------------------------------------
# Wallet segment boundaries
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "wallet_balance, expected_segment",
    [
        (0, "Low Value"),
        (1, "Low Value"),
        (9999.99, "Low Value"),
        (10000, "Low Value"),
        (10000.01, "Medium Value"),
        (50000, "Medium Value"),
        (99999.99, "Medium Value"),
        (100000, "Medium Value"),
        (100000.01, "High Value"),
        (250000, "High Value"),
        (499999.99, "High Value"),
        (500000, "High Value"),
        (500000.01, "Premium"),
        (1000000, "Premium"),
        (8000000, "Premium"),
    ],
)
def test_get_wallet_segment(wallet_balance, expected_segment):
    assert get_wallet_segment(wallet_balance) == expected_segment


# ---------------------------------------------------------
# Missing wallet balance
# ---------------------------------------------------------

def test_get_wallet_segment_missing_balance():
    assert get_wallet_segment(None) == "Unknown"


# ---------------------------------------------------------
# Wallet balance cleaning
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "wallet_balance, expected_balance",
    [
        (0, 0.0),
        (100, 100.0),
        (10000, 10000.0),
        (10000.50, 10000.5),
        (100000.567, 100000.57),
        ("1000", 1000.0),
        ("1,000", 1000.0),
        ("1,000,000.50", 1000000.5),
        (" 5000 ", 5000.0),
    ],
)
def test_clean_wallet_balance_valid_values(
    wallet_balance,
    expected_balance
):
    assert clean_wallet_balance(wallet_balance) == expected_balance


@pytest.mark.parametrize(
    "wallet_balance",
    [
        None,
        "",
        "invalid",
        "N/A",
        "None",
        "-100",
        -100,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
    ],
)
def test_clean_wallet_balance_invalid_values(wallet_balance):
    assert clean_wallet_balance(wallet_balance) is None


# ---------------------------------------------------------
# Decimal precision
# ---------------------------------------------------------

def test_clean_wallet_balance_rounds_to_two_decimal_places():
    assert clean_wallet_balance(1234.5678) == 1234.57


def test_clean_wallet_balance_preserves_two_decimal_places():
    assert clean_wallet_balance(1234.56) == 1234.56


# ---------------------------------------------------------
# Integration: cleaning and wallet segmentation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "raw_balance, expected_balance, expected_segment",
    [
        (0, 0.0, "Low Value"),
        ("10,000", 10000.0, "Low Value"),
        ("10,000.01", 10000.01, "Medium Value"),
        ("100,000", 100000.0, "Medium Value"),
        ("100,000.01", 100000.01, "High Value"),
        ("500,000", 500000.0, "High Value"),
        ("500,000.01", 500000.01, "Premium"),
        ("invalid", None, "Unknown"),
        (-500, None, "Unknown"),
        (None, None, "Unknown"),
    ],
)
def test_wallet_cleaning_and_segmentation(
    raw_balance,
    expected_balance,
    expected_segment
):
    cleaned_balance = clean_wallet_balance(raw_balance)

    assert cleaned_balance == expected_balance
    assert get_wallet_segment(cleaned_balance) == expected_segment
