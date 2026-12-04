import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from time import time_ns

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)

from gold_incremental_loader.customer_event_failure_logger import (
    record_customer_event_failure,
    record_customer_event_retry,
    complete_customer_event_retry
)


analytics_engine = analytics_database_engine_connection()

# Keep all test event IDs unique.
test_event_ids = set()


def new_event_id():
    event_id = time_ns() % 8_000_000_000_000_000
    test_event_ids.add(event_id)
    return event_id


def create_failure_record(event_id):
    result = record_customer_event_failure(
        analytics_engine=analytics_engine,
        customer_id=900000000,
        event_id=event_id,
        event_sequence=1,
        error_category="TEST_ERROR",
        error_message="Initial test failure"
    )
    assert result == "Customer event failure successfully recorded."


def get_failure_record(event_id):
    with analytics_engine.connect() as conn:
        return conn.execute(text("""
            SELECT event_id, retry_count, error_category,
                   error_message, first_failed_at,
                   last_failed_at, resolution_status
            FROM gold.customer_event_failure_log
            WHERE event_id = :event_id
        """), {"event_id": event_id}).mappings().one_or_none()


def get_retry_history(event_id, attempt_number):
    with analytics_engine.connect() as conn:
        return conn.execute(text("""
            SELECT event_id, attempt_number, retry_outcome,
                   error_category, error_message
            FROM gold.customer_event_retry_history
            WHERE event_id = :event_id
              AND attempt_number = :attempt_number
        """), {
            "event_id": event_id,
            "attempt_number": attempt_number
        }).mappings().one_or_none()


def expect_exception(exception_type, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except exception_type:
        return
    raise AssertionError(
        f"Expected {exception_type.__name__}, but no such exception was raised."
    )


def test_successful_retry():
    event_id = new_event_id()
    create_failure_record(event_id)

    attempt_number = record_customer_event_retry(
        analytics_engine, event_id
    )
    assert attempt_number == 1

    result = complete_customer_event_retry(
        analytics_engine,
        event_id,
        attempt_number,
        "SUCCEEDED"
    )

    failure = get_failure_record(event_id)
    history = get_retry_history(event_id, 1)

    assert failure["resolution_status"] == "RESOLVED"
    assert failure["retry_count"] == 1

    # Previous failure details must remain available for auditing.
    assert failure["error_category"] == "TEST_ERROR"
    assert failure["error_message"] == "Initial test failure"

    assert history["retry_outcome"] == "SUCCEEDED"
    assert history["error_category"] is None
    assert history["error_message"] is None

    print("PASS Successful retry")


def test_failed_retry_and_recovery():
    event_id = new_event_id()
    create_failure_record(event_id)

    attempt_number = record_customer_event_retry(
        analytics_engine, event_id
    )

    complete_customer_event_retry(
        analytics_engine,
        event_id,
        attempt_number,
        "FAILED",
        "CONNECTION_ERROR",
        "Test retry failed again"
    )

    failure = get_failure_record(event_id)
    history = get_retry_history(event_id, 1)

    assert failure["resolution_status"] == "OPEN"
    assert failure["retry_count"] == 1
    assert failure["error_category"] == "CONNECTION_ERROR"
    assert failure["error_message"] == "Test retry failed again"

    assert history["retry_outcome"] == "FAILED"
    assert history["error_category"] == "CONNECTION_ERROR"
    assert history["error_message"] == "Test retry failed again"

    # A second retry should now be allowed.
    second_attempt = record_customer_event_retry(
        analytics_engine, event_id
    )
    assert second_attempt == 2

    complete_customer_event_retry(
        analytics_engine,
        event_id,
        second_attempt,
        "SUCCEEDED"
    )

    failure = get_failure_record(event_id)
    second_history = get_retry_history(event_id, 2)

    assert failure["resolution_status"] == "RESOLVED"
    assert failure["retry_count"] == 2

    # The latest error remains preserved after successful recovery.
    assert failure["error_category"] == "CONNECTION_ERROR"
    assert failure["error_message"] == "Test retry failed again"

    assert second_history["retry_outcome"] == "SUCCEEDED"

    print("PASS Failed retry and subsequent recovery")


def test_retry_completion_validation():
    event_id = new_event_id()
    create_failure_record(event_id)

    attempt_number = record_customer_event_retry(
        analytics_engine, event_id
    )

    # Invalid attempt number.
    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        attempt_number + 1,
        "SUCCEEDED"
    )

    # Invalid outcome.
    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        attempt_number,
        "INVALID"
    )

    # FAILED requires both error details.
    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        attempt_number,
        "FAILED",
        "",
        "Test error"
    )

    # SUCCEEDED must not receive error details.
    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        attempt_number,
        "SUCCEEDED",
        "TEST_ERROR",
        "Unexpected error"
    )

    # The retry must still be IN_PROGRESS.
    history = get_retry_history(event_id, attempt_number)
    assert history["retry_outcome"] == "IN_PROGRESS"

    print("PASS Retry completion validation")


