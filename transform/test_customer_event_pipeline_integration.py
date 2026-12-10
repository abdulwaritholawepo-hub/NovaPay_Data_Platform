
import sys
import os
import uuid
import secrets
import copy

from datetime import datetime, date, timezone
from decimal import Decimal

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)

from production_database.production_DB_connection import (
    production_database_engine_connection
)

from production_database.customer_creation import create_customer
from production_database.update_db import update_customer

from transform.pending_customer_event_retrieval_component import (
    retrieve_and_validate_customer_events
)

from transform.customer_event_transformer import (
    transform_customer_events
)

from gold_incremental_loader.customer_event_transaction_coordinator import (
    process_customer_event_transaction
)

from gold_incremental_loader.customer_checkpoint_advancement import (
    CheckpointConflictError
)

from gold_incremental_loader.customer_event_failure_logger import (
    record_customer_event_failure,
    record_customer_event_retry,
    complete_customer_event_retry
)


# ============================================================
# TEST CONFIGURATION
# ============================================================

analytics_engine = analytics_database_engine_connection()
production_engine = production_database_engine_connection()

test_customer_ids = []
test_account_numbers = []

passed = 0
failed = 0
skipped = 0

test_results = []


# ============================================================
# TEST UTILITIES
# ============================================================

def run_test(test_name, test_function):
    global passed, failed

    print(f"\nRUNNING: {test_name}")

    try:
        test_function()

        passed += 1
        test_results.append((test_name, "PASSED"))

        print(f"PASS: {test_name}")

    except Exception as exc:
        failed += 1
        test_results.append((test_name, "FAILED"))

        print(f"FAIL: {test_name}")
        print(f"Reason: {type(exc).__name__}: {exc}")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def generate_account_number():
    return str(secrets.randbelow(10**10)).zfill(10)


def generate_valid_phone(last_digit):
    return f"0801234567{last_digit}"


def create_test_customer_data(account_number, phone_number, suffix):

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    return {
        "first_name": "Integration",
        "last_name": f"Customer{suffix}",
        "email": (
            f"novapay.integration."
            f"{uuid.uuid4().hex[:12]}@example.com"
        ),
        "phone_number": phone_number,
        "date_of_birth": date(1995, 6, 15),
        "gender": "Male",
        "account_number": account_number,
        "wallet_balance": Decimal("50000.00"),
        "account_status": "Active",
        "created_at": now
    }


def get_customer_event_metadata(record):
    return record["event_metadata"]


def get_customer_snapshot(record):
    return record["customer_snapshot"]


def get_checkpoint(customer_id):

    with analytics_engine.connect() as conn:

        return conn.execute(
            text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        ).scalar_one()


def get_gold_customer_versions(customer_id):

    with analytics_engine.connect() as conn:

        return conn.execute(
            text("""
                SELECT
                    customer_key,
                    customer_id,
                    phone_number,
                    wallet_balance,
                    account_status,
                    valid_from,
                    valid_to,
                    is_current
                FROM gold.dim_customer
                WHERE customer_id = :customer_id
                ORDER BY valid_from, customer_key
            """),
            {"customer_id": customer_id}
        ).mappings().all()


