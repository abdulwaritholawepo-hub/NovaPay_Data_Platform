
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from decimal import Decimal
from pprint import pprint

from sqlalchemy import text

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)
from production_database.update_db import update_customer
from gold_incremental_loader.customer_event_pipeline_orchestrator import (
    run_customer_event_pipeline
)


# ---------------------------------------------------------
# TEST CONFIGURATION
# ---------------------------------------------------------

CUSTOMER_ID = 10
EXPECTED_WALLET_BALANCE = Decimal("85401.00")
EXPECTED_EVENT_SEQUENCE = 2
EXPECTED_CHECKPOINT_SEQUENCE = 2


# ---------------------------------------------------------
# DATABASE SNAPSHOT HELPERS
# ---------------------------------------------------------

def get_production_event_state(production_engine):
    with production_engine.connect() as conn:
        event_count = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM dbo.CustomerChangeEvents
                WHERE customer_id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        ).scalar_one()

        max_sequence = conn.execute(
            text("""
                SELECT MAX(event_sequence)
                FROM dbo.CustomerChangeEvents
                WHERE customer_id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        ).scalar_one()

    return event_count, max_sequence


def get_checkpoint_state(analytics_engine):
    with analytics_engine.connect() as conn:
        checkpoint = conn.execute(
            text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        ).scalar_one()

    return checkpoint


def get_gold_customer_history(analytics_engine):
    with analytics_engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT *
                FROM gold.dim_customer
                WHERE customer_id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        ).mappings().all()

    # Sort the complete history snapshot so comparison does not
    # depend on the database's row-return order.
    return sorted(
        [dict(row) for row in rows],
        key=lambda row: repr(sorted(row.items()))
    )


def verify(condition, message):
    if not condition:
        raise AssertionError(message)


# ---------------------------------------------------------
# TEST EXECUTION
# ---------------------------------------------------------

def execution():

    production_engine = None
    analytics_engine = None

    try:
        production_engine = production_database_engine_connection()
        analytics_engine = analytics_database_engine_connection()

        print("\nSTARTING CUSTOMER NO-OP TEST")
        print("=" * 60)

        # STEP 1: Verify the expected starting state.

        with production_engine.connect() as conn:
            customer = conn.execute(
                text("""
                    SELECT wallet_balance
                    FROM dbo.Customers
                    WHERE customer_id = :customer_id
                """),
                {"customer_id": CUSTOMER_ID}
            ).mappings().one()

        verify(
            Decimal(str(customer["wallet_balance"])) ==
            EXPECTED_WALLET_BALANCE,
            "Unexpected production wallet balance."
        )

        initial_event_count, initial_max_sequence = (
            get_production_event_state(production_engine)
        )

        verify(
            initial_max_sequence == EXPECTED_EVENT_SEQUENCE,
            "Unexpected production event sequence."
        )

        initial_checkpoint = get_checkpoint_state(analytics_engine)

        verify(
            initial_checkpoint == EXPECTED_CHECKPOINT_SEQUENCE,
            "Unexpected analytics checkpoint sequence."
        )

        initial_gold_history = get_gold_customer_history(
            analytics_engine
        )

        verify(
            len(initial_gold_history) > 0,
            "No Gold customer history exists."
        )

        print("STEP 1 PASSED: Starting state verified.")

        # STEP 2: Submit an update with the existing wallet balance.
        # This should not modify the customer or create an event.

        with production_engine.begin() as conn:
            result = update_customer(
                conn=conn,
                customer_id=CUSTOMER_ID,
                phone_number=None,
                wallet_balance=EXPECTED_WALLET_BALANCE,
                account_status=None
            )

        verify(
            result is None,
            "Expected update_customer() to return None for an unchanged update."
        )

        print("STEP 2 PASSED: Unchanged update was suppressed.")

        # STEP 3: Verify no production event was created.

        final_event_count, final_max_sequence = (
            get_production_event_state(production_engine)
        )

        verify(
            final_event_count == initial_event_count,
            "A new production event was unexpectedly created."
        )

        verify(
            final_max_sequence == initial_max_sequence,
            "Production event sequence changed unexpectedly."
        )

        print("STEP 3 PASSED: No additional production event was created.")

        # STEP 4: Run the actual pipeline.
        # It should retrieve zero events for this no-op.

        (
            valid_events,
            invalid_events,
            total_events,
            successfully_processed,
            unchanged_events,
            failed_events,
            retry_attempts,
            invalid_checkpoints,
            blocked_customers,
            reconciliation_issues
        ) = run_customer_event_pipeline(
            analytics_engine,
            production_engine
        )

        pipeline_report = {
            "total_events_retrieved": total_events,
            "valid_events": valid_events,
            "invalid_events": invalid_events,
            "successfully_processed": successfully_processed,
            "unchanged_events": unchanged_events,
            "failed_events": failed_events,
            "retry_attempts": retry_attempts,
            "invalid_checkpoints": invalid_checkpoints,
            "blocked_customers": blocked_customers,
            "retry_log_reconciliation_issues": reconciliation_issues
        }

        print("\nPipeline execution report:")
        pprint(pipeline_report)

        verify(
            total_events == 0,
            "The pipeline unexpectedly retrieved an event."
        )

        verify(
            valid_events == 0
            and invalid_events == 0
            and successfully_processed == 0
            and unchanged_events == 0
            and failed_events == 0
            and retry_attempts == 0
            and invalid_checkpoints == 0
            and blocked_customers == 0
            and reconciliation_issues == [],
            "Unexpected pipeline activity occurred."
        )

        print("STEP 4 PASSED: Pipeline correctly processed an empty batch.")

        # STEP 5: Verify checkpoint did not advance.

        final_checkpoint = get_checkpoint_state(analytics_engine)

        verify(
            final_checkpoint == initial_checkpoint,
            "Checkpoint changed despite no new event."
        )

        print("STEP 5 PASSED: Checkpoint remained unchanged.")

        # STEP 6: Verify Gold history was not modified.

        final_gold_history = get_gold_customer_history(
            analytics_engine
        )

        verify(
            final_gold_history == initial_gold_history,
            "Gold customer history changed unexpectedly."
        )

        print("STEP 6 PASSED: Gold SCD Type 2 history remained unchanged.")

        print("\n" + "=" * 60)
        print("CUSTOMER NO-OP TEST PASSED")
        print("=" * 60)

        pprint(pipeline_report)

    finally:
        if analytics_engine is not None:
            analytics_engine.dispose()

        if production_engine is not None:
            production_engine.dispose()


if __name__ == "__main__":
    execution()
