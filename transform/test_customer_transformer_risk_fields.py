
import pytest

from transform.customer_transformer_helper import (
    get_risk_details,
)


# ---------------------------------------------------------
# Inactive account risk classification
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "wallet_balance, expected_result",
    [
        (0, ("Medium", "Normal")),
        (100000, ("Medium", "Normal")),
        (500000, ("Medium", "Normal")),
        (500000.01, ("High", "Review Required")),
        (1000000, ("High", "Review Required")),
        (7999999.99, ("High", "Review Required")),
        (8000000, ("Very High", "Review Required")),
        (10000000, ("Very High", "Review Required")),
    ],
)
def test_inactive_account_risk(wallet_balance, expected_result):
    assert get_risk_details("Inactive", wallet_balance) == expected_result


# ---------------------------------------------------------
# Active account risk classification
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "wallet_balance, expected_result",
    [
        (0, ("Low", "Normal")),
        (100000, ("Low", "Normal")),
        (100000.01, ("Medium", "Normal")),
        (250000, ("Medium", "Normal")),
        (500000, ("Medium", "Normal")),
        (500000.01, ("Low", "Normal")),
        (1000000, ("Low", "Normal")),
        (8000000, ("Low", "Normal")),
    ],
)
def test_active_account_risk(wallet_balance, expected_result):
    assert get_risk_details("Active", wallet_balance) == expected_result


# ---------------------------------------------------------
# Missing wallet balance
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "account_status",
    [
        "Active",
        "Inactive",
        "Closed",
        "Unknown",
        None,
    ],
)
def test_missing_wallet_balance_returns_unknown(account_status):
    assert get_risk_details(account_status, None) == (
        "Unknown",
        "Unknown",
    )


# ---------------------------------------------------------
# Unsupported account statuses
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "account_status",
    [
        "Closed",
        "Unknown",
        None,
        "",
        "active",
        "inactive",
        "Disabled",
        "Enabled",
        "Invalid",
    ],
)
def test_unsupported_account_status_returns_unknown(account_status):
    assert get_risk_details(account_status, 100000) == (
        "Unknown",
        "Unknown",
    )


# ---------------------------------------------------------
# Risk flag consistency
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "account_status, wallet_balance, expected_flag",
    [
        ("Inactive", 8000000, "Review Required"),
        ("Inactive", 500000.01, "Review Required"),
        ("Inactive", 500000, "Normal"),
        ("Active", 100000, "Normal"),
        ("Active", 250000, "Normal"),
        ("Active", 1000000, "Normal"),
        ("Closed", 100000, "Unknown"),
        ("Active", None, "Unknown"),
    ],
)
def test_risk_flag_matches_risk_level(
    account_status,
    wallet_balance,
    expected_flag,
):
    risk_level, risk_flag = get_risk_details(
        account_status,
        wallet_balance,
    )

    assert risk_flag == expected_flag

    if risk_level in ("Very High", "High"):
        assert risk_flag == "Review Required"
    elif risk_level in ("Medium", "Low"):
        assert risk_flag == "Normal"
    else:
        assert risk_flag == "Unknown"

