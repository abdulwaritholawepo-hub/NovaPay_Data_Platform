
from decimal import Decimal
from sqlalchemy import text

from production_database.production_DB_connection import (
    production_database_engine_connection
)
from production_database.update_db import update_customer


CUSTOMER_ID = 44
NEW_WALLET_BALANCE = Decimal("15000.00")

engine = production_database_engine_connection()

try:
    # Update the customer using the existing function.
    with engine.begin() as conn:
        event_metadata = update_customer(
            conn=conn,
            customer_id=CUSTOMER_ID,
            phone_number=None,
            wallet_balance=NEW_WALLET_BALANCE,
            account_status=None
        )

    assert event_metadata is not None, (
        "Customer update did not generate an event."
    )

    # Verify the updated Production customer and event history.
    with engine.connect() as conn:
        customer = conn.execute(
            text("""
                SELECT
                    customer_id,
                    account_number,
                    wallet_balance,
                    account_status
                FROM dbo.Customers
                WHERE customer_id = :customer_id
            """),
            {"customer_id": CUSTOMER_ID}
        ).mappings().one()

        events = conn.execute(
            text("""
                SELECT
                    event_id,
                    customer_id,
                    event_type,
                    event_sequence,
                    effective_at,
                    recorded_at
                FROM dbo.CustomerChangeEvents
                WHERE customer_id = :customer_id
                ORDER BY event_sequence
            """),
            {"customer_id": CUSTOMER_ID}
        ).mappings().all()

    print("\nCUSTOMER UPDATE TEST B")
    print("----------------------")

    print("\nReturned event metadata:")
    print(event_metadata)

    print("\nUpdated Production customer:")
    print(dict(customer))

    print("\nCustomer event history:")
    for event in events:
        print(dict(event))

    assert customer["wallet_balance"] == NEW_WALLET_BALANCE
    assert len(events) == 2
    assert events[-1]["event_type"] == "customer_update"
    assert events[-1]["event_sequence"] == 2

    print("\nTEST B PASSED")

finally:
    engine.dispose()
