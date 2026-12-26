
import sys
import os

sys.path.append(
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
)

from unittest.mock import patch

from transform.customer_transformer import transform_customers
from transform.customer_transformer_helper import COLUMN_ORDER


def valid_customer():
    return {
        "customer_id": 101,
        "account_number": "1234567890",
        "first_name": "john",
        "last_name": "doe",
        "gender": "Male",
        "date_of_birth": "1995-05-15",
        "phone_number": "08012345678",
        "email": "john.doe@gmail.com",
        "account_status": "Active",
        "wallet_balance": 50000,
        "created_at": "2023-01-01T00:00:00",
    }


def test_transformer_returns_list_of_dictionaries():
    customer_data = [valid_customer()]

    result = transform_customers(customer_data)

    assert isinstance(result, list)
    assert all(isinstance(customer, dict) for customer in result)


def test_transformer_output_keys_follow_column_order():
    customer_data = [valid_customer()]

    result = transform_customers(customer_data)

    assert len(result) == 1
    assert list(result[0].keys()) == COLUMN_ORDER


def test_transformer_output_contains_all_expected_columns():
    customer_data = [valid_customer()]

    result = transform_customers(customer_data)

    assert len(result) == 1

    for column in COLUMN_ORDER:
        assert column in result[0]


def test_transformer_excludes_unexpected_source_columns():
    customer = valid_customer()
    customer["unexpected_field"] = "should not appear"

    result = transform_customers([customer])

    assert len(result) == 1
    assert "unexpected_field" not in result[0]


def test_transformer_preserves_column_order_for_multiple_customers():
    customer_one = valid_customer()
    customer_two = valid_customer()

    customer_two["customer_id"] = 102
    customer_two["account_number"] = "9876543210"
    customer_two["email"] = "jane.doe@gmail.com"
    customer_two["first_name"] = "jane"

    result = transform_customers([customer_one, customer_two])

    assert len(result) == 2

    for customer in result:
        assert list(customer.keys()) == COLUMN_ORDER
