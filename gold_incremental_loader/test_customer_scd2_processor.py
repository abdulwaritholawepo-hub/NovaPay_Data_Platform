import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)

from gold_incremental_loader.customer_scd2_processor import (
    apply_customer_scd2_change
)


# ---------------------------------------------------------
# TEST CONFIGURATION
# ---------------------------------------------------------

TEST_CUSTOMER_IDS = [
    990001,
    990002,
    990003,
    990004,
    990005,
    990006,
]

BASE_EFFECTIVE_AT = datetime(2026, 1, 1, 10, 0, 0)

UPDATE_EFFECTIVE_AT = datetime(2026, 2, 1, 10, 0, 0)


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

def create_customer_snapshot(customer_id):
    return {
        "customer_id": customer_id,
        "account_number": f"TEST{customer_id}",
        "first_name": "Test",
        "last_name": "Customer",
        "full_name": "Test Customer",
        "customer_initials": "TC",
        "gender": "Male",
        "date_of_birth": date(1995, 5, 15),
        "age": 30,
        "is_adult": True,
        "eligibility": "Eligible",
        "customer_segment": "Standard",
        "phone_number": "08012345678",
        "email_domain": "example.com",
        "account_status": "Active",
        "wallet_balance": Decimal("1000.00"),
        "wallet_segment": "Low Value",
        "risk_level": "Low",
        "risk_flag": "0",
        "created_at": datetime(2025, 1, 1, 10, 0, 0),
        "account_tenure_days": 365,
        "customer_lifetime_stage": "Established",
    }


# ---------------------------------------------------------
# DATABASE HELPERS
# ---------------------------------------------------------

