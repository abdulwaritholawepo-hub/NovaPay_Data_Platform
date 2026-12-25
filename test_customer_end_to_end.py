
import sys
import os
from decimal import Decimal
from pprint import pprint

from sqlalchemy import text

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)
from production_database.update_db import update_customer

from gold_batch_loader.customer_incremental_checkpoint_initializer import (
    initialize_customer_incremental_checkpoints
)
from gold_incremental_loader.customer_event_pipeline_orchestrator import (
    run_customer_event_pipeline
)


# Controlled test configuration
CUSTOMER_ID = 10
EXPECTED_INITIAL_SEQUENCE = 1
EXPECTED_INITIAL_WALLET_BALANCE = Decimal("85400.00")
NEW_WALLET_BALANCE = Decimal("85401.00")


def run_end_to_end_test():

    production_engine = None
    analytics_engine = None

    try:
        production_engine = production_database_engine_connection()
        analytics_engine = analytics_database_engine_connection()

        # ---------------------------------------------------------
        # STEP 1: Ensure checkpoint initialization is up to date
        # ---------------------------------------------------------

        initialize_customer_incremental_checkpoints(
            production_engine=production_engine,
            analytics_engine=analytics_engine
        )

        # ---------------------------------------------------------
        # STEP 2: Verify the starting state before creating an event
        # ---------------------------------------------------------

        with production_engine.connect() as production_conn:

            customer = production_conn.execute(
                text("""
                    SELECT customer_id, wallet_balance
                    FROM dbo.Customers
                    WHERE customer_id = :customer_id
                """),
                {"customer_id": CUSTOMER_ID}
            ).mappings().one_or_none()

            if customer is None:
                raise AssertionError(
                    f"Customer {CUSTOMER_ID} does not exist."
                )

            current_event_sequence = production_conn.execute(
                text("""
                    SELECT MAX(event_sequence)
                    FROM dbo.CustomerChangeEvents
                    WHERE customer_id = :customer_id
                """),
                {"customer_id": CUSTOMER_ID}
            ).scalar_one()

        with analytics_engine.connect() as analytics_conn:

            initial_checkpoint = analytics_conn.execute(
                text("""
                    SELECT last_event_sequence
                    FROM gold.customer_incremental_checkpoint
                    WHERE customer_id = :customer_id
                """),
                {"customer_id": CUSTOMER_ID}
            ).scalar_one_or_none()

            initial_gold_record = analytics_conn.execute(
                text("""
                    SELECT wallet_balance, is_current
                    FROM gold.dim_customer
                    WHERE customer_id = :customer_id
                      AND is_current = 1
                """),
                {"customer_id": CUSTOMER_ID}
            ).mappings().one_or_none()

        if initial_checkpoint != EXPECTED_INITIAL_SEQUENCE:
            raise AssertionError(
                f"Expected initial checkpoint "
                f"{EXPECTED_INITIAL_SEQUENCE}, got {initial_checkpoint}. "
                "Check the test customer's state before running."
            )

        if current_event_sequence != EXPECTED_INITIAL_SEQUENCE:
            raise AssertionError(
                f"Expected production event sequence "
                f"{EXPECTED_INITIAL_SEQUENCE}, got {current_event_sequence}. "
                "There may already be an unprocessed event."
            )

        if Decimal(str(customer["wallet_balance"])) != (
            EXPECTED_INITIAL_WALLET_BALANCE
        ):
            raise AssertionError(
                "The production wallet balance is not the expected "
                f"starting value: {customer['wallet_balance']}."
            )

        if initial_gold_record is None:
            raise AssertionError(
                "No current Gold record exists for the test customer."
            )

        if Decimal(str(initial_gold_record["wallet_balance"])) != (
            EXPECTED_INITIAL_WALLET_BALANCE
        ):
            raise AssertionError(
                "The current Gold wallet balance does not match "
                "the expected starting value."
            )

        print("\nSTEP 1 PASSED: Starting state verified.")

        # ---------------------------------------------------------
        # STEP 3: Generate one legitimate customer update
        # ---------------------------------------------------------

        with production_engine.begin() as production_conn:

            event_metadata = update_customer(
                conn=production_conn,
                customer_id=CUSTOMER_ID,
                phone_number=None,
                wallet_balance=NEW_WALLET_BALANCE,
                account_status=None
            )

        if event_metadata is None:
            raise AssertionError(
                "update_customer() did not create a customer event."
            )

        print("\nSTEP 2 PASSED: Customer update and event created.")

        print("Generated event metadata:")
        pprint(event_metadata)

        # ---------------------------------------------------------
        # STEP 4: Verify the event was committed to production
        # ---------------------------------------------------------

        event_id = event_metadata["event_id"]
        expected_event_sequence = EXPECTED_INITIAL_SEQUENCE + 1

        with production_engine.connect() as production_conn:

            production_event = production_conn.execute(
                text("""
                    SELECT
                        event_id,
                        customer_id,
                        event_type,
                        event_sequence,
                        wallet_balance
                    FROM dbo.CustomerChangeEvents
                    WHERE event_id = :event_id
                """),
                {"event_id": event_id}
            ).mappings().one_or_none()

        if production_event is None:
            raise AssertionError(
                "The generated event was not found in production."
            )

        if production_event["event_sequence"] != expected_event_sequence:
            raise AssertionError(
                "Unexpected production event sequence."
            )

        if Decimal(str(production_event["wallet_balance"])) != (
            NEW_WALLET_BALANCE
        ):
            raise AssertionError(
                "The event snapshot contains an unexpected wallet balance."
            )

        print("\nSTEP 3 PASSED: Production event verified.")

        # ---------------------------------------------------------
        # STEP 5: Execute the actual customer event pipeline
        # ---------------------------------------------------------

        pipeline_summary = run_customer_event_pipeline(
            analytics_engine=analytics_engine,
            production_engine=production_engine
        )

        (
            valid_events_count,
            invalid_events_count,
            total_events_retrieved,
            successfully_processed_count,
            unchanged_events_count,
            failed_events_count,
            retry_attempts_count,
            invalid_checkpoints_count,
            blocked_customers_count,
            retry_log_reconciliation_issues
        ) = pipeline_summary

        customer_pipeline_report = {
            "total_events_retrieved": total_events_retrieved,
            "valid_events": valid_events_count,
            "invalid_events": invalid_events_count,
            "successfully_processed": successfully_processed_count,
            "unchanged_events": unchanged_events_count,
            "failed_events": failed_events_count,
            "retry_attempts": retry_attempts_count,
            "invalid_checkpoints": invalid_checkpoints_count,
            "blocked_customers": blocked_customers_count,
            "retry_log_reconciliation_issues":
                retry_log_reconciliation_issues
        }

        print("\nPipeline execution report:")
        pprint(customer_pipeline_report)

        # ---------------------------------------------------------
        # STEP 6: Verify checkpoint advancement
        # ---------------------------------------------------------

        with analytics_engine.connect() as analytics_conn:

            final_checkpoint = analytics_conn.execute(
                text("""
                    SELECT last_event_sequence
                    FROM gold.customer_incremental_checkpoint
                    WHERE customer_id = :customer_id
                """),
                {"customer_id": CUSTOMER_ID}
            ).scalar_one_or_none()

            # -----------------------------------------------------
            # STEP 7: Verify the new current Gold record
            # -----------------------------------------------------

            current_gold_records = analytics_conn.execute(
                text("""
                    SELECT
                        customer_id,
                        wallet_balance,
                        valid_from,
                        valid_to,
                        is_current
                    FROM gold.dim_customer
                    WHERE customer_id = :customer_id
                      AND is_current = 1
                """),
                {"customer_id": CUSTOMER_ID}
            ).mappings().all()

            expired_gold_records = analytics_conn.execute(
                text("""
                    SELECT
                        customer_id,
                        wallet_balance,
                        valid_from,
                        valid_to,
                        is_current
                    FROM gold.dim_customer
                    WHERE customer_id = :customer_id
                      AND is_current = 0
                """),
                {"customer_id": CUSTOMER_ID}
            ).mappings().all()

        if final_checkpoint != expected_event_sequence:
            raise AssertionError(
                f"Expected checkpoint {expected_event_sequence}, "
                f"got {final_checkpoint}."
            )

        if len(current_gold_records) != 1:
            raise AssertionError(
                "Expected exactly one current Gold record, "
                f"found {len(current_gold_records)}."
            )

        current_gold_record = current_gold_records[0]

        if Decimal(str(current_gold_record["wallet_balance"])) != (
            NEW_WALLET_BALANCE
        ):
            raise AssertionError(
                "The current Gold record has the wrong wallet balance."
            )

        if len(expired_gold_records) < 1:
            raise AssertionError(
                "No expired Gold record was found after the update."
            )

        if not any(
            Decimal(str(record["wallet_balance"]))
            == EXPECTED_INITIAL_WALLET_BALANCE
            for record in expired_gold_records
        ):
            raise AssertionError(
                "The previous Gold version was not found with "
                "the original wallet balance."
            )

        if valid_events_count < 1 or successfully_processed_count < 1:
            raise AssertionError(
                "The pipeline did not report successful event processing."
            )

        print("\nSTEP 4 PASSED: Checkpoint advanced to sequence 2.")
        print("STEP 5 PASSED: New Gold SCD Type 2 record verified.")
        print("STEP 6 PASSED: Previous Gold version is expired.")

        print("\n" + "=" * 60)
        print("CUSTOMER END-TO-END TEST PASSED")
        print("=" * 60)

        return customer_pipeline_report

    finally:

        if production_engine is not None:
            production_engine.dispose()

        if analytics_engine is not None:
            analytics_engine.dispose()


if __name__ == "__main__":
    report = run_end_to_end_test()
    pprint(report)
