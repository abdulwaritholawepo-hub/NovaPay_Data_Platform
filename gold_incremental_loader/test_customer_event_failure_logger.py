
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
    record_customer_event_retry,
    complete_customer_event_retry
)


engine = analytics_database_engine_connection()

if not engine:
    raise RuntimeError("Analytics database engine could not be created.")


TEST_EVENT_BASE = time.time_ns()
TEST_EVENT_COUNT = 30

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


def start_retry(event_id):
    return record_customer_event_retry(
        analytics_engine=engine,
        event_id=event_id
    )


def complete_failed_retry(event_id, attempt_number, final_attempt=False):
    return complete_customer_event_retry(
        analytics_engine=engine,
        event_id=event_id,
        attempt_number=attempt_number,
        retry_outcome="FAILED",
        error_category="TEST_RETRY_ERROR",
        error_message="Simulated processing failure.",
        final_attempt=final_attempt
    )


def assert_parent_state(event_id, retry_count, status):
    record = fetch_failure_record(event_id)

    assert_true(record is not None, "Failure record is missing.")

    assert_true(
        record["retry_count"] == retry_count,
        f"Expected retry_count {retry_count}, received {record['retry_count']}."
    )

    assert_true(
        record["resolution_status"] == status,
        f"Expected status {status}, received {record['resolution_status']}."
    )

    return record


def assert_history_state(event_id, attempt_number, outcome):
    history = fetch_retry_history(event_id)

    matching_attempts = [
        item for item in history
        if item["attempt_number"] == attempt_number
    ]

    assert_true(
        len(matching_attempts) == 1,
        f"Expected exactly one history record for attempt {attempt_number}."
    )

    assert_true(
        matching_attempts[0]["retry_outcome"] == outcome,
        f"Expected retry outcome {outcome}."
    )

    return matching_attempts[0]