def get_customer_records(engine, customer_id):
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT *
            FROM gold.dim_customer
            WHERE customer_id = :customer_id
            ORDER BY valid_from
        """), {"customer_id": customer_id}).mappings().all()


def cleanup_test_records(engine):
    with engine.begin() as conn:
        conn.execute(text("""
            DELETE FROM gold.dim_customer
            WHERE customer_id IN (
                990001, 990002, 990003,
                990004, 990005, 990006
            )
        """))


def verify_no_existing_test_records(engine):
    with engine.connect() as conn:
        existing_records = conn.execute(text("""
            SELECT customer_id
            FROM gold.dim_customer
            WHERE customer_id IN (
                990001, 990002, 990003,
                990004, 990005, 990006
            )
        """)).scalars().all()

    if existing_records:
        raise RuntimeError(
            f"Test customer IDs already exist in Gold: {existing_records}. "
            "Choose unused test IDs before running the script."
        )


def insert_initial_customer(engine, customer_id):
    snapshot = create_customer_snapshot(customer_id)

    with engine.begin() as conn:
        result = apply_customer_scd2_change(
            conn,
            snapshot,
            BASE_EFFECTIVE_AT,
            "customer_insert"
        )

    assert result == "INSERTED"

    return snapshot


# ---------------------------------------------------------
# TEST 1: INITIAL CUSTOMER INSERT
# ---------------------------------------------------------

def test_initial_customer_insert(engine):
    customer_id = 990001
    snapshot = create_customer_snapshot(customer_id)

    with engine.begin() as conn:
        result = apply_customer_scd2_change(
            conn,
            snapshot,
            BASE_EFFECTIVE_AT,
            "customer_insert"
        )

    assert result == "INSERTED"

    records = get_customer_records(engine, customer_id)

    assert len(records) == 1

    record = records[0]

    assert record["customer_id"] == customer_id
    assert record["first_name"] == "Test"
    assert record["valid_from"] == BASE_EFFECTIVE_AT
    assert record["valid_to"] is None
    assert record["is_current"] is True

    print("PASS: Initial customer INSERT creates one current Gold version.")


# ---------------------------------------------------------
# TEST 2: UPDATE WITH TRACKED ATTRIBUTE CHANGES
# ---------------------------------------------------------

def test_customer_update_with_changes(engine):
    customer_id = 990002

    insert_initial_customer(engine, customer_id)

    updated_snapshot = create_customer_snapshot(customer_id)

    existing_record = get_customer_records(engine, customer_id)[0]


    tracked_attributes = [
        "first_name",
        "last_name",
        "gender",
        "date_of_birth",
        "phone_number",
        "email_domain",
        "account_status",
        "eligibility",
        "customer_segment",
        "wallet_balance",
        "wallet_segment",
        "risk_level",
        "risk_flag",
        "customer_lifetime_stage",
    ]

    print("\nDEBUG: Comparing tracked attributes")

    for attribute in tracked_attributes:
        existing_value = existing_record[attribute]
        incoming_value = updated_snapshot[attribute]

        if existing_value != incoming_value:
            print(
                f"DIFFERENCE: {attribute}: "
                f"Gold={existing_value!r} "
                f"Incoming={incoming_value!r} "
                f"Gold type={type(existing_value).__name__} "
                f"Incoming type={type(incoming_value).__name__}"
            )

        updated_snapshot["phone_number"] = "08098765432"
        updated_snapshot["wallet_balance"] = Decimal("2500.00")

    with engine.begin() as conn:
        result = apply_customer_scd2_change(
            conn,
            updated_snapshot,
            UPDATE_EFFECTIVE_AT,
            "customer_update"
        )

    assert result == "UPDATED"

    records = get_customer_records(engine, customer_id)

    assert len(records) == 2

    old_record = records[0]
    new_record = records[1]

    assert old_record["valid_from"] == BASE_EFFECTIVE_AT
    assert old_record["valid_to"] == UPDATE_EFFECTIVE_AT
    assert old_record["is_current"] is False

    assert new_record["valid_from"] == UPDATE_EFFECTIVE_AT
    assert new_record["valid_to"] is None
    assert new_record["is_current"] is True

    assert new_record["phone_number"] == "08098765432"
    assert new_record["wallet_balance"] == Decimal("2500.00")

    assert sum(bool(record["is_current"]) for record in records) == 1

    print("PASS: Tracked attribute changes create a new SCD Type 2 version.")


# ---------------------------------------------------------
# TEST 3: UPDATE WITHOUT TRACKED ATTRIBUTE CHANGES
# ---------------------------------------------------------

def test_unchanged_customer_update(engine):
    customer_id = 990003

    insert_initial_customer(engine, customer_id)

    updated_snapshot = create_customer_snapshot(customer_id)

    with engine.begin() as conn:
        result = apply_customer_scd2_change(
            conn,
            updated_snapshot,
            UPDATE_EFFECTIVE_AT,
            "customer_update"
        )

    assert result == "UNCHANGED"

    records = get_customer_records(engine, customer_id)

    assert len(records) == 1

    assert records[0]["valid_from"] == BASE_EFFECTIVE_AT
    assert records[0]["valid_to"] is None
    assert records[0]["is_current"] is True

    print("PASS: Unchanged event does not create another Gold version.")


# ---------------------------------------------------------
# TEST 4: UPDATE ONLY UNTRACKED ATTRIBUTES
# ---------------------------------------------------------

def test_update_untracked_attributes_only(engine):
    customer_id = 990004

    insert_initial_customer(engine, customer_id)

    updated_snapshot = create_customer_snapshot(customer_id)

    # account_number is not in the agreed 14 tracked attributes.
    updated_snapshot["account_number"] = "UPDATED990004"

    with engine.begin() as conn:
        result = apply_customer_scd2_change(
            conn,
            updated_snapshot,
            UPDATE_EFFECTIVE_AT,
            "customer_update"
        )

    assert result == "UNCHANGED"

    records = get_customer_records(engine, customer_id)

    assert len(records) == 1
    assert records[0]["account_number"] == f"TEST{customer_id}"
    assert records[0]["valid_to"] is None
    assert records[0]["is_current"] is True

    print("PASS: Untracked attribute changes do not create a new version.")


# ---------------------------------------------------------
# TEST 5: INVALID INPUTS AND EVENT COMBINATIONS
# ---------------------------------------------------------

def test_invalid_inputs_and_event_combinations(engine):
    customer_id = 990005

    insert_initial_customer(engine, customer_id)

    snapshot = create_customer_snapshot(customer_id)

    # Existing customer cannot receive another INSERT.
    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                snapshot,
                UPDATE_EFFECTIVE_AT,
                "customer_insert"
            )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Expected ValueError for duplicate customer_insert."
        )

    # Missing customer cannot receive an UPDATE.
    missing_customer_snapshot = create_customer_snapshot(999999)

    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                missing_customer_snapshot,
                UPDATE_EFFECTIVE_AT,
                "customer_update"
            )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Expected ValueError for update without a current Gold record."
        )

    # Unsupported event type.
    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                snapshot,
                UPDATE_EFFECTIVE_AT,
                "customer_delete"
            )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Expected ValueError for unsupported event type."
        )

    # Missing required customer attribute.
    incomplete_snapshot = create_customer_snapshot(customer_id)
    del incomplete_snapshot["email_domain"]

    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                incomplete_snapshot,
                UPDATE_EFFECTIVE_AT,
                "customer_update"
            )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Expected ValueError for missing required customer attribute."
        )

    # Boolean customer ID must be rejected.
    invalid_snapshot = create_customer_snapshot(customer_id)
    invalid_snapshot["customer_id"] = True

    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                invalid_snapshot,
                UPDATE_EFFECTIVE_AT,
                "customer_update"
            )
    except TypeError:
        pass
    else:
        raise AssertionError(
            "Expected TypeError for boolean customer_id."
        )

    # Invalid effective_at must be rejected.
    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                snapshot,
                "2026-02-01",
                "customer_update"
            )
    except TypeError:
        pass
    else:
        raise AssertionError(
            "Expected TypeError for non-datetime effective_at."
        )

    records = get_customer_records(engine, customer_id)

    assert len(records) == 1
    assert records[0]["is_current"] is True
    assert records[0]["valid_to"] is None

    print("PASS: Invalid inputs and event combinations are rejected.")


# ---------------------------------------------------------
# TEST 6: ROLLBACK WHEN NEW VERSION INSERT FAILS
# ---------------------------------------------------------

def test_update_rollback_on_failed_insert(engine):
    customer_id = 990006

    insert_initial_customer(engine, customer_id)

    updated_snapshot = create_customer_snapshot(customer_id)

    updated_snapshot["phone_number"] = "08055555555"

    # wallet_balance is tracked, so this update proceeds to
    # expiration. The invalid numeric value should cause SQL
    # Server to reject the subsequent INSERT.
    updated_snapshot["wallet_balance"] = "NOT_A_VALID_NUMBER"

    failure_occurred = False

    try:
        with engine.begin() as conn:
            apply_customer_scd2_change(
                conn,
                updated_snapshot,
                UPDATE_EFFECTIVE_AT,
                "customer_update"
            )

    except SQLAlchemyError:
        failure_occurred = True

    assert failure_occurred, (
        "Expected SQLAlchemyError when inserting an invalid wallet_balance."
    )

    records = get_customer_records(engine, customer_id)

    # The transaction must roll back the previous expiration.
    assert len(records) == 1

    record = records[0]

    assert record["valid_from"] == BASE_EFFECTIVE_AT
    assert record["valid_to"] is None
    assert record["is_current"] is True
    assert record["phone_number"] == "08012345678"
    assert record["wallet_balance"] == Decimal("1000.00")

    print("PASS: Failed new-version INSERT rolls back the old-version expiration.")


# ---------------------------------------------------------
# MAIN TEST EXECUTION
# ---------------------------------------------------------

def main():
    engine = analytics_database_engine_connection()

    if engine is None:
        raise RuntimeError("Analytics database engine could not be created.")

    verify_no_existing_test_records(engine)

    tests = [
        test_initial_customer_insert,
        test_customer_update_with_changes,
        test_unchanged_customer_update,
        test_update_untracked_attributes_only,
        test_invalid_inputs_and_event_combinations,
        test_update_rollback_on_failed_insert,
    ]

    passed_tests = 0

    try:
        for test in tests:
            test(engine)
            passed_tests += 1

        print("\nALL CUSTOMER SCD2 PROCESSOR TESTS PASSED.")
        print(f"Total passed: {passed_tests}/{len(tests)}")

    except Exception:
        print(
            f"\nTEST FAILURE: {passed_tests}/{len(tests)} tests passed."
        )
        raise

    finally:
        cleanup_test_records(engine)
        print("Test records cleaned up.")


if __name__ == "__main__":
    main()
