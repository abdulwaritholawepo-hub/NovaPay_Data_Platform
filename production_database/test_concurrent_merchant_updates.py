
import os
import sys
import uuid
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from production_database.merchant_creation import create_merchant
from production_database.merchant_update import update_merchant


pytestmark = pytest.mark.skipif(
    os.getenv("NOVAPAY_RUN_SQLSERVER_INTEGRATION_TESTS") != "1",
    reason="SQL Server integration tests are disabled."
)


def test_concurrent_merchant_updates():
    """
    Test concurrent updates against the same merchant.

    Verify that:
    1. Both concurrent updates complete successfully.
    2. Each update receives a distinct event sequence.
    3. Event sequences remain sequential.
    4. Neither update overwrites the other update's field.
    5. Every event contains a complete merchant snapshot.
    6. The original merchant creation event remains intact.
    """

    production_engine = production_database_engine_connection()

    merchant_id = None

    unique_id = uuid.uuid4().hex

    account_number = str(uuid.uuid4().int)[:20]

    initial_phone_number = (
        "+234" + str(uuid.uuid4().int)[-10:]
    )

    merchant_email = (
        f"concurrent_{unique_id}@example.com"
    )

    updated_category = f"Concurrent-{unique_id[:8]}"
    updated_city = f"City-{unique_id[8:16]}"

    barrier = Barrier(2, timeout=30)

    try:

        # -----------------------------------------------------
        # 1. Create an isolated test merchant.
        # -----------------------------------------------------

        merchant_data = {
            "merchant_name": "Concurrent Update Test",
            "category": "Initial Category",
            "email": merchant_email,
            "phone_number": initial_phone_number,
            "city": "Initial City",
            "state": "Initial State",
            "account_number": account_number,
            "merchant_status": "Active",
            "created_at": datetime.utcnow()
        }

        with production_engine.begin() as conn:

            merchant_id = create_merchant(
                conn=conn,
                merchant_data=merchant_data
            )

        assert merchant_id is not None

        # -----------------------------------------------------
        # 2. Define independent concurrent update operations.
        # -----------------------------------------------------

        def execute_update(update_field, update_value):

            worker_engine = production_database_engine_connection()

            try:

                with worker_engine.begin() as conn:

                    # Both workers must be ready before either
                    # begins its merchant update.
                    barrier.wait()

                    return update_merchant(
                        conn=conn,
                        merchant_id=merchant_id,
                        **{
                            update_field: update_value
                        }
                    )

            finally:

                worker_engine.dispose()

        # -----------------------------------------------------
        # 3. Execute both updates concurrently.
        # -----------------------------------------------------

        with ThreadPoolExecutor(max_workers=2) as executor:

            futures = [
                executor.submit(
                    execute_update,
                    "category",
                    updated_category
                ),
                executor.submit(
                    execute_update,
                    "city",
                    updated_city
                )
            ]

            results = [
                future.result(timeout=60)
                for future in futures
            ]

        # -----------------------------------------------------
        # 4. Verify both updates generated event metadata.
        # -----------------------------------------------------

        assert all(
            result is not None
            for result in results
        )

        returned_sequences = sorted(
            result["event_sequence"]
            for result in results
        )

        assert returned_sequences == [2, 3]

        assert all(
            result["merchant_id"] == merchant_id
            for result in results
        )

        assert all(
            result["event_type"] == "merchant_update"
            for result in results
        )

        assert all(
            result["event_id"] is not None
            for result in results
        )

        # -----------------------------------------------------
        # 5. Retrieve and verify the final merchant record.
        # -----------------------------------------------------

        with production_engine.connect() as conn:

            merchant = conn.execute(
                text("""
                    SELECT
                        merchant_id,
                        merchant_name,
                        category,
                        email,
                        phone_number,
                        city,
                        state,
                        account_number,
                        merchant_status,
                        created_at
                    FROM dbo.Merchants
                    WHERE merchant_id = :merchant_id
                """),
                {
                    "merchant_id": merchant_id
                }
            ).mappings().one()

            assert merchant["merchant_id"] == merchant_id

            # Both independent updates must be preserved.
            assert merchant["category"] == updated_category
            assert merchant["city"] == updated_city

            # Fields not included in either update must remain intact.
            assert merchant["merchant_name"] == "Concurrent Update Test"
            assert merchant["email"] == merchant_email
            assert merchant["phone_number"] == initial_phone_number
            assert merchant["state"] == "Initial State"
            assert merchant["account_number"] == account_number
            assert merchant["merchant_status"] == "Active"

            # -------------------------------------------------
            # 6. Retrieve the complete merchant event history.
            # -------------------------------------------------

            events = conn.execute(
                text("""
                    SELECT
                        event_id,
                        merchant_id,
                        event_type,
                        effective_at,
                        event_sequence,
                        merchant_name,
                        category,
                        email,
                        phone_number,
                        city,
                        state,
                        account_number,
                        merchant_status,
                        created_at,
                        recorded_at
                    FROM dbo.MerchantChangeEvents
                    WHERE merchant_id = :merchant_id
                    ORDER BY event_sequence
                """),
                {
                    "merchant_id": merchant_id
                }
            ).mappings().all()

            # One creation event and two update events.
            assert len(events) == 3

            assert [
                event["event_sequence"]
                for event in events
            ] == [1, 2, 3]

            assert events[0]["event_type"] == "merchant_insert"

            assert all(
                event["event_type"] == "merchant_update"
                for event in events[1:]
            )

            # -------------------------------------------------
            # 7. Verify the initial creation snapshot.
            # -------------------------------------------------

            initial_event = events[0]

            assert initial_event["merchant_id"] == merchant_id
            assert initial_event["merchant_name"] == "Concurrent Update Test"
            assert initial_event["category"] == "Initial Category"
            assert initial_event["email"] == merchant_email
            assert initial_event["phone_number"] == initial_phone_number
            assert initial_event["city"] == "Initial City"
            assert initial_event["state"] == "Initial State"
            assert initial_event["account_number"] == account_number
            assert initial_event["merchant_status"] == "Active"

            # -------------------------------------------------
            # 8. Verify intermediate and final event snapshots.
            # -------------------------------------------------

            intermediate_event = events[1]
            final_event = events[2]

            # The first concurrent update must change exactly
            # one of the two independently updated fields.
            category_changed_first = (
                intermediate_event["category"] == updated_category
                and intermediate_event["city"] == "Initial City"
            )

            city_changed_first = (
                intermediate_event["category"] == "Initial Category"
                and intermediate_event["city"] == updated_city
            )

            assert (
                category_changed_first or city_changed_first
            ), "Intermediate event snapshot is inconsistent."

            # The second update must preserve the first update.
            assert final_event["category"] == updated_category
            assert final_event["city"] == updated_city

            # Verify that the final event contains the complete
            # merchant snapshot, not only changed fields.
            snapshot_columns = [
                "merchant_id",
                "merchant_name",
                "category",
                "email",
                "phone_number",
                "city",
                "state",
                "account_number",
                "merchant_status",
                "created_at"
            ]

            for column in snapshot_columns:

                assert (
                    final_event[column] == merchant[column]
                ), f"Final event snapshot mismatch for {column}"

            # -------------------------------------------------
            # 9. Verify both returned event IDs exist.
            # -------------------------------------------------

            returned_event_ids = {
                result["event_id"]
                for result in results
            }

            stored_event_ids = {
                events[1]["event_id"],
                events[2]["event_id"]
            }

            assert returned_event_ids == stored_event_ids

    finally:

        # -----------------------------------------------------
        # 10. Clean up only the isolated test merchant.
        # -----------------------------------------------------

        if merchant_id is not None:

            with production_engine.begin() as conn:

                conn.execute(
                    text("""
                        DELETE FROM dbo.MerchantChangeEvents
                        WHERE merchant_id = :merchant_id
                    """),
                    {
                        "merchant_id": merchant_id
                    }
                )

                conn.execute(
                    text("""
                        DELETE FROM dbo.Merchants
                        WHERE merchant_id = :merchant_id
                    """),
                    {
                        "merchant_id": merchant_id
                    }
                )

        production_engine.dispose()
