import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import text

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)
import gold_incremental_loader.customer_event_transaction_coordinator as coordinator_module


# ---------------------------------------------------------
# TEST CONFIGURATION
# ---------------------------------------------------------

analytics_engine = analytics_database_engine_connection()

TEST_CUSTOMER_IDS = [
    990001,
    990002,
    990003,
    990004,
    990005,
    990006,
    990007
]

passed_tests = 0
failed_tests = 0


# ---------------------------------------------------------
# ASSERTION HELPERS
# ---------------------------------------------------------

def assert_equal(actual, expected, message):
    if actual != expected:
        raise AssertionError(
            f"{message} Expected: {expected}; Actual: {actual}"
        )


def assert_raises(expected_exception, function, message):
    try:
        function()
    except expected_exception:
        return
    except Exception as exc:
        raise AssertionError(
            f"{message} Expected {expected_exception.__name__}, "
            f"but received {type(exc).__name__}: {exc}"
        ) from exc

    raise AssertionError(
        f"{message} Expected {expected_exception.__name__}, "
        "but no exception was raised."
    )


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

def build_customer_snapshot(customer_id):
    return {
        "customer_id": customer_id,
        "account_number": f"990001{customer_id}",
        "first_name": "Test",
        "last_name": "Customer",
        "full_name": "Test Customer",
        "customer_initials": "TC",
        "gender": "Male",
        "date_of_birth": date(1995, 4, 15),
        "age": 31,
        "is_adult": True,
        "eligibility": "Eligible",
        "customer_segment": "Standard",
        "phone_number": f"0809900{customer_id}",
        "email_domain": "example.com",
        "account_status": "Active",
        "wallet_balance": Decimal("1250.00"),
        "wallet_segment": "Low",
        "risk_level": "Low",
        "risk_flag": "0",
        "created_at": datetime(2024, 1, 1, 10, 0, 0),
        "account_tenure_days": 707,
        "customer_lifetime_stage": "Established"
    }


def build_transformed_event(
    customer_id,
    event_sequence,
    event_type,
    effective_at,
    transformed_customer,
    event_id
):
    return {
        "transformed_customer": transformed_customer,
        "event_metadata": {
            "event_id": event_id,
            "customer_id": customer_id,
            "event_sequence": event_sequence,
            "event_type": event_type,
            "effective_at": effective_at,
            "recorded_at": datetime.now()
        }
    }


# ---------------------------------------------------------
# DATABASE HELPERS
# ---------------------------------------------------------

