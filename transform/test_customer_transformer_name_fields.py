
import pytest

from transform.customer_transformer_helper import (
    clean_transform_value,
    get_full_name,
    get_customer_initials,
    MISSING_VALUES,
)


# ---------------------------------------------------------
# First and last name normalization
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("first_name", "john", "John"),
        ("first_name", "john paul", "John Paul"),
        ("first_name", "mary-jane", "Mary-Jane"),
        ("first_name", "  john paul  ", "John Paul"),
        ("last_name", "doe", "Doe"),
        ("last_name", "smith john", "Smith John"),
        ("last_name", "  okafor  ", "Okafor"),
    ],
)
def test_name_normalization(field, value, expected):
    result = clean_transform_value(field, value, MISSING_VALUES)

    assert result == expected


# ---------------------------------------------------------
# Full name generation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "first_name,last_name,expected",
    [
        ("John", "Doe", "John Doe"),
        ("John Paul", "Doe", "John Paul Doe"),
        ("Mary-Jane", "Smith", "Mary-Jane Smith"),
        ("Adaeze", "Okafor", "Adaeze Okafor"),
    ],
)
def test_get_full_name(first_name, last_name, expected):
    result = get_full_name(first_name, last_name)

    assert result == expected


@pytest.mark.parametrize(
    "first_name,last_name",
    [
        (None, "Doe"),
        ("John", None),
        (None, None),
        ("", "Doe"),
        ("John", ""),
        ("", ""),
    ],
)
def test_get_full_name_with_missing_names(first_name, last_name):
    result = get_full_name(first_name, last_name)

    assert result == "Unknown"


# ---------------------------------------------------------
# Customer initials generation
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "first_name,last_name,expected",
    [
        ("John", "Doe", "JD"),
        ("John Paul", "Doe", "JD"),
        ("Mary-Jane", "Smith", "MS"),
        ("Adaeze", "Okafor", "AO"),
        ("john", "doe", "JD"),
    ],
)
def test_get_customer_initials(first_name, last_name, expected):
    result = get_customer_initials(first_name, last_name)

    assert result == expected


@pytest.mark.parametrize(
    "first_name,last_name",
    [
        (None, "Doe"),
        ("John", None),
        (None, None),
        ("", "Doe"),
        ("John", ""),
        ("", ""),
    ],
)
def test_get_customer_initials_with_missing_names(first_name, last_name):
    result = get_customer_initials(first_name, last_name)

    assert result == "Unknown"
