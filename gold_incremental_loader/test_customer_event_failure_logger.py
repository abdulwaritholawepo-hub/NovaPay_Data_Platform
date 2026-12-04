
import sys
import os
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)

from gold_incremental_loader.customer_event_failure_logger import (
    record_customer_event_failure,
    record_customer_event_retry
)


engine = analytics_database_engine_connection()

if not engine:
    raise RuntimeError("Analytics database engine could not be created.")

# Generate a dedicated range of test event IDs.
TEST_EVENT_BASE = time.time_ns()
TEST_EVENT_COUNT = 10

TEST_CUSTOMER_ID = 2147483647
TEST_EVENT_SEQUENCE = 1

SUCCESS_MESSAGE = "Customer event failure successfully recorded."
DUPLICATE_MESSAGE = (
    "Failure record already exists for this event_id. "
    "No new record was inserted."
)


def get_test_event_id(offset):
    return TEST_EVENT_BASE + offset


def assert_true(condition, message):
    if not condition:
        raise AssertionError(message)


def expect_exception(expected_exception, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except expected_exception:
        return
    except Exception as error:
        raise AssertionError(
            f"Expected {expected_exception.__name__}, "
            f"but received {type(error).__name__}: {error}"
        ) from error

    raise AssertionError(
        f"Expected {expected_exception.__name__}, but no exception occurred."
    )


def fetch_failure_record(event_id):
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT
                event_id,
                retry_count,
                resolution_status,
                error_category,
                error_message
            FROM gold.customer_event_failure_log
            WHERE event_id = :event_id
        """), {"event_id": event_id}).mappings().one_or_none()


def fetch_retry_history(event_id):
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT
                event_id,
                attempt_number,
                retry_outcome,
                error_category,
                error_message
            FROM gold.customer_event_retry_history
            WHERE event_id = :event_id
            ORDER BY attempt_number
        """), {"event_id": event_id}).mappings().all()


def create_failure_record(event_id):
    result = record_customer_event_failure(
        engine,
        TEST_CUSTOMER_ID,
        event_id,
        TEST_EVENT_SEQUENCE,
        "TEST_ERROR",
        "Test customer event processing failure."
    )

    assert_true(
        result == SUCCESS_MESSAGE,
        f"Unexpected failure-recording result: {result}"
    )


def simulate_failed_retry_completion(event_id, attempt_number):
    """
    Test-only simulation of a failed retry completion.

    This will be replaced by the actual
    complete_customer_event_retry() function later.
    """

    with engine.begin() as conn:

        history_update = conn.execute(text("""
            UPDATE gold.customer_event_retry_history
            SET retry_outcome = 'FAILED',
                error_category = 'TEST_RETRY_ERROR',
                error_message = 'Simulated retry failure.'
            WHERE event_id = :event_id
              AND attempt_number = :attempt_number
              AND retry_outcome = 'IN_PROGRESS'
        """), {
            "event_id": event_id,
            "attempt_number": attempt_number
        })

        assert_true(
            history_update.rowcount == 1,
            "Expected exactly one IN_PROGRESS retry history record."
        )

        failure_update = conn.execute(text("""
            UPDATE gold.customer_event_failure_log
            SET resolution_status = 'OPEN',
                error_category = 'TEST_RETRY_ERROR',
                error_message = 'Simulated retry failure.',
                last_failed_at = SYSUTCDATETIME()
            WHERE event_id = :event_id
        """), {"event_id": event_id})

        assert_true(
            failure_update.rowcount == 1,
            "Expected exactly one failure record to be updated."
        )


