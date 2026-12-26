
from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import text

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from production_database.customer_creation import create_customer


engine = production_database_engine_connection()

unique_id = uuid.uuid4().hex

phone_number = (
    "08"
    + str(int(unique_id[:9], 16) % 1_000_000_000).zfill(9)
)

account_number = str(
    int(unique_id[9:19], 16) % 10_000_000_000
).zfill(10)

customer_data = {
    "first_name": "NovaPay",
    "last_name": "E2E",
    "email": f"novapay_e2e_{unique_id}@example.com",
    "phone_number": phone_number,
    "date_of_birth": date(1995, 5, 15),
    "gender": "Male",
    "account_number": account_number,
    "wallet_balance": Decimal("10000.00"),
    "account_status": "active",
    "created_at": datetime.utcnow()
}

try:
    # Use the existing customer creation function.
    with engine.begin() as conn:
        customer_id = create_customer(conn, customer_data)

    if customer_id is None:
        raise RuntimeError(
            "Customer creation returned None. "
            "Check whether the account number already exists."
        )

    # Verify the customer and its initial event.
    with engine.connect() as conn:
        result = conn.execute(
            text("""
                SELECT
                    c.customer_id,
                    c.account_number,
                    e.event_id,
                    e.event_type,
                    e.event_sequence
                FROM dbo.Customers AS c
                INNER JOIN dbo.CustomerChangeEvents AS e
                    ON c.customer_id = e.customer_id
                WHERE c.customer_id = :customer_id
                ORDER BY e.event_sequence
            """),
            {"customer_id": customer_id}
        ).mappings().all()

    print("\nCUSTOMER CREATION TEST A")
    print("------------------------")
    print(f"Customer ID: {customer_id}")
    print(f"Account Number: {account_number}")
    print(f"Captured Events: {len(result)}")

    for event in result:
        print(dict(event))

    assert len(result) == 1, "Expected exactly one initial event."
    assert result[0]["event_type"] == "customer_insert"
    assert result[0]["event_sequence"] == 1

    print("\nTEST A PASSED")

finally:
    engine.dispose()
