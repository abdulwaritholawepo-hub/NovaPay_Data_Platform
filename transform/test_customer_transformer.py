
import logging
from datetime import date, datetime
from unittest.mock import MagicMock

import pytest

from transform.customer_transformer import transform_customers
from transform.customer_transformer_helper import COLUMN_ORDER


# ---------------------------------------------------------
# Test data
# ---------------------------------------------------------

def create_customer(**overrides):

    customer = {
        "customer_id": 1,
        "first_name": "john",
        "last_name": "doe",
        "phone_number": "08012345678",
        "email": "john.doe@gmail.com",
        "created_at": "2020-01-15T10:30:00",
        "date_of_birth": "1990-05-20",
        "gender": "Male",
        "wallet_balance": 50000,
        "account_number": "1234567890",
        "account_status": "Active",
    }

    customer.update(overrides)

    return customer


# ---------------------------------------------------------
# Fixtures
# ---------------------------------------------------------

@pytest.fixture
def mock_customer_validator(monkeypatch):

    from transform import customer_transformer

    mock = MagicMock(side_effect=lambda data: data)

    monkeypatch.setattr(
        customer_transformer,
        "customer_response_validator",
        mock,
    )

    return mock


# ---------------------------------------------------------
# Basic transformation tests
# ---------------------------------------------------------

def test_transform_valid_customer(mock_customer_validator):

    result = transform_customers([
        create_customer()
    ])

    assert len(result) == 1
    assert result[0]["customer_id"] == 1


def test_transform_returns_columns_in_correct_order(
    mock_customer_validator
):

    result = transform_customers([
        create_customer()
    ])

    assert list(result[0].keys()) == COLUMN_ORDER


def test_transform_generates_full_name(mock_customer_validator):

    result = transform_customers([
        create_customer()
    ])

    assert result[0]["full_name"] == "John Doe"


def test_transform_generates_customer_initials(
    mock_customer_validator
):

    result = transform_customers([
        create_customer()
    ])

    assert result[0]["customer_initials"] == "JD"


def test_transform_generates_email_domain(mock_customer_validator):

    result = transform_customers([
        create_customer()
    ])

    assert result[0]["email_domain"] == "gmail.com"


# ---------------------------------------------------------
# Optional field handling tests
# ---------------------------------------------------------

def test_customer_with_all_optional_fields_missing_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            phone_number=None,
            email=None,
            date_of_birth=None,
            gender=None,
            wallet_balance=None,
        )
    ])

    assert len(result) == 1
    assert result[0]["customer_id"] == 1


def test_customer_with_invalid_optional_fields_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            phone_number="invalid phone",
            email="invalid email",
            date_of_birth="invalid date",
            gender="Unknown Gender",
            wallet_balance=-100,
        )
    ])

    assert len(result) == 1

    customer = result[0]

    assert customer["phone_number"] is None
    assert customer["email"] is None
    assert customer["date_of_birth"] is None
    assert customer["gender"] is None
    assert customer["wallet_balance"] is None


def test_customer_with_missing_phone_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(phone_number=None)
    ])

    assert len(result) == 1
    assert result[0]["phone_number"] is None


def test_customer_with_missing_email_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(email=None)
    ])

    assert len(result) == 1
    assert result[0]["email"] is None


def test_customer_with_missing_dob_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(date_of_birth=None)
    ])

    assert len(result) == 1
    assert result[0]["date_of_birth"] is None


def test_customer_with_missing_gender_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(gender=None)
    ])

    assert len(result) == 1
    assert result[0]["gender"] is None


def test_customer_with_missing_wallet_balance_is_retained(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(wallet_balance=None)
    ])

    assert len(result) == 1
    assert result[0]["wallet_balance"] is None


def test_missing_optional_fields_are_logged(
    mock_customer_validator,
    caplog,
):

    with caplog.at_level(logging.WARNING):

        transform_customers([
            create_customer(
                phone_number=None,
                email=None,
                date_of_birth=None,
                gender=None,
                wallet_balance=None,
            )
        ])

    assert "DATA QUALITY" in caplog.text