try:

    print("\n========== FAILURE RECORDING TESTS ==========\n")

    # -------------------------------------------------
    # TEST 1: Initial failure recording
    # -------------------------------------------------

    event_id = get_test_event_id(1)

    result = record_customer_event_failure(
        engine,
        TEST_CUSTOMER_ID,
        event_id,
        TEST_EVENT_SEQUENCE,
        "DATABASE_ERROR",
        "Initial database processing failure."
    )

    assert_true(result == SUCCESS_MESSAGE, "Initial failure recording failed.")

    record = fetch_failure_record(event_id)

    assert_true(record is not None, "Failure record was not created.")
    assert_true(record["retry_count"] == 0, "Initial retry_count must be 0.")
    assert_true(record["resolution_status"] == "OPEN", "Initial status must be OPEN.")

    print("PASS: Initial failure recording")

    # -------------------------------------------------
    # TEST 2: Duplicate failure recording
    # -------------------------------------------------

    duplicate_result = record_customer_event_failure(
        engine,
        TEST_CUSTOMER_ID,
        event_id,
        TEST_EVENT_SEQUENCE,
        "DATABASE_ERROR",
        "Duplicate failure attempt."
    )

    assert_true(
        duplicate_result == DUPLICATE_MESSAGE,
        "Duplicate failure detection failed."
    )

    history = fetch_retry_history(event_id)

    assert_true(len(history) == 0, "Duplicate recording created unexpected retry history.")

    print("PASS: Duplicate failure detection")

    # -------------------------------------------------
    # TEST 3: Failure logger input validation
    # -------------------------------------------------

    invalid_failure_inputs = [
        (True, 100, 1, "ERROR", "Message", TypeError),
        (TEST_CUSTOMER_ID, True, 1, "ERROR", "Message", TypeError),
        (TEST_CUSTOMER_ID, 100, True, "ERROR", "Message", TypeError),
        (0, 100, 1, "ERROR", "Message", ValueError),
        (TEST_CUSTOMER_ID, 0, 1, "ERROR", "Message", ValueError),
        (TEST_CUSTOMER_ID, 100, 0, "ERROR", "Message", ValueError),
        (TEST_CUSTOMER_ID, 100, 1, "", "Message", ValueError),
        (TEST_CUSTOMER_ID, 100, 1, "ERROR", "   ", ValueError),
        (TEST_CUSTOMER_ID, 100, 1, 123, "Message", TypeError),
        (TEST_CUSTOMER_ID, 100, 1, "ERROR", 123, TypeError)
    ]

    for customer_id, event_id_input, sequence, category, message, exception in invalid_failure_inputs:

        expect_exception(
            exception,
            record_customer_event_failure,
            engine,
            customer_id,
            event_id_input,
            sequence,
            category,
            message
        )

    print("PASS: Failure logger input validation")

    print("\n========== RETRY INITIATION TESTS ==========\n")

    # -------------------------------------------------
    # TEST 4: First retry
    # -------------------------------------------------

    first_attempt = record_customer_event_retry(engine, event_id)

    assert_true(first_attempt == 1, "First retry must return attempt number 1.")

    record = fetch_failure_record(event_id)
    history = fetch_retry_history(event_id)

    assert_true(record["retry_count"] == 1, "Retry count should be 1.")
    assert_true(record["resolution_status"] == "RETRYING", "Status should be RETRYING.")
    assert_true(len(history) == 1, "Expected one retry history record.")
    assert_true(history[0]["attempt_number"] == 1, "Incorrect first attempt number.")
    assert_true(history[0]["retry_outcome"] == "IN_PROGRESS", "First attempt should be IN_PROGRESS.")

    print("PASS: First retry initiation")

    # -------------------------------------------------
    # TEST 5: Retry cannot start while RETRYING
    # -------------------------------------------------

    expect_exception(
        ValueError,
        record_customer_event_retry,
        engine,
        event_id
    )

    print("PASS: Retry rejected while status is RETRYING")

    # -------------------------------------------------
    # TEST 6: Second retry
    # -------------------------------------------------

    simulate_failed_retry_completion(event_id, 1)

    second_attempt = record_customer_event_retry(engine, event_id)

    assert_true(second_attempt == 2, "Second retry must return attempt number 2.")

    record = fetch_failure_record(event_id)
    history = fetch_retry_history(event_id)

    assert_true(record["retry_count"] == 2, "Retry count should be 2.")
    assert_true(record["resolution_status"] == "RETRYING", "Status should be RETRYING.")
    assert_true(len(history) == 2, "Expected two retry history records.")
    assert_true(history[1]["attempt_number"] == 2, "Incorrect second attempt number.")
    assert_true(history[1]["retry_outcome"] == "IN_PROGRESS", "Second attempt should be IN_PROGRESS.")

    print("PASS: Second retry initiation")

    # -------------------------------------------------
    # TEST 7: Third retry
    # -------------------------------------------------

    simulate_failed_retry_completion(event_id, 2)

    third_attempt = record_customer_event_retry(engine, event_id)

    assert_true(third_attempt == 3, "Third retry must return attempt number 3.")

    record = fetch_failure_record(event_id)
    history = fetch_retry_history(event_id)

    assert_true(record["retry_count"] == 3, "Retry count should be 3.")
    assert_true(record["resolution_status"] == "RETRYING", "Status should be RETRYING.")
    assert_true(len(history) == 3, "Expected three retry history records.")
    assert_true(history[2]["attempt_number"] == 3, "Incorrect third attempt number.")
    assert_true(history[2]["retry_outcome"] == "IN_PROGRESS", "Third attempt should be IN_PROGRESS.")

    print("PASS: Third retry initiation")

    # -------------------------------------------------
    # TEST 8: Fourth retry rejected
    # -------------------------------------------------

    simulate_failed_retry_completion(event_id, 3)

    expect_exception(
        ValueError,
        record_customer_event_retry,
        engine,
        event_id
    )

    record = fetch_failure_record(event_id)
    history = fetch_retry_history(event_id)

    assert_true(record["retry_count"] == 3, "Retry count must remain 3.")
    assert_true(record["resolution_status"] == "OPEN", "Status should remain OPEN.")
    assert_true(len(history) == 3, "Fourth retry must not create history.")

    print("PASS: Fourth retry rejected")

    # -------------------------------------------------
    # TEST 9: Missing failure record
    # -------------------------------------------------

    missing_event_id = get_test_event_id(9)

    expect_exception(
        ValueError,
        record_customer_event_retry,
        engine,
        missing_event_id
    )

    print("PASS: Missing failure record rejected")

    # -------------------------------------------------
    # TEST 10: Retry rejected for RESOLVED and ABANDONED
    # -------------------------------------------------

    for offset, status in [(2, "RESOLVED"), (3, "ABANDONED")]:

        status_event_id = get_test_event_id(offset)

        create_failure_record(status_event_id)

        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE gold.customer_event_failure_log
                SET resolution_status = :status
                WHERE event_id = :event_id
            """), {
                "status": status,
                "event_id": status_event_id
            })

        expect_exception(
            ValueError,
            record_customer_event_retry,
            engine,
            status_event_id
        )

        record = fetch_failure_record(status_event_id)
        history = fetch_retry_history(status_event_id)

        assert_true(
            record["resolution_status"] == status,
            f"Status unexpectedly changed from {status}."
        )

        assert_true(
            record["retry_count"] == 0,
            "Retry count changed for an ineligible status."
        )

        assert_true(
            len(history) == 0,
            "Retry history was unexpectedly created."
        )

    print("PASS: RESOLVED and ABANDONED statuses reject retries")

    # -------------------------------------------------
    # TEST 11: Retry initiation input validation
    # -------------------------------------------------

    invalid_retry_inputs = [
        (True, TypeError),
        ("100", TypeError),
        (0, ValueError),
        (-1, ValueError)
    ]

    for invalid_event_id, exception in invalid_retry_inputs:

        expect_exception(
            exception,
            record_customer_event_retry,
            engine,
            invalid_event_id
        )

    print("PASS: Retry initiation input validation")

    # -------------------------------------------------
    # TEST 12: Retry history INSERT failure rolls back
    # -------------------------------------------------

    rollback_event_id = get_test_event_id(4)

    create_failure_record(rollback_event_id)

    # Insert an existing attempt 1 to deliberately cause
    # a duplicate (event_id, attempt_number) constraint violation.

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO gold.customer_event_retry_history(
                event_id,
                attempt_number,
                attempted_at,
                retry_outcome,
                error_category,
                error_message
            )
            VALUES(
                :event_id,
                1,
                SYSUTCDATETIME(),
                'IN_PROGRESS',
                NULL,
                NULL
            )
        """), {"event_id": rollback_event_id})

    expect_exception(
        IntegrityError,
        record_customer_event_retry,
        engine,
        rollback_event_id
    )

    record = fetch_failure_record(rollback_event_id)
    history = fetch_retry_history(rollback_event_id)

    assert_true(record["retry_count"] == 0, "Rollback failed: retry_count changed.")
    assert_true(record["resolution_status"] == "OPEN", "Rollback failed: status changed.")
    assert_true(len(history) == 1, "Pre-existing retry history should remain unchanged.")

    print("PASS: Retry initiation transaction rollback")

    print("\n========== ALL TESTS PASSED ==========\n")


finally:

    print("\nCleaning up dedicated test records...")

    with engine.begin() as conn:

        conn.execute(text("""
            DELETE FROM gold.customer_event_retry_history
            WHERE event_id >= :base_event_id
              AND event_id < :end_event_id
        """), {
            "base_event_id": TEST_EVENT_BASE,
            "end_event_id": TEST_EVENT_BASE + TEST_EVENT_COUNT
        })

        conn.execute(text("""
            DELETE FROM gold.customer_event_failure_log
            WHERE event_id >= :base_event_id
              AND event_id < :end_event_id
        """), {
            "base_event_id": TEST_EVENT_BASE,
            "end_event_id": TEST_EVENT_BASE + TEST_EVENT_COUNT
        })

    print("Test records cleaned up.")

    engine.dispose()
