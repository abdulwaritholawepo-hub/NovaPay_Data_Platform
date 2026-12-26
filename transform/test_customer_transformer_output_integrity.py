
import sys
import os
from datetime import date, datetime

sys.path.append(
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
)

from transform.customer_transformer import transform_customers
from transform.customer_transformer_helper import COLUMN_ORDER


def valid_customer():
    return {
        "customer_id": 101,
        "first_name": "john",
        "last_name": "doe",
        "phone_number": "08012345678",
        "email": "john.doe@gmail.com",
        "created_at": "2023-01-01T00:00:00",
        "date_of_birth": "1995-05-15",
        "gender": "Male",
        "wallet_balance": 50000,
        "account_number": "1234567890",
        "account_status": "Active",
    }


def calculate_expected_age(dob):
    today = date.today()

    age = today.year - dob.year

    if (today.month, today.day) < (dob.month, dob.day):
        age -= 1

    return age


def calculate_expected_age_segment(age):
    if 0 <= age <= 17:
        return "Minor"
    elif 18 <= age <= 25:
        return "Young Adult"
    elif 26 <= age <= 40:
        return "Adult"
    elif 41 <= age <= 60:
        return "Middle Aged"
    elif 61 <= age <= 120:
        return "Senior"

    return "Unknown"


def calculate_expected_lifetime_stage(tenure_days):
    if 0 <= tenure_days <= 30:
        return "New Customer"
    elif 31 <= tenure_days <= 180:
        return "Growing Customer"
    elif 181 <= tenure_days <= 365:
        return "Established Customer"
    elif 366 <= tenure_days <= 1095:
        return "Loyal Customer"
    elif tenure_days >= 1096:
        return "Veteran Customer"

    return "Unknown"


# ---------------------------------------------------------
# TASK 5.2 — ALL EXPECTED COLUMNS ARE PRESENT
# ---------------------------------------------------------

def test_all_expected_columns_are_present():
    result = transform_customers([valid_customer()])

    assert len(result) == 1

    for column in COLUMN_ORDER:
        assert column in result[0]


def test_output_contains_exactly_expected_columns():
    result = transform_customers([valid_customer()])

    assert len(result) == 1
    assert set(result[0].keys()) == set(COLUMN_ORDER)


def test_missing_expected_source_columns_do_not_disappear():
    customer = valid_customer()
    customer["unexpected_field"] = "unexpected"

    result = transform_customers([customer])

    assert len(result) == 1
    assert list(result[0].keys()) == COLUMN_ORDER
    assert "unexpected_field" not in result[0]


# ---------------------------------------------------------
# TASK 5.3 — DERIVED VALUES ARE CORRECTLY POPULATED
# ---------------------------------------------------------

def test_full_name_is_correctly_derived():
    result = transform_customers([valid_customer()])

    assert result[0]["full_name"] == "John Doe"


def test_customer_initials_are_correctly_derived():
    result = transform_customers([valid_customer()])

    assert result[0]["customer_initials"] == "JD"


def test_email_domain_is_correctly_derived():
    result = transform_customers([valid_customer()])

    assert result[0]["email_domain"] == "gmail.com"


def test_age_is_correctly_derived():
    result = transform_customers([valid_customer()])

    expected_age = calculate_expected_age(date(1995, 5, 15))

    assert result[0]["age"] == expected_age


def test_adult_status_is_correctly_derived():
    result = transform_customers([valid_customer()])

    expected_age = calculate_expected_age(date(1995, 5, 15))

    assert result[0]["is_adult"] is (expected_age >= 18)


def test_customer_segment_is_correctly_derived():
    result = transform_customers([valid_customer()])

    expected_age = calculate_expected_age(date(1995, 5, 15))

    assert result[0]["customer_segment"] == (
        calculate_expected_age_segment(expected_age)
    )


def test_customer_eligibility_is_correctly_populated():
    result = transform_customers([valid_customer()])

    assert result[0]["eligibility"] == "Eligible"


def test_account_tenure_days_are_correctly_derived():
    result = transform_customers([valid_customer()])

    expected_tenure = (
        date.today() - date(2023, 1, 1)
    ).days

    assert result[0]["account_tenure_days"] == expected_tenure


def test_customer_lifetime_stage_is_correctly_derived():
    result = transform_customers([valid_customer()])

    expected_tenure = (
        date.today() - date(2023, 1, 1)
    ).days

    expected_stage = calculate_expected_lifetime_stage(
        expected_tenure
    )

    assert result[0]["customer_lifetime_stage"] == expected_stage


def test_wallet_segment_is_correctly_derived():
    result = transform_customers([valid_customer()])

    assert result[0]["wallet_segment"] == "Medium Value"


def test_risk_level_is_correctly_derived():
    result = transform_customers([valid_customer()])

    assert result[0]["risk_level"] == "Low"


def test_risk_flag_is_correctly_derived():
    result = transform_customers([valid_customer()])

    assert result[0]["risk_flag"] == "Normal"


def test_duplicate_email_flag_is_correctly_populated():
    result = transform_customers([valid_customer()])

    assert result[0]["duplicate_email"] == "Unique"


# ---------------------------------------------------------
# TASK 5.4 — SOURCE FIELDS RETAIN CLEANED VALUES
# ---------------------------------------------------------

def test_customer_id_is_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["customer_id"] == 101


def test_first_name_is_cleaned_and_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["first_name"] == "John"


def test_last_name_is_cleaned_and_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["last_name"] == "Doe"


def test_phone_number_is_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["phone_number"] == "+2348012345678"


def test_email_is_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["email"] == "john.doe@gmail.com"


def test_gender_is_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["gender"] == "Male"


def test_wallet_balance_is_cleaned_and_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["wallet_balance"] == 50000.0


def test_account_number_is_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["account_number"] == "1234567890"


def test_account_status_is_preserved():
    result = transform_customers([valid_customer()])

    assert result[0]["account_status"] == "Active"


# ---------------------------------------------------------
# TASK 5.5 — TRANSFORMER RETURNS THE CORRECT STRUCTURE
# ---------------------------------------------------------

def test_transformer_returns_a_list():
    result = transform_customers([valid_customer()])

    assert isinstance(result, list)


def test_each_transformed_record_is_a_dictionary():
    result = transform_customers([
        valid_customer(),
        {
            **valid_customer(),
            "customer_id": 102,
            "account_number": "9876543210",
            "first_name": "jane",
            "email": "jane.doe@gmail.com",
        },
    ])

    assert all(isinstance(record, dict) for record in result)


def test_each_transformed_record_has_the_expected_structure():
    result = transform_customers([valid_customer()])

    assert len(result) == 1
    assert list(result[0].keys()) == COLUMN_ORDER


def test_multiple_customers_return_multiple_dictionaries():
    customer_one = valid_customer()

    customer_two = {
        **valid_customer(),
        "customer_id": 102,
        "account_number": "9876543210",
        "first_name": "jane",
        "email": "jane.doe@gmail.com",
    }

    result = transform_customers([
        customer_one,
        customer_two,
    ])

    assert len(result) == 2
    assert all(isinstance(record, dict) for record in result)


def test_transformed_records_have_unique_customer_ids():
    customer_one = valid_customer()

    customer_two = {
        **valid_customer(),
        "customer_id": 102,
        "account_number": "9876543210",
        "first_name": "jane",
        "email": "jane.doe@gmail.com",
    }

    result = transform_customers([
        customer_one,
        customer_two,
    ])

    customer_ids = [
        customer["customer_id"]
        for customer in result
    ]

    assert len(customer_ids) == len(set(customer_ids))