def test_invalid_optional_fields_are_logged(
    mock_customer_validator,
    caplog,
):

    with caplog.at_level(logging.WARNING):

        transform_customers([
            create_customer(
                phone_number="invalid",
                email="invalid",
                date_of_birth="invalid",
                gender="invalid",
                wallet_balance=-100,
            )
        ])

    assert "DATA QUALITY" in caplog.text


# ---------------------------------------------------------
# Essential field validation tests
# ---------------------------------------------------------

def test_customer_with_missing_customer_id_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(customer_id=None)
    ])

    assert result == []


def test_customer_with_missing_first_name_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(first_name=None)
    ])

    assert result == []


def test_customer_with_missing_last_name_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(last_name=None)
    ])

    assert result == []


def test_customer_with_invalid_account_number_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(account_number="12345")
    ])

    assert result == []


def test_customer_with_missing_account_number_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(account_number=None)
    ])

    assert result == []


def test_customer_with_missing_created_at_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(created_at=None)
    ])

    assert result == []


def test_customer_with_invalid_account_status_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(account_status="Unknown")
    ])

    assert result == []


# ---------------------------------------------------------
# Account tenure tests
# ---------------------------------------------------------

def test_valid_account_tenure_is_calculated(
    mock_customer_validator
):

    result = transform_customers([
        create_customer()
    ])

    assert len(result) == 1
    assert result[0]["account_tenure_days"] >= 0
    assert result[0]["customer_lifetime_stage"] == "Veteran Customer"


def test_missing_dob_does_not_prevent_account_tenure_calculation(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(date_of_birth=None)
    ])

    assert len(result) == 1
    assert result[0]["account_tenure_days"] >= 0


def test_account_creation_before_dob_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            created_at="1980-01-15T10:30:00",
            date_of_birth="1990-05-20",
        )
    ])

    assert result == []


def test_future_account_creation_date_is_rejected(
    mock_customer_validator
):

    future_date = datetime(
        date.today().year + 1,
        1,
        1,
        10,
        30,
    )

    result = transform_customers([
        create_customer(
            created_at=future_date.isoformat()
        )
    ])

    assert result == []


# ---------------------------------------------------------
# Duplicate customer ID tests
# ---------------------------------------------------------

def test_duplicate_customer_id_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(customer_id=1),
        create_customer(
            customer_id=1,
            account_number="9876543210",
        ),
    ])

    assert len(result) == 1
    assert result[0]["customer_id"] == 1


def test_duplicate_customer_id_counter_is_logged(
    mock_customer_validator,
    caplog,
):

    with caplog.at_level(logging.INFO):

        transform_customers([
            create_customer(customer_id=1),
            create_customer(
                customer_id=1,
                account_number="9876543210",
            ),
        ])

    assert "duplicate_customer_ids=1" in caplog.text


# ---------------------------------------------------------
# Duplicate account number tests
# ---------------------------------------------------------

def test_duplicate_account_number_is_rejected(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            customer_id=1,
            account_number="1234567890",
        ),
        create_customer(
            customer_id=2,
            account_number="1234567890",
        ),
    ])

    assert len(result) == 1
    assert result[0]["customer_id"] == 1


def test_rejected_duplicate_account_does_not_reserve_customer_id(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            customer_id=1,
            account_number="1234567890",
        ),
        create_customer(
            customer_id=2,
            account_number="1234567890",
        ),
        create_customer(
            customer_id=2,
            account_number="9876543210",
        ),
    ])

    assert len(result) == 2

    customer_ids = [
        customer["customer_id"]
        for customer in result
    ]

    assert customer_ids == [1, 2]


# ---------------------------------------------------------
# Duplicate email tests
# ---------------------------------------------------------

def test_duplicate_email_is_retained_and_flagged(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            customer_id=1,
            email="same@gmail.com",
        ),
        create_customer(
            customer_id=2,
            email="same@gmail.com",
            account_number="9876543210",
        ),
    ])

    assert len(result) == 2

    assert result[0]["duplicate_email"] == "Unique"
    assert result[1]["duplicate_email"] == "Duplicate"