def test_missing_failure_record():
    event_id = new_event_id()

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        1,
        "SUCCEEDED"
    )

    print("PASS Missing failure record rejected")


def test_missing_retry_history():
    event_id = new_event_id()
    create_failure_record(event_id)

    attempt_number = record_customer_event_retry(
        analytics_engine, event_id
    )

    # Remove the history record to simulate an inconsistent state.
    with analytics_engine.begin() as conn:
        conn.execute(text("""
            DELETE FROM gold.customer_event_retry_history
            WHERE event_id = :event_id
              AND attempt_number = :attempt_number
        """), {
            "event_id": event_id,
            "attempt_number": attempt_number
        })

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        attempt_number,
        "SUCCEEDED"
    )

    print("PASS Missing retry history rejected")


def test_retry_not_in_progress():
    event_id = new_event_id()
    create_failure_record(event_id)

    attempt_number = record_customer_event_retry(
        analytics_engine, event_id
    )

    complete_customer_event_retry(
        analytics_engine,
        event_id,
        attempt_number,
        "SUCCEEDED"
    )

    expect_exception(
        ValueError,
        complete_customer_event_retry,
        analytics_engine,
        event_id,
        attempt_number,
        "SUCCEEDED"
    )

    print("PASS Retry not in IN_PROGRESS status rejected")


def test_transaction_rollback():
    event_id = new_event_id()
    create_failure_record(event_id)

    attempt_number = record_customer_event_retry(
        analytics_engine, event_id
    )

    trigger_name = "trg_test_retry_completion_failure"

    try:
        # This temporary trigger forces the second UPDATE to fail.
        # The first retry-history UPDATE must consequently roll back.
        with analytics_engine.begin() as conn:
            conn.exec_driver_sql(f"""
                CREATE TRIGGER gold.{trigger_name}
                ON gold.customer_event_failure_log
                AFTER UPDATE
                AS
                BEGIN
                    IF EXISTS (
                        SELECT 1
                        FROM inserted
                        WHERE event_id = {event_id}
                    )
                    BEGIN
                        THROW 51000,
                            'Intentional test failure for rollback verification.',
                            1;
                    END
                END
            """)

        try:
            complete_customer_event_retry(
                analytics_engine,
                event_id,
                attempt_number,
                "SUCCEEDED"
            )
        except DBAPIError:
            pass
        else:
            raise AssertionError(
                "Expected the temporary trigger to cause a database error."
            )

    finally:
        # Always remove the temporary trigger.
        with analytics_engine.begin() as conn:
            conn.exec_driver_sql(
                f"DROP TRIGGER IF EXISTS gold.{trigger_name}"
            )

    failure = get_failure_record(event_id)
    history = get_retry_history(event_id, attempt_number)

    assert failure["resolution_status"] == "RETRYING"
    assert failure["retry_count"] == attempt_number
    assert history["retry_outcome"] == "IN_PROGRESS"

    print("PASS Retry completion transaction rollback")


def cleanup_test_records():
    if not test_event_ids:
        return

    with analytics_engine.begin() as conn:
        for event_id in test_event_ids:
            conn.execute(text("""
                DELETE FROM gold.customer_event_retry_history
                WHERE event_id = :event_id
            """), {"event_id": event_id})

            conn.execute(text("""
                DELETE FROM gold.customer_event_failure_log
                WHERE event_id = :event_id
            """), {"event_id": event_id})


if __name__ == "__main__":
    try:
        test_successful_retry()
        test_failed_retry_and_recovery()
        test_retry_completion_validation()
        test_missing_failure_record()
        test_missing_retry_history()
        test_retry_not_in_progress()
        test_transaction_rollback()

        print("\nALL CUSTOMER EVENT RETRY COMPLETION TESTS PASSED")

    finally:
        cleanup_test_records()
        print("Test records cleaned up.")
