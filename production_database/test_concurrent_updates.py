
import os
import sys
import uuid
from datetime import date, datetime
from decimal import Decimal
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from production_database.customer_creation import create_customer
from production_database.update_db import update_customer


pytestmark = pytest.mark.skipif(
    os.getenv("NOVAPAY_RUN_SQLSERVER_INTEGRATION_TESTS") != "1",
    reason="SQL Server integration tests are disabled."
)


def test_concurrent_customer_updates():

    production_engine = production_database_engine_connection()

    customer_id = None
    worker_engines = []

    unique_id = uuid.uuid4().hex

    initial_phone = "08" + str(int(unique_id[:9], 16) % 1_000_000_000).zfill(9)
    first_update_phone = "09" + str(int(unique_id[9:18], 16) % 1_000_000_000).zfill(9)
    second_update_phone = "07" + str(int(unique_id[18:27], 16) % 1_000_000_000).zfill(9)

    account_number = str(int(unique_id[:10], 16) % 10_000_000_000).zfill(10)

    barrier = Barrier(2, timeout=30)

    try:

        # Create an isolated test customer.
        customer_data = {
            "first_name": "Concurrent",
            "last_name": "UpdateTest",
            "email": f"concurrent_{unique_id}@example.com",
            "phone_number": initial_phone,
            "date_of_birth": date(1995, 5, 15),
            "gender": "Male",
            "account_number": account_number,
            "wallet_balance": Decimal("10000.00"),
            "account_status": "active",
            "created_at": datetime.utcnow()
        }

        with production_engine.begin() as conn:
            customer_id = create_customer(
                conn=conn,
                customer_data=customer_data
            )

        assert customer_id is not None

        # Each worker uses its own engine, connection and transaction.
        def execute_update(phone_number, wallet_balance, account_status):

            worker_engine = production_database_engine_connection()
            worker_engines.append(worker_engine)

            try:
                with worker_engine.begin() as conn:

                    # Ensure both workers are ready before updating.
                    barrier.wait()

                    return update_customer(
                        conn=conn,
                        customer_id=customer_id,
                        phone_number=phone_number,
                        wallet_balance=Decimal(wallet_balance),
                        account_status=account_status
                    )

            finally:
                worker_engine.dispose()

        # Run two updates against the same customer concurrently.
        with ThreadPoolExecutor(max_workers=2) as executor:

            futures = [
                executor.submit(
                    execute_update,
                    first_update_phone,
                    "125000.00",
                    "active"
                ),
                executor.submit(
                    execute_update,
                    second_update_phone,
                    "1350000.00",
                    "closed"
                )
            ]

            results = [
                future.result(timeout=60)
                for future in futures
            ]

        # Both updates should have generated event metadata.
        assert all(result is not None for result in results)

        # Verify the final customer record.
        with production_engine.connect() as conn:

            customer = conn.execute(
                text("""
                    SELECT
                        customer_id,
                        phone_number,
                        wallet_balance,
                        account_status
                    FROM dbo.Customers
                    WHERE customer_id = :customer_id
                """),
                {"customer_id": customer_id}
            ).mappings().one()

            assert customer["customer_id"] == customer_id

            assert customer["phone_number"] in (
                first_update_phone,
                second_update_phone
            )

            assert customer["wallet_balance"] in (
                Decimal("125000.00"),
                Decimal("1350000.00")
            )

            assert customer["account_status"] in (
                "active",
                "closed"
            )

            # Verify the complete event history.
            events = conn.execute(
                text("""
                    SELECT
                        event_type,
                        event_sequence
                    FROM dbo.CustomerChangeEvents
                    WHERE customer_id = :customer_id
                    ORDER BY event_sequence
                """),
                {"customer_id": customer_id}
            ).mappings().all()

            assert len(events) == 3

            assert [
                event["event_sequence"] for event in events
            ] == [1, 2, 3]

            assert events[0]["event_type"] == "customer_insert"

            assert all(
                event["event_type"] == "customer_update"
                for event in events[1:]
            )

    finally:

        # Remove only the customer created by this test.
        if customer_id is not None:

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

        for worker_engine in worker_engines:
            worker_engine.dispose()

        production_engine.dispose()
