
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from datetime import datetime, date
from decimal import Decimal
from uuid import uuid4

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from production_database.customer_creation import create_customer


def test_customer_creation_for_checkpoint_initializer():
    production_engine = production_database_engine_connection()

    unique_id = uuid4().hex[:10]

    customer_data = {
        "first_name": "Test",
        "last_name": "Checkpoint",
        "email": f"checkpoint_test_{unique_id}@novapay.com",
        "phone_number": f"08{uuid4().int % 1_000_000_000:09d}",
        "date_of_birth": date(1998, 5, 12),
        "gender": "Male",
        "account_number": f"9{uuid4().int % 1_000_000_000:09d}",
        "wallet_balance": Decimal("25000.00"),
        "account_status": "Active",
        "created_at": datetime.now()
    }

    try:
        with production_engine.connect() as conn:
            transaction = conn.begin()

            try:
                customer_id = create_customer(
                    conn=conn,
                    customer_data=customer_data
                )

                assert customer_id is not None, (
                    "Customer creation failed: duplicate account number."
                )

                assert isinstance(customer_id, int)
                assert customer_id > 0

            finally:
                # Remove the test customer and its creation event.
                transaction.rollback()

    finally:
        production_engine.dispose()
