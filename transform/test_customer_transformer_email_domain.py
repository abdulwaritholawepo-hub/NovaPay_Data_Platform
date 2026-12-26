
import pytest

from transform.customer_transformer_helper import (
    get_email_domain,
    clean_email,
    clean_transform_value,
    INVALID_EMAIL_ADDRESS,
    MISSING_VALUES,
)


# ---------------------------------------------------------
# Email domain extraction
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "email,expected",
    [
        ("john@gmail.com", "gmail.com"),
        ("adaeze@yahoo.com", "yahoo.com"),
        ("customer@outlook.com", "outlook.com"),
        ("user@company.org", "company.org"),
        ("customer@business.com.ng", "business.com.ng"),
        ("user@subdomain.example.com", "subdomain.example.com"),
    ],
)
def test_get_email_domain(email, expected):
    result = get_email_domain(email)

    assert result == expected


# ---------------------------------------------------------
# Email domain extraction after email cleaning
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "email,expected",
    [
        ("JOHN@GMAIL.COM", "gmail.com"),
        ("Adaeze@Yahoo.Com", "yahoo.com"),
        ("CUSTOMER@OUTLOOK.COM", "outlook.com"),
        ("USER@COMPANY.COM.NG", "company.com.ng"),
    ],
)
def test_get_email_domain_after_cleaning(email, expected):
    cleaned_email = clean_email(email)

    result = get_email_domain(cleaned_email)

    assert result == expected


# ---------------------------------------------------------
# Email domain extraction through clean_transform_value
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "email,expected",
    [
        ("JOHN@GMAIL.COM", "gmail.com"),
        ("Adaeze@Yahoo.Com", "yahoo.com"),
        ("CUSTOMER@OUTLOOK.COM", "outlook.com"),
        ("USER@COMPANY.COM.NG", "company.com.ng"),
    ],
)
def test_email_domain_after_transform_value_cleaning(email, expected):
    cleaned_email = clean_transform_value(
        "email",
        email,
        MISSING_VALUES
    )

    result = get_email_domain(cleaned_email)

    assert result == expected


# ---------------------------------------------------------
# Missing email handling
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "email",
    [
        None,
        "",
    ],
)
def test_get_email_domain_missing_email(email):
    result = get_email_domain(email)

    assert result is None


# ---------------------------------------------------------
# Invalid email handling
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "email",
    [
        INVALID_EMAIL_ADDRESS,
        "invalid-email",
        "john@gmail",
        "@gmail.com",
        "john@",
        "john@@gmail.com",
        "john smith@gmail.com",
    ],
)
def test_get_email_domain_invalid_email(email):
    cleaned_email = clean_email(
        email) if email != INVALID_EMAIL_ADDRESS else email

    result = get_email_domain(cleaned_email)

    assert result is None


# ---------------------------------------------------------
# Missing values through clean_transform_value
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "email",
    [
        "null",
        "NULL",
        "None",
        "N/A",
        "-",
    ],
)
def test_email_domain_missing_values_after_cleaning(email):
    cleaned_email = clean_transform_value(
        "email",
        email,
        MISSING_VALUES
    )

    result = get_email_domain(cleaned_email)

    assert result is None