def create_checkpoint(customer_id, last_event_sequence=0):
    with analytics_engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO gold.customer_incremental_checkpoint
                    (customer_id, last_event_sequence)
                VALUES
                    (:customer_id, :last_event_sequence)
            """),
            {
                "customer_id": customer_id,
                "last_event_sequence": last_event_sequence
            }
        )


def get_checkpoint(customer_id):
    with analytics_engine.connect() as conn:
        return conn.execute(
            text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        ).scalar_one_or_none()


def get_customer_versions(customer_id):
    with analytics_engine.connect() as conn:
        return conn.execute(
            text("""
                SELECT
                    customer_id,
                    phone_number,
                    valid_from,
                    valid_to,
                    is_current
                FROM gold.dim_customer
                WHERE customer_id = :customer_id
                ORDER BY valid_from
            """),
            {"customer_id": customer_id}
        ).mappings().all()


def cleanup_test_customer(customer_id):
    with analytics_engine.begin() as conn:
        conn.execute(
            text("""
                DELETE FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        )

        conn.execute(
            text("""
                DELETE FROM gold.dim_customer
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        )


def cleanup_all_test_customers():
    for customer_id in TEST_CUSTOMER_IDS:
        cleanup_test_customer(customer_id)


# ---------------------------------------------------------
# TEST 1: SUCCESSFUL CUSTOMER INSERT
# ---------------------------------------------------------

def test_successful_customer_insert():
    customer_id = TEST_CUSTOMER_IDS[0]
    cleanup_test_customer(customer_id)
    create_checkpoint(customer_id, 0)

    effective_at = datetime(2026, 1, 1, 10, 0, 0)

    event = build_transformed_event(
        customer_id=customer_id,
        event_sequence=1,
        event_type="customer_insert",
        effective_at=effective_at,
        transformed_customer=build_customer_snapshot(customer_id),
        event_id=990001
    )

    result = coordinator_module.process_customer_event_transaction(
        analytics_engine,
        event,
        expected_sequence=0
    )

    assert_equal(
        result,
        "INSERTED",
        "Customer INSERT should return INSERTED."
    )

    versions = get_customer_versions(customer_id)

    assert_equal(
        len(versions),
        1,
        "Customer INSERT should create exactly one Gold version."
    )

    assert_equal(
        versions[0]["is_current"],
        True,
        "Inserted customer version should be current."
    )

    assert_equal(
        get_checkpoint(customer_id),
        1,
        "Checkpoint should advance to sequence 1."
    )


# ---------------------------------------------------------
# TEST 2: SUCCESSFUL CUSTOMER UPDATE
# ---------------------------------------------------------

def test_successful_customer_update():
    customer_id = TEST_CUSTOMER_IDS[1]
    cleanup_test_customer(customer_id)
    create_checkpoint(customer_id, 0)

    initial_snapshot = build_customer_snapshot(customer_id)

    insert_event = build_transformed_event(
        customer_id,
        1,
        "customer_insert",
        datetime(2026, 1, 1, 10, 0, 0),
        initial_snapshot,
        990002
    )

    coordinator_module.process_customer_event_transaction(
        analytics_engine,
        insert_event,
        expected_sequence=0
    )

    updated_snapshot = build_customer_snapshot(customer_id)
    updated_snapshot["phone_number"] = "08012345678"

    update_effective_at = datetime(2026, 2, 1, 10, 0, 0)

    update_event = build_transformed_event(
        customer_id,
        2,
        "customer_update",
        update_effective_at,
        updated_snapshot,
        990003
    )

    result = coordinator_module.process_customer_event_transaction(
        analytics_engine,
        update_event,
        expected_sequence=1
    )

    assert_equal(
        result,
        "UPDATED",
        "Customer UPDATE should return UPDATED."
    )

    versions = get_customer_versions(customer_id)

    assert_equal(
        len(versions),
        2,
        "Tracked update should create a second Gold version."
    )

    assert_equal(
        sum(1 for row in versions if row["is_current"]),
        1,
        "Exactly one Gold version should be current."
    )

    assert_equal(
        versions[0]["is_current"],
        False,
        "Previous Gold version should be expired."
    )

    assert_equal(
        versions[0]["valid_to"],
        update_effective_at,
        "Previous version should expire at effective_at."
    )

    assert_equal(
        versions[1]["phone_number"],
        "08012345678",
        "New Gold version should contain the updated phone number."
    )

    assert_equal(
        get_checkpoint(customer_id),
        2,
        "Checkpoint should advance to sequence 2."
    )


# ---------------------------------------------------------
# TEST 3: UNCHANGED EVENT STILL ADVANCES CHECKPOINT
# ---------------------------------------------------------

def test_unchanged_event_advances_checkpoint():
    customer_id = TEST_CUSTOMER_IDS[2]
    cleanup_test_customer(customer_id)
    create_checkpoint(customer_id, 0)

    snapshot = build_customer_snapshot(customer_id)

    insert_event = build_transformed_event(
        customer_id,
        1,
        "customer_insert",
        datetime(2026, 1, 1, 10, 0, 0),
        snapshot,
        990004
    )

    coordinator_module.process_customer_event_transaction(
        analytics_engine,
        insert_event,
        expected_sequence=0
    )

    unchanged_event = build_transformed_event(
        customer_id,
        2,
        "customer_update",
        datetime(2026, 2, 1, 10, 0, 0),
        build_customer_snapshot(customer_id),
        990005
    )

    result = coordinator_module.process_customer_event_transaction(
        analytics_engine,
        unchanged_event,
        expected_sequence=1
    )

    assert_equal(
        result,
        "UNCHANGED",
        "Unchanged event should return UNCHANGED."
    )

    versions = get_customer_versions(customer_id)

    assert_equal(
        len(versions),
        1,
        "Unchanged event must not create another Gold version."
    )

    assert_equal(
        get_checkpoint(customer_id),
        2,
        "Checkpoint must advance even when Gold is unchanged."
    )


# ---------------------------------------------------------
# TEST 4: CHECKPOINT CONFLICT PREVENTS SCD2 PROCESSING
# ---------------------------------------------------------

def test_checkpoint_conflict():
    customer_id = TEST_CUSTOMER_IDS[3]
    cleanup_test_customer(customer_id)
    create_checkpoint(customer_id, 0)

    event = build_transformed_event(
        customer_id,
        2,
        "customer_insert",
        datetime(2026, 1, 1, 10, 0, 0),
        build_customer_snapshot(customer_id),
        990006
    )

    assert_raises(
        coordinator_module.CheckpointConflictError,
        lambda: coordinator_module.process_customer_event_transaction(
            analytics_engine,
            event,
            expected_sequence=1
        ),
        "Checkpoint conflict should reject processing."
    )

    assert_equal(
        len(get_customer_versions(customer_id)),
        0,
        "Checkpoint conflict must not create a Gold version."
    )

    assert_equal(
        get_checkpoint(customer_id),
        0,
        "Checkpoint must remain unchanged after conflict."
    )


# ---------------------------------------------------------
# TEST 5: SCD2 FAILURE ROLLS BACK TRANSACTION
# ---------------------------------------------------------

def test_scd2_failure_rolls_back_transaction():
    customer_id = TEST_CUSTOMER_IDS[4]
    cleanup_test_customer(customer_id)
    create_checkpoint(customer_id, 0)

    # UPDATE without an existing current Gold record must fail.
    event = build_transformed_event(
        customer_id,
        1,
        "customer_update",
        datetime(2026, 1, 1, 10, 0, 0),
        build_customer_snapshot(customer_id),
        990007
    )

    assert_raises(
        ValueError,
        lambda: coordinator_module.process_customer_event_transaction(
            analytics_engine,
            event,
            expected_sequence=0
        ),
        "SCD2 should reject an UPDATE without a current Gold record."
    )

    assert_equal(
        len(get_customer_versions(customer_id)),
        0,
        "Failed SCD2 operation must leave no Gold version."
    )

    assert_equal(
        get_checkpoint(customer_id),
        0,
        "Checkpoint must remain unchanged after SCD2 failure."
    )


# ---------------------------------------------------------
# TEST 6: CHECKPOINT ADVANCEMENT FAILURE ROLLS BACK SCD2
# ---------------------------------------------------------

def test_checkpoint_failure_rolls_back_scd2():
    customer_id = TEST_CUSTOMER_IDS[5]
    cleanup_test_customer(customer_id)
    create_checkpoint(customer_id, 0)

    event = build_transformed_event(
        customer_id,
        1,
        "customer_insert",
        datetime(2026, 1, 1, 10, 0, 0),
        build_customer_snapshot(customer_id),
        990008
    )

    with patch.object(
        coordinator_module,
        "advance_customer_checkpoint",
        side_effect=RuntimeError(
            "Simulated checkpoint advancement failure."
        )
    ):
        assert_raises(
            RuntimeError,
            lambda: coordinator_module.process_customer_event_transaction(
                analytics_engine,
                event,
                expected_sequence=0
            ),
            "Checkpoint advancement failure should propagate."
        )

    assert_equal(
        len(get_customer_versions(customer_id)),
        0,
        "SCD2 INSERT must roll back when checkpoint advancement fails."
    )

    assert_equal(
        get_checkpoint(customer_id),
        0,
        "Checkpoint must remain unchanged after rollback."
    )


# ---------------------------------------------------------
# TEST 7: MISSING CHECKPOINT REJECTS PROCESSING
# ---------------------------------------------------------

def test_missing_checkpoint():
    customer_id = TEST_CUSTOMER_IDS[6]
    cleanup_test_customer(customer_id)

    event = build_transformed_event(
        customer_id,
        1,
        "customer_insert",
        datetime(2026, 1, 1, 10, 0, 0),
        build_customer_snapshot(customer_id),
        990009
    )

    assert_raises(
        ValueError,
        lambda: coordinator_module.process_customer_event_transaction(
            analytics_engine,
            event,
            expected_sequence=0
        ),
        "Missing checkpoint should reject event processing."
    )

    assert_equal(
        len(get_customer_versions(customer_id)),
        0,
        "Missing checkpoint must not create a Gold version."
    )

    assert_equal(
        get_checkpoint(customer_id),
        None,
        "Missing checkpoint must remain missing."
    )


# ---------------------------------------------------------
# TEST RUNNER
# ---------------------------------------------------------

def run_test(test_name, test_function):
    global passed_tests, failed_tests

    try:
        test_function()
        passed_tests += 1
        print(f"PASS: {test_name}")

    except Exception as exc:
        failed_tests += 1
        print(f"FAIL: {test_name}")
        print(f"Reason: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    try:
        cleanup_all_test_customers()

        run_test(
            "Successful customer INSERT",
            test_successful_customer_insert
        )

        run_test(
            "Successful customer UPDATE",
            test_successful_customer_update
        )

        run_test(
            "Unchanged event advances checkpoint",
            test_unchanged_event_advances_checkpoint
        )

        run_test(
            "Checkpoint conflict prevents SCD2 processing",
            test_checkpoint_conflict
        )

        run_test(
            "SCD2 failure rolls back transaction",
            test_scd2_failure_rolls_back_transaction
        )

        run_test(
            "Checkpoint advancement failure rolls back SCD2",
            test_checkpoint_failure_rolls_back_scd2
        )

        run_test(
            "Missing checkpoint rejects processing",
            test_missing_checkpoint
        )

    finally:
        cleanup_all_test_customers()

        print("\n" + "=" * 55)
        print("CUSTOMER EVENT TRANSACTION COORDINATOR TEST RESULTS")
        print("=" * 55)
        print(f"Passed: {passed_tests}")
        print(f"Failed: {failed_tests}")
        print(f"Total:  {passed_tests + failed_tests}")
        print("=" * 55)

        if failed_tests == 0:
            print("ALL TRANSACTION COORDINATOR TESTS PASSED.")
        else:
            print("SOME TRANSACTION COORDINATOR TESTS FAILED.")