def get_production_event_count(customer_id):

    with production_engine.connect() as conn:

        return conn.execute(
            text("""
                SELECT COUNT(*)
                FROM dbo.CustomerChangeEvents
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        ).scalar_one()


def get_failure_status(event_id):

    with analytics_engine.connect() as conn:

        return conn.execute(
            text("""
                SELECT resolution_status
                FROM gold.customer_event_failure_log
                WHERE event_id = :event_id
            """),
            {"event_id": event_id}
        ).scalar_one()


def get_retry_outcome(event_id, attempt_number):

    with analytics_engine.connect() as conn:

        return conn.execute(
            text("""
                SELECT retry_outcome
                FROM gold.customer_event_retry_history
                WHERE event_id = :event_id
                  AND attempt_number = :attempt_number
            """),
            {
                "event_id": event_id,
                "attempt_number": attempt_number
            }
        ).scalar_one()


def build_customer_id_filter(customer_ids):

    placeholders = ", ".join(
        f":customer_id_{i}"
        for i in range(len(customer_ids))
    )

    parameters = {
        f"customer_id_{i}": customer_id
        for i, customer_id in enumerate(customer_ids)
    }

    return placeholders, parameters


# ============================================================
# TEST DATA CREATION
# ============================================================

def create_test_customers():

    global customer_a_id, customer_b_id
    global account_a, account_b
    global initial_phone_a, updated_phone_a, initial_phone_b
    global event_a_records, event_b_records
    global transformed_a_events, transformed_b_events

    account_a = generate_account_number()
    account_b = generate_account_number()

    while account_b == account_a:
        account_b = generate_account_number()

    test_account_numbers.extend([account_a, account_b])

    initial_phone_a = generate_valid_phone(1)
    updated_phone_a = generate_valid_phone(2)
    initial_phone_b = generate_valid_phone(3)

    customer_a_data = create_test_customer_data(
        account_a,
        initial_phone_a,
        "A"
    )

    customer_b_data = create_test_customer_data(
        account_b,
        initial_phone_b,
        "B"
    )

    # Create customer A and its initial INSERT event.

    with production_engine.begin() as conn:

        customer_a_id = create_customer(
            conn,
            customer_a_data
        )

    if isinstance(customer_a_id, int):
        test_customer_ids.append(customer_a_id)

    require(
        isinstance(customer_a_id, int) and customer_a_id > 0,
        "Customer A creation did not return a valid customer ID."
    )

    # Create customer B and its initial INSERT event.

    with production_engine.begin() as conn:

        customer_b_id = create_customer(
            conn,
            customer_b_data
        )

    if isinstance(customer_b_id, int):
        test_customer_ids.append(customer_b_id)

    require(
        isinstance(customer_b_id, int) and customer_b_id > 0,
        "Customer B creation did not return a valid customer ID."
    )

    # Both customers start at incremental sequence zero.

    with analytics_engine.begin() as conn:

        for customer_id in test_customer_ids:

            conn.execute(
                text("""
                    INSERT INTO gold.customer_incremental_checkpoint (
                        customer_id,
                        last_event_sequence
                    )
                    VALUES (
                        :customer_id,
                        0
                    )
                """),
                {"customer_id": customer_id}
            )

    # Generate an UPDATE event for customer A.

    with production_engine.begin() as conn:

        update_metadata = update_customer(
            conn=conn,
            customer_id=customer_a_id,
            phone_number=updated_phone_a,
            wallet_balance=Decimal("75000.00"),
            account_status="Active"
        )

    require(
        isinstance(update_metadata, dict),
        "Customer A update did not return event metadata."
    )

    require(
        update_metadata["event_type"] == "customer_update",
        "Customer A update returned an unexpected event type."
    )

    require(
        update_metadata["event_sequence"] == 2,
        "Customer A update did not receive event sequence 2."
    )


# ============================================================
# TEST 1: CUSTOMER CREATION AND EVENT CAPTURE
# ============================================================

def test_customer_creation_and_event_capture():

    require(
        customer_a_id != customer_b_id,
        "The two test customers must have different IDs."
    )

    require(
        get_production_event_count(customer_a_id) == 2,
        "Customer A should have one INSERT and one UPDATE event."
    )

    require(
        get_production_event_count(customer_b_id) == 1,
        "Customer B should have exactly one INSERT event."
    )

    require(
        get_checkpoint(customer_a_id) == 0,
        "Customer A checkpoint should initially be zero."
    )

    require(
        get_checkpoint(customer_b_id) == 0,
        "Customer B checkpoint should initially be zero."
    )


# ============================================================
# TEST 2: EVENT RETRIEVAL AND TRANSFORMATION
# ============================================================

def test_retrieval_and_transformation():

    global event_a_records, event_b_records
    global transformed_a_events, transformed_b_events

    valid_records, invalid_records = (
        retrieve_and_validate_customer_events(
            analytics_engine,
            production_engine
        )
    )

    require(
        isinstance(valid_records, list),
        "Valid event records must be returned as a list."
    )

    require(
        isinstance(invalid_records, list),
        "Invalid event records must be returned as a list."
    )

    # Retrieval can return events belonging to other customers.
    # Restrict this integration test to its own customers.

    event_a_records = [
        record
        for record in valid_records
        if get_customer_snapshot(record)["customer_id"] == customer_a_id
    ]

    event_b_records = [
        record
        for record in valid_records
        if get_customer_snapshot(record)["customer_id"] == customer_b_id
    ]

    invalid_test_records = [
        record
        for record in invalid_records
        if (
            record.get("customer_snapshot", {}).get("customer_id")
            in test_customer_ids
        )
    ]

    require(
        not invalid_test_records,
        "One or more test customer events failed validation."
    )

    require(
        len(event_a_records) == 2,
        "Expected two valid events for customer A."
    )

    require(
        len(event_b_records) == 1,
        "Expected one valid event for customer B."
    )

    event_a_records.sort(
        key=lambda record: (
            get_customer_event_metadata(record)["event_sequence"]
        )
    )

    event_b_records.sort(
        key=lambda record: (
            get_customer_event_metadata(record)["event_sequence"]
        )
    )

    metadata_a = [
        get_customer_event_metadata(record)
        for record in event_a_records
    ]

    metadata_b = [
        get_customer_event_metadata(record)
        for record in event_b_records
    ]

    require(
        [item["event_sequence"] for item in metadata_a] == [1, 2],
        "Customer A event sequences are incorrect."
    )

    require(
        [item["event_sequence"] for item in metadata_b] == [1],
        "Customer B event sequence is incorrect."
    )

    # Confirm all six metadata fields are preserved.

    required_metadata = {
        "event_id",
        "event_type",
        "event_sequence",
        "effective_at",
        "recorded_at",
        "customer_id"
    }

    for metadata in metadata_a + metadata_b:

        require(
            required_metadata.issubset(metadata.keys()),
            "An event is missing one or more required metadata fields."
        )

    # Transform only the test customers' events.

    transformed_a_events = transform_customer_events(event_a_records)
    transformed_b_events = transform_customer_events(event_b_records)

    require(
        len(transformed_a_events) == 2,
        "Customer A transformation returned an unexpected number of events."
    )

    require(
        len(transformed_b_events) == 1,
        "Customer B transformation returned an unexpected number of events."
    )

    for event in transformed_a_events + transformed_b_events:

        require(
            "transformed_customer" in event,
            "Transformed event is missing transformed_customer."
        )

        require(
            "event_metadata" in event,
            "Transformed event is missing event_metadata."
        )

        require(
            event["transformed_customer"]["customer_id"]
            == event["event_metadata"]["customer_id"],
            "Transformed customer ID does not match event metadata."
        )

        account_number = (
            event["transformed_customer"]["account_number"]
        )

        require(
            len(account_number) == 10 and account_number.isdigit(),
            "Transformed account number is invalid."
        )

        phone_number = (
            event["transformed_customer"]["phone_number"]
        )

        require(
            phone_number.startswith("+234"),
            "Transformed phone number is not normalized correctly."
        )


# ============================================================
# TEST 3: CUSTOMER A INSERT AND UPDATE PROCESSING
# ============================================================

def test_customer_a_scd2_processing():

    # Process INSERT event, sequence 1.

    insert_result = process_customer_event_transaction(
        analytics_engine,
        transformed_a_events[0],
        expected_sequence=0
    )

    require(
        insert_result == "INSERTED",
        f"Expected INSERTED, received {insert_result}."
    )

    require(
        get_checkpoint(customer_a_id) == 1,
        "Checkpoint did not advance to sequence 1."
    )

    # Process UPDATE event, sequence 2.

    update_result = process_customer_event_transaction(
        analytics_engine,
        transformed_a_events[1],
        expected_sequence=1
    )

    require(
        update_result == "UPDATED",
        f"Expected UPDATED, received {update_result}."
    )

    require(
        get_checkpoint(customer_a_id) == 2,
        "Checkpoint did not advance to sequence 2."
    )

    versions = get_gold_customer_versions(customer_a_id)

    require(
        len(versions) == 2,
        "Expected exactly two SCD Type 2 versions."
    )

    old_version = versions[0]
    current_version = versions[1]

    require(
        old_version["is_current"] == False,
        "The original Gold version should no longer be current."
    )

    require(
        old_version["valid_to"] is not None,
        "The original Gold version should have a valid_to timestamp."
    )

    require(
        current_version["is_current"] == True,
        "The updated Gold version should be current."
    )

    require(
        current_version["valid_to"] is None,
        "The current Gold version should have no valid_to timestamp."
    )

    require(
        current_version["phone_number"] == "+2348012345672",
        "The current Gold version has an unexpected phone number."
    )

    require(
        Decimal(str(current_version["wallet_balance"]))
        == Decimal("75000.00"),
        "The current Gold version has an unexpected wallet balance."
    )


# ============================================================
# TEST 4: FAILED TRANSACTION AND RETRY RECOVERY
# ============================================================

def test_customer_b_failure_and_retry_recovery():

    original_event = transformed_b_events[0]

    event_metadata = original_event["event_metadata"]
    event_id = event_metadata["event_id"]

    # Track the event for test cleanup.

    # Create a separate copy with an invalid account number.
    # The value is 21 characters, exceeding VARCHAR(20).
    # This should cause SQL Server to raise a truncation error.

    invalid_event = copy.deepcopy(original_event)

    invalid_event["transformed_customer"]["account_number"] = (
        "123456789012345678901"
    )

    failure_occurred = False

    try:

        process_customer_event_transaction(
            analytics_engine,
            invalid_event,
            expected_sequence=0
        )

    except ProgrammingError as exc:

        error_message = str(exc)

        require(
            "String or binary data would be truncated" in error_message,
            (
                "The database raised ProgrammingError, but it was not "
                "the expected SQL Server truncation error. "
                f"Actual error: {error_message}"
            )
        )

        require(
            "account_number" in error_message,
            (
                "The truncation error did not identify account_number. "
                f"Actual error: {error_message}"
            )
        )

        failure_occurred = True

        print(
            "Expected SQL Server account_number truncation confirmed."
        )

    except Exception as exc:

        raise AssertionError(
            "The invalid account-number test raised an unexpected "
            f"exception type: {type(exc).__name__}: {exc}"
        ) from exc

    require(
        failure_occurred,
        "The deliberately invalid Gold INSERT unexpectedly succeeded."
    )

    # Confirm that the failed transaction rolled back.

    require(
        get_checkpoint(customer_b_id) == 0,
        "Checkpoint advanced despite the failed Gold transaction."
    )

    require(
        len(get_gold_customer_versions(customer_b_id)) == 0,
        "A Gold customer version remained after the failed transaction."
    )

    # Record the failure independently.

    record_customer_event_failure(
        analytics_engine=analytics_engine,
        customer_id=customer_b_id,
        event_id=event_id,
        event_sequence=1,
        error_category="INTEGRATION_TEST",
        error_message=(
            "Deliberately invalid account number during test."
        )
    )

    require(
        get_failure_status(event_id) == "OPEN",
        "The initial failure record should have OPEN status."
    )

    # Begin retry attempt.

    attempt_number = record_customer_event_retry(
        analytics_engine,
        event_id
    )

    require(
        attempt_number == 1,
        "The first retry should have attempt number 1."
    )

    # Process the original valid event through the normal coordinator.

    retry_result = process_customer_event_transaction(
        analytics_engine,
        original_event,
        expected_sequence=0
    )

    require(
        retry_result == "INSERTED",
        "The recovered event was not inserted successfully."
    )

    require(
        get_checkpoint(customer_b_id) == 1,
        "Customer B checkpoint did not advance after recovery."
    )

    # Mark retry successful only after Gold and checkpoint commit.

    complete_customer_event_retry(
        analytics_engine,
        event_id,
        attempt_number,
        "SUCCEEDED"
    )

    require(
        get_failure_status(event_id) == "RESOLVED",
        "The failure record was not resolved after successful recovery."
    )

    require(
        get_retry_outcome(event_id, attempt_number) == "SUCCEEDED",
        "Retry history does not record a successful outcome."
    )

    versions = get_gold_customer_versions(customer_b_id)

    require(
        len(versions) == 1,
        "Customer B should have exactly one Gold version after recovery."
    )

    require(
        versions[0]["is_current"] == True,
        "Customer B's recovered Gold version should be current."
    )


# ============================================================
# TEST 5: UNCHANGED UPDATE DOES NOT CREATE AN EVENT
# ============================================================

def test_unchanged_update_does_not_create_event():

    event_count_before = get_production_event_count(customer_a_id)

    with production_engine.begin() as conn:

        result = update_customer(
            conn=conn,
            customer_id=customer_a_id,
            phone_number=updated_phone_a,
            wallet_balance=Decimal("75000.00"),
            account_status="Active"
        )

    require(
        result is None,
        "An unchanged update should return None."
    )

    event_count_after = get_production_event_count(customer_a_id)

    require(
        event_count_after == event_count_before,
        "An unchanged update unexpectedly created a new event."
    )

    require(
        get_checkpoint(customer_a_id) == 2,
        "An unchanged update unexpectedly changed the checkpoint."
    )


# ============================================================
# TEST 6: REPLAY PROTECTION
# ============================================================

def test_replayed_event_is_rejected():

    versions_before = get_gold_customer_versions(customer_a_id)

    replay_rejected = False

    try:

        # Replay the already processed INSERT event.

        process_customer_event_transaction(
            analytics_engine,
            transformed_a_events[0],
            expected_sequence=0
        )

    except CheckpointConflictError:

        replay_rejected = True

    require(
        replay_rejected,
        "The previously processed event was not rejected."
    )

    versions_after = get_gold_customer_versions(customer_a_id)

    require(
        len(versions_after) == len(versions_before),
        "Replaying an event created an additional Gold version."
    )

    require(
        get_checkpoint(customer_a_id) == 2,
        "Replay unexpectedly changed the checkpoint."
    )


# ============================================================
# TEST 7: FINAL CUSTOMER AND CHECKPOINT VERIFICATION
# ============================================================

def test_final_pipeline_state():

    customer_a_versions = get_gold_customer_versions(customer_a_id)
    customer_b_versions = get_gold_customer_versions(customer_b_id)

    require(
        len(customer_a_versions) == 2,
        "Customer A should have two Gold versions."
    )

    require(
        len(customer_b_versions) == 1,
        "Customer B should have one Gold version."
    )

    require(
        get_checkpoint(customer_a_id) == 2,
        "Customer A final checkpoint should be 2."
    )

    require(
        get_checkpoint(customer_b_id) == 1,
        "Customer B final checkpoint should be 1."
    )

    require(
        get_production_event_count(customer_a_id) == 2,
        "Customer A should have exactly two production events."
    )

    require(
        get_production_event_count(customer_b_id) == 1,
        "Customer B should have exactly one production event."
    )


# ============================================================
# CLEANUP
# ============================================================

def cleanup_test_records():

    if not test_customer_ids:
        print("\nNo test customers were created. Cleanup not required.")
        return

    print("\nCleaning up integration test records...")

    placeholders, parameters = build_customer_id_filter(
        test_customer_ids
    )

    # Analytics cleanup.

    with analytics_engine.begin() as conn:

        # Delete retry history before its parent failure records.

        conn.execute(
            text(f"""
                DELETE retry_history
                FROM gold.customer_event_retry_history AS retry_history
                INNER JOIN gold.customer_event_failure_log AS failure_log
                    ON failure_log.event_id = retry_history.event_id
                WHERE failure_log.customer_id IN ({placeholders})
            """),
            parameters
        )

        # Delete failure logs directly by tracked customer IDs.
        # This does not depend on Gold customer records existing.

        conn.execute(
            text(f"""
                DELETE FROM gold.customer_event_failure_log
                WHERE customer_id IN ({placeholders})
            """),
            parameters
        )

        # Delete Gold customer records.

        conn.execute(
            text(f"""
                DELETE FROM gold.dim_customer
                WHERE customer_id IN ({placeholders})
            """),
            parameters
        )

        # Delete incremental checkpoints.

        conn.execute(
            text(f"""
                DELETE FROM gold.customer_incremental_checkpoint
                WHERE customer_id IN ({placeholders})
            """),
            parameters
        )

    # Production cleanup.

    with production_engine.begin() as conn:

        conn.execute(
            text(f"""
                DELETE FROM dbo.CustomerChangeEvents
                WHERE customer_id IN ({placeholders})
            """),
            parameters
        )

        conn.execute(
            text(f"""
                DELETE FROM dbo.Customers
                WHERE customer_id IN ({placeholders})
            """),
            parameters
        )

    print("Test records cleaned up.")


# ============================================================
# MAIN TEST EXECUTION
# ============================================================

def main():

    global passed, failed, skipped

    try:

        print("=" * 65)
        print("CUSTOMER EVENT PIPELINE INTEGRATION TESTS")
        print("=" * 65)

        print("\nCreating isolated test customers...")

        create_test_customers()

        print(f"Customer A ID: {customer_a_id}")
        print(f"Customer B ID: {customer_b_id}")

        run_test(
            "Customer creation and event capture",
            test_customer_creation_and_event_capture
        )

        if failed == 0:

            run_test(
                "Event retrieval and transformation",
                test_retrieval_and_transformation
            )

        else:

            print("SKIPPED: Event retrieval and transformation")
            skipped += 1

        if failed == 0:

            run_test(
                "Customer A INSERT and UPDATE SCD2 processing",
                test_customer_a_scd2_processing
            )

        else:

            print("SKIPPED: Customer A SCD2 processing")
            skipped += 1

        if failed == 0:

            run_test(
                "Customer B failed transaction and retry recovery",
                test_customer_b_failure_and_retry_recovery
            )

        else:

            print("SKIPPED: Customer B retry recovery")
            skipped += 1

        if failed == 0:

            run_test(
                "Unchanged update does not create an event",
                test_unchanged_update_does_not_create_event
            )

        else:

            print("SKIPPED: Unchanged update test")
            skipped += 1

        if failed == 0:

            run_test(
                "Previously processed event replay is rejected",
                test_replayed_event_is_rejected
            )

        else:

            print("SKIPPED: Replay protection test")
            skipped += 1

        if failed == 0:

            run_test(
                "Final pipeline state verification",
                test_final_pipeline_state
            )

        else:

            print("SKIPPED: Final pipeline verification")
            skipped += 1

    except Exception as exc:

        failed += 1

        test_results.append(
            ("Integration test setup", "FAILED")
        )

        print("\nINTEGRATION TEST SETUP FAILED")
        print(f"{type(exc).__name__}: {exc}")

    finally:

        try:

            cleanup_test_records()

        except Exception as cleanup_error:

            failed += 1

            test_results.append(
                ("Test cleanup", "FAILED")
            )

            print("\nCLEANUP FAILED")

            print(
                f"{type(cleanup_error).__name__}: {cleanup_error}"
            )

        print("\n" + "=" * 65)
        print("CUSTOMER EVENT PIPELINE INTEGRATION TEST RESULTS")
        print("=" * 65)

        for test_name, result in test_results:

            print(f"{result}: {test_name}")

        print("\nPassed:", passed)
        print("Failed:", failed)
        print("Skipped:", skipped)
        print("Total executed:", passed + failed)

        if failed == 0 and skipped == 0 and passed == 7:

            print("\nALL PIPELINE INTEGRATION TESTS PASSED.")

        else:

            print(
                "\nPIPELINE INTEGRATION TESTS INCOMPLETE "
                "OR CONTAIN FAILURES."
            )


if __name__ == "__main__":
    main()