def test_missing_emails_are_not_treated_as_duplicates(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            customer_id=1,
            email=None,
        ),
        create_customer(
            customer_id=2,
            email=None,
            account_number="9876543210",
        ),
    ])

    assert len(result) == 2

    assert result[0]["duplicate_email"] is None
    assert result[1]["duplicate_email"] is None


def test_valid_email_after_missing_email_is_unique(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            customer_id=1,
            email=None,
        ),
        create_customer(
            customer_id=2,
            email="john@gmail.com",
            account_number="9876543210",
        ),
    ])

    assert len(result) == 2

    assert result[0]["duplicate_email"] is None
    assert result[1]["duplicate_email"] == "Unique"


def test_duplicate_email_counter_is_logged(
    mock_customer_validator,
    caplog,
):

    with caplog.at_level(logging.INFO):

        transform_customers([
            create_customer(
                customer_id=1,
                email="same@gmail.com",
            ),
            create_customer(
                customer_id=2,
                email="same@gmail.com",
                account_number="9876543210",
            ),
        ])

    assert "duplicate_emails=1" in caplog.text


# ---------------------------------------------------------
# Derived customer attributes
# ---------------------------------------------------------

def test_customer_age_details_are_calculated(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(
            date_of_birth="1990-05-20"
        )
    ])

    customer = result[0]

    assert isinstance(customer["age"], int)
    assert customer["is_adult"] is True
    assert customer["eligibility"] == "Eligible"
    assert customer["customer_segment"] != "Unknown"


def test_missing_dob_returns_unknown_age_details(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(date_of_birth=None)
    ])

    customer = result[0]

    assert customer["age"] == "Unknown"
    assert customer["is_adult"] is None
    assert customer["eligibility"] == "Not Eligible"
    assert customer["customer_segment"] == "Unknown"


def test_missing_wallet_returns_unknown_wallet_segment(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(wallet_balance=None)
    ])

    assert result[0]["wallet_segment"] == "Unknown"


def test_missing_wallet_returns_unknown_risk_details(
    mock_customer_validator
):

    result = transform_customers([
        create_customer(wallet_balance=None)
    ])

    customer = result[0]

    assert customer["risk_level"] == "Unknown"
    assert customer["risk_flag"] == "Unknown"


# ---------------------------------------------------------
# Input and response validator tests
# ---------------------------------------------------------

def test_empty_customer_list_returns_empty_list(
    mock_customer_validator
):

    result = transform_customers([])

    assert result == []


def test_none_input_is_passed_to_response_validator(
    mock_customer_validator
):

    mock_customer_validator.side_effect = None
    mock_customer_validator.return_value = []

    result = transform_customers()

    assert result == []

    mock_customer_validator.assert_called_once_with(
        data=None
    )


def test_invalid_input_type_raises_type_error(
    mock_customer_validator
):

    with pytest.raises(TypeError):

        transform_customers(
            customer_data="invalid input"
        )


def test_validator_returning_non_list_raises_type_error(
    mock_customer_validator
):

    mock_customer_validator.side_effect = None
    mock_customer_validator.return_value = {}

    with pytest.raises(TypeError):

        transform_customers([])


def test_validator_exception_is_propagated(
    mock_customer_validator
):

    mock_customer_validator.side_effect = ValueError(
        "Validation failed"
    )

    with pytest.raises(
        ValueError,
        match="Validation failed",
    ):

        transform_customers([])


def test_validator_returning_non_dictionary_record_raises_type_error(
    mock_customer_validator
):

    mock_customer_validator.side_effect = None
    mock_customer_validator.return_value = [
        "invalid customer"
    ]

    with pytest.raises(TypeError):

        transform_customers([])


# ---------------------------------------------------------
# Transformation summary
# ---------------------------------------------------------

def test_transformation_summary_is_logged(
    mock_customer_validator,
    caplog,
):

    with caplog.at_level(logging.INFO):

        transform_customers([
            create_customer()
        ])

    assert "Transformation completed" in caplog.text
    assert "total=1" in caplog.text
    assert "successful=1" in caplog.text
