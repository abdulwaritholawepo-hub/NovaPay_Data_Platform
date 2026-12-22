
import os
import sys
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)

import gold_incremental_loader.customer_event_transaction_coordinator as coordinator


@pytest.fixture
def analytics_engine():
    """
    Provide the analytics SQL Server connection for the integration test.

    The integration test must be explicitly enabled to prevent accidental
    execution against the database during ordinary pytest runs.
    """
    if os.getenv("NOVAPAY_RUN_SQLSERVER_INTEGRATION_TESTS") != "1":
        pytest.skip(
            "Set NOVAPAY_RUN_SQLSERVER_INTEGRATION_TESTS=1 "
            "to run SQL Server integration tests."
        )

    engine = analytics_database_engine_connection()

    try:
        yield engine
    finally:
        engine.dispose()


def test_scd2_changes_roll_back_when_checkpoint_advancement_fails(
    analytics_engine,
    monkeypatch
):
    """
    Verify that SCD Type 2 changes and checkpoint advancement share
    one transaction.

    The actual SCD Type 2 operation is allowed to execute. Checkpoint
    advancement is then deliberately made to fail.

    Both the SCD Type 2 changes and checkpoint must remain unchanged.
    """

    # Retrieve a customer with an existing current SCD2 record
    # and an existing incremental checkpoint.
    with analytics_engine.connect() as conn:
        customer_record = conn.execute(
            text("""
                SELECT TOP 1
                    d.*
                FROM gold.dim_customer AS d
                INNER JOIN gold.customer_incremental_checkpoint AS c
                    ON d.customer_id = c.customer_id
                WHERE d.is_current = 1
                ORDER BY d.customer_id
            """)
        ).mappings().first()

        assert customer_record is not None, (
            "No current customer with an incremental checkpoint "
            "was found for this integration test."
        )

        customer_id = customer_record["customer_id"]

        checkpoint_before = conn.execute(
            text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        ).scalar_one()

        customer_rows_before = conn.execute(
            text("""
                SELECT *
                FROM gold.dim_customer
                WHERE customer_id = :customer_id
                ORDER BY customer_key
            """),
            {"customer_id": customer_id}
        ).mappings().all()

    # Build the transformed customer from the existing database record.
    # Exclude SCD2-managed columns; the SCD2 component manages these itself.
    scd2_managed_columns = {
        "customer_key",
        "valid_from",
        "valid_to",
        "is_current"
    }

    transformed_customer = {
        key: value
        for key, value in customer_record.items()
        if key not in scd2_managed_columns
    }

    # Make a genuine business-data change so the SCD2 operation
    # creates a new version rather than returning UNCHANGED.
    current_wallet_balance = transformed_customer["wallet_balance"]

    transformed_customer["wallet_balance"] = (
        Decimal(str(current_wallet_balance)) + Decimal("1.00")
    )

    expected_sequence = checkpoint_before
    event_sequence = expected_sequence + 1

    event_effective_at = datetime.now() + timedelta(days=1)

    transformed_event = {
        "transformed_customer": transformed_customer,
        "event_metadata": {
            "customer_id": customer_id,
            "event_id": -999999,
            "event_sequence": event_sequence,
            "event_type": "customer_update",
            "effective_at": event_effective_at
        }
    }

    # Confirm that the actual SCD2 function runs before forcing
    # checkpoint advancement to fail.
    original_apply_scd2 = coordinator.apply_customer_scd2_change

    scd2_execution = {
        "called": False,
        "result": None
    }

    def tracked_apply_scd2(*args, **kwargs):
        result = original_apply_scd2(*args, **kwargs)

        scd2_execution["called"] = True
        scd2_execution["result"] = result

        return result

    def force_checkpoint_failure(*args, **kwargs):
        raise RuntimeError(
            "Deliberate checkpoint advancement failure for rollback test."
        )

    monkeypatch.setattr(
        coordinator,
        "apply_customer_scd2_change",
        tracked_apply_scd2
    )

    monkeypatch.setattr(
        coordinator,
        "advance_customer_checkpoint",
        force_checkpoint_failure
    )

    # Execute the real coordinator. The SCD2 operation should execute,
    # but the forced checkpoint failure should roll back the transaction.
    with pytest.raises(
        RuntimeError,
        match="Deliberate checkpoint advancement failure"
    ):
        coordinator.process_customer_event_transaction(
            analytics_engine=analytics_engine,
            transformed_event=transformed_event,
            expected_sequence=expected_sequence
        )

    assert scd2_execution["called"] is True, (
        "The SCD Type 2 operation did not execute before the failure."
    )

    assert scd2_execution["result"] in {
        "UPDATED",
        "INSERTED"
    }, (
        "The SCD Type 2 operation did not produce a database change."
    )

    # Verify that the SCD2 changes were rolled back.
    with analytics_engine.connect() as conn:
        customer_rows_after = conn.execute(
            text("""
                SELECT *
                FROM gold.dim_customer
                WHERE customer_id = :customer_id
                ORDER BY customer_key
            """),
            {"customer_id": customer_id}
        ).mappings().all()

        checkpoint_after = conn.execute(
            text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """),
            {"customer_id": customer_id}
        ).scalar_one()

    assert [dict(row) for row in customer_rows_after] == [
        dict(row) for row in customer_rows_before
    ], (
        "SCD Type 2 changes were not rolled back after "
        "checkpoint advancement failed."
    )

    assert checkpoint_after == checkpoint_before, (
        "The customer checkpoint changed despite the transaction failure."
    )
