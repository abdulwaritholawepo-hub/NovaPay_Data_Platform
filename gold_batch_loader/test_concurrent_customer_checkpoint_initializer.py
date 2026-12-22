
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)
from production_database.customer_creation import create_customer
from gold_batch_loader.customer_incremental_checkpoint_initializer import (
    initialize_customer_incremental_checkpoints
)


def test_concurrent_customer_checkpoint_initialization():

    production_engine = production_database_engine_connection()
    analytics_engine = analytics_database_engine_connection()

    customer_id = None

    insert_barrier = Barrier(2, timeout=30)

    unique_id = uuid4().hex[:10]

    customer_data = {
        "first_name": "Concurrent",
        "last_name": "Checkpoint",
        "email": f"concurrent_checkpoint_{unique_id}@novapay.com",
        "phone_number": f"08{uuid4().int % 1_000_000_000:09d}",
        "date_of_birth": date(1998, 5, 12),
        "gender": "Male",
        "account_number": f"9{uuid4().int % 1_000_000_000:09d}",
        "wallet_balance": Decimal("25000.00"),
        "account_status": "Active",
        "created_at": datetime.now()
    }

    try:
        # Create a fresh customer and its initial INSERT event.
        with production_engine.begin() as conn:
            customer_id = create_customer(
                conn=conn,
                customer_data=customer_data
            )

        assert customer_id is not None, (
            "Test customer creation failed."
        )

        # Both initializer executions use independent transactions.
        def run_initializer():
            initialize_customer_incremental_checkpoints(
                production_engine=production_engine,
                analytics_engine=analytics_engine,
                before_insert=insert_barrier.wait
            )

            return "Initializer completed successfully"

        with ThreadPoolExecutor(max_workers=2) as executor:

            futures = [
                executor.submit(run_initializer),
                executor.submit(run_initializer)
            ]

            results = [
                future.result()
                for future in futures
            ]

        for result in results:
            print(result)

        # Verify that exactly one checkpoint exists.
        with analytics_engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT
                        customer_id,
                        COUNT(*) AS checkpoint_count,
                        MIN(last_event_sequence) AS min_sequence,
                        MAX(last_event_sequence) AS max_sequence
                    FROM gold.customer_incremental_checkpoint
                    WHERE customer_id = :customer_id
                    GROUP BY customer_id
                """),
                {"customer_id": customer_id}
            ).mappings().one_or_none()

        assert result is not None, (
            "No checkpoint was created for the test customer."
        )

        assert result["checkpoint_count"] == 1, (
            "Expected exactly one checkpoint."
        )

        assert result["min_sequence"] == 0, (
            "Expected initial checkpoint sequence 0."
        )

        assert result["max_sequence"] == 0, (
            "Expected initial checkpoint sequence 0."
        )

        print("\nPASS: Concurrent initialization completed.")
        print("PASS: Exactly one checkpoint was created.")
        print("PASS: Initial checkpoint sequence is 0.")

    finally:

        # Remove only records belonging to this test customer.
        if customer_id is not None:

            with analytics_engine.begin() as conn:
                conn.execute(
                    text("""
                        DELETE FROM gold.customer_incremental_checkpoint
                        WHERE customer_id = :customer_id
                    """),
                    {"customer_id": customer_id}
                )

            with production_engine.begin() as conn:
                conn.execute(
                    text("""
                        DELETE FROM dbo.CustomerChangeEvents
                        WHERE customer_id = :customer_id
                    """),
                    {"customer_id": customer_id}
                )

                conn.execute(
                    text("""
                        DELETE FROM dbo.Customers
                        WHERE customer_id = :customer_id
                    """),
                    {"customer_id": customer_id}
                )

        production_engine.dispose()
        analytics_engine.dispose()