try:

    # =================================================
    # TEST 1: Initial failure recording
    # =================================================

    print("\n========== FAILURE RECORDING TESTS ==========\n")

    event_id = get_test_event_id(1)

    result = record_customer_event_failure(
        engine,
        TEST_CUSTOMER_ID,
        event_id,
        TEST_EVENT_SEQUENCE,
        "DATABASE_ERROR",
        "Initial database processing failure."
    )

    assert_true(result == SUCCESS_MESSAGE, "Failure recording failed.")

    assert_parent_state(event_id, 0, "OPEN")

    print("PASS: Initial failure recording")


    # =================================================
    # TEST 2: Duplicate failure recording
    # =================================================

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

    assert_true(
        len(fetch_retry_history(event_id)) == 0,
        "Duplicate failure recording unexpectedly created retry history."
    )

    print("PASS: Duplicate failure recording")


    # =================================================
    # TEST 3: Failure logger input validation
    # =================================================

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


    # =================================================
    # TEST 4: First retry initiation
    # =================================================

    print("\n========== RETRY INITIATION TESTS ==========\n")

    first_attempt = start_retry(event_id)

    assert_true(first_attempt == 1, "First attempt number should be 1.")

    assert_parent_state(event_id, 1, "RETRYING")
    assert_history_state(event_id, 1, "IN_PROGRESS")

    print("PASS: First retry initiation")


    # =================================================
    # TEST 5: Retry rejected while already RETRYING
    # =================================================

    expect_exception(
        ValueError,
        start_retry,
        event_id
    )

    assert_parent_state(event_id, 1, "RETRYING")

    assert_true(
        len(fetch_retry_history(event_id)) == 1,
        "Unexpected retry history record was created."
    )

    print("PASS: Retry rejected while RETRYING")


    # =================================================
    # TEST 6: Successful retry completion
    # =================================================

    print("\n========== RETRY COMPLETION TESTS ==========\n")

    success_event_id = get_test_event_id(2)

    create_failure_record(success_event_id)

    success_attempt = start_retry(success_event_id)

    complete_customer_event_retry(
        analytics_engine=engine,
        event_id=success_event_id,
        attempt_number=success_attempt,
        retry_outcome="SUCCEEDED",
        error_category=None,
        error_message=None
    )

    assert_parent_state(success_event_id, 1, "RESOLVED")

    successful_history = assert_history_state(
        success_event_id,
        1,
        "SUCCEEDED"
    )

    assert_true(
        successful_history["error_category"] is None,
        "Successful retry should not retain an error category."
    )

    assert_true(
        successful_history["error_message"] is None,
        "Successful retry should not retain an error message."
    )

    print("PASS: Successful retry completion")


    # =================================================
    # TEST 7: Failed retry completion, non-final
    # =================================================

    nonfinal_event_id = get_test_event_id(3)

    create_failure_record(nonfinal_event_id)

    nonfinal_attempt = start_retry(nonfinal_event_id)

    complete_failed_retry(
        nonfinal_event_id,
        nonfinal_attempt,
        final_attempt=False
    )

    assert_parent_state(nonfinal_event_id, 1, "OPEN")

    failed_history = assert_history_state(
        nonfinal_event_id,
        1,
        "FAILED"
    )

    assert_true(
        failed_history["error_category"] == "TEST_RETRY_ERROR",
        "Failed retry history has an incorrect error category."
    )

    assert_true(
        failed_history["error_message"] == "Simulated processing failure.",
        "Failed retry history has an incorrect error message."
    )

    print("PASS: Non-final failed retry completion")


    # =================================================
    # TEST 8: Retry can restart after non-final failure
    # =================================================

    second_attempt = start_retry(nonfinal_event_id)

    assert_true(
        second_attempt == 2,
        "Second retry should return attempt number 2."
    )

    assert_parent_state(nonfinal_event_id, 2, "RETRYING")

    assert_history_state(
        nonfinal_event_id,
        1,
        "FAILED"
    )

    assert_history_state(
        nonfinal_event_id,
        2,
        "IN_PROGRESS"
    )

    print("PASS: Retry restarts after non-final failure")


    # =================================================
    # TEST 9: Final failed retry completion
    # =================================================

    final_event_id = get_test_event_id(4)

    create_failure_record(final_event_id)

    final_attempt = start_retry(final_event_id)

    complete_failed_retry(
        final_event_id,
        final_attempt,
        final_attempt=True
    )

    assert_parent_state(final_event_id, 1, "FAILED")

    final_history = assert_history_state(
        final_event_id,
        1,
        "FAILED"
    )

    assert_true(
        final_history["error_category"] == "TEST_RETRY_ERROR",
        "Final failed retry has an incorrect error category."
    )

    print("PASS: Final failed retry completion")


    # =================================================
    # TEST 10: Three retry registrations and maximum
    # =================================================

    maximum_event_id = get_test_event_id(5)

    create_failure_record(maximum_event_id)

    for expected_attempt in range(1, 4):

        attempt_number = start_retry(maximum_event_id)

        assert_true(
            attempt_number == expected_attempt,
            "Incorrect retry attempt number."
        )

        complete_failed_retry(
            maximum_event_id,
            attempt_number,
            final_attempt=False
        )

        assert_parent_state(
            maximum_event_id,
            expected_attempt,
            "OPEN"
        )

        assert_history_state(
            maximum_event_id,
            expected_attempt,
            "FAILED"
        )

    expect_exception(
        ValueError,
        start_retry,
        maximum_event_id
    )

    assert_parent_state(maximum_event_id, 3, "OPEN")

    assert_true(
        len(fetch_retry_history(maximum_event_id)) == 3,
        "Maximum retry limit was exceeded."
    )

    print("PASS: Maximum three retry registrations enforced")


    # =================================================
    # TEST 11: Missing failure record
    # =================================================

    missing_event_id = get_test_event_id(6)

    expect_exception(
        ValueError,
        start_retry,
        missing_event_id
    )

    print("PASS: Missing failure record rejected")


    # =================================================
    # TEST 12: Ineligible parent statuses
    # =================================================

    for offset, status in [
        (7, "RESOLVED"),
        (8, "ABANDONED"),
        (9, "FAILED")
    ]:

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
            start_retry,
            status_event_id
        )

        record = assert_parent_state(status_event_id, 0, status)

        assert_true(
            len(fetch_retry_history(status_event_id)) == 0,
            "Retry history should not be created for an ineligible status."
        )

    print("PASS: Ineligible parent statuses reject retries")


    # =================================================
    # TEST 13: Retry initiation input validation
    # =================================================

    invalid_retry_inputs = [
        (True, TypeError),
        ("100", TypeError),
        (0, ValueError),
        (-1, ValueError)
    ]

    for invalid_event_id, exception in invalid_retry_inputs:

        expect_exception(
            exception,
            start_retry,
            invalid_event_id
        )

    print("PASS: Retry initiation input validation")


    # =================================================
    # TEST 14: Retry completion input validation
    # =================================================

    validation_event_id = get_test_event_id(10)

    create_failure_record(validation_event_id)

    validation_attempt = start_retry(validation_event_id)

    invalid_completion_inputs = [
        (
            {"event_id": True},
            TypeError
        ),
        (
            {"attempt_number": True},
            TypeError
        ),
        (
            {"attempt_number": 0},
            ValueError
        ),
        (
            {"retry_outcome": ""},
            ValueError
        ),
        (
            {"retry_outcome": "INVALID"},
            ValueError
        ),
        (
            {"retry_outcome": "FAILED", "error_category": None},
            TypeError
        ),
        (
            {"retry_outcome": "FAILED", "error_message": None},
            TypeError
        ),
        (
            {"retry_outcome": "FAILED", "error_category": " ", "error_message": "Message"},
            ValueError
        ),
        (
            {"retry_outcome": "FAILED", "error_category": "ERROR", "error_message": " "},
            ValueError
        ),
        (
            {"retry_outcome": "SUCCEEDED", "error_category": "ERROR"},
            ValueError
        ),
        (
            {"final_attempt": 1},
            TypeError
        )
    ]

    for overrides, exception in invalid_completion_inputs:

        arguments = {
            "analytics_engine": engine,
            "event_id": validation_event_id,
            "attempt_number": validation_attempt,
            "retry_outcome": "SUCCEEDED",
            "error_category": None,
            "error_message": None,
            "final_attempt": False
        }

        arguments.update(overrides)

        expect_exception(
            exception,
            complete_customer_event_retry,
            **arguments
        )

    assert_parent_state(validation_event_id, 1, "RETRYING")

    assert_history_state(
        validation_event_id,
        1,
        "IN_PROGRESS"
    )

    print("PASS: Retry completion input validation")


    # =================================================
    # TEST 15: Missing failure record during completion
    # =================================================

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        engine,
        get_test_event_id(11),
        1,
        "SUCCEEDED"
    )

    print("PASS: Missing failure record rejected during completion")


    # =================================================
    # TEST 16: Incorrect attempt number
    # =================================================

    mismatch_event_id = get_test_event_id(12)

    create_failure_record(mismatch_event_id)

    mismatch_attempt = start_retry(mismatch_event_id)

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        engine,
        mismatch_event_id,
        mismatch_attempt + 1,
        "SUCCEEDED"
    )

    assert_parent_state(mismatch_event_id, 1, "RETRYING")

    assert_history_state(
        mismatch_event_id,
        1,
        "IN_PROGRESS"
    )

    print("PASS: Incorrect attempt number rejected")


    # =================================================
    # TEST 17: Retry completion rejected for non-retrying
    # =================================================

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        engine,
        success_event_id,
        1,
        "SUCCEEDED"
    )

    print("PASS: Completion rejected when parent is not RETRYING")


    # =================================================
    # TEST 18: Already completed retry cannot be completed again
    # =================================================

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        engine,
        success_event_id,
        1,
        "SUCCEEDED"
    )

    print("PASS: Duplicate retry completion rejected")


    # =================================================
    # TEST 19: Retry initiation transaction rollback
    # =================================================

    print("\n========== TRANSACTION ROLLBACK TESTS ==========\n")

    rollback_event_id = get_test_event_id(13)

    create_failure_record(rollback_event_id)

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
        start_retry,
        rollback_event_id
    )

    assert_parent_state(rollback_event_id, 0, "OPEN")

    assert_true(
        len(fetch_retry_history(rollback_event_id)) == 1,
        "Pre-existing retry history should remain unchanged."
    )

    print("PASS: Retry initiation transaction rollback")


    print("\n========== ALL CUSTOMER EVENT FAILURE LOGGER TESTS PASSED ==========\n")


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
