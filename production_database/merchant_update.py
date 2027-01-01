
from sqlalchemy import text


def update_merchant(
    conn,
    merchant_id,
    category=None,
    email=None,
    phone_number=None,
    city=None,
    state=None,
    merchant_status=None,
    merchant_name=None
):
    """
    Update a merchant and capture its complete updated snapshot
    in MerchantChangeEvents within the caller-managed transaction.

    None values are treated as fields that should remain unchanged.

    The merchant account number is deliberately excluded from
    the updateable fields.

    The merchant record is locked during the operation to prevent
    concurrent updates from allocating duplicate event sequences.

    The source update and event insertion are part of the same
    caller-managed transaction.

    Args:
        conn: Active SQLAlchemy database connection.
        merchant_id: ID of the merchant to update.
        category: Updated merchant category.
        email: Updated merchant email.
        phone_number: Updated merchant phone number.
        city: Updated merchant city.
        state: Updated merchant state.
        merchant_status: Updated merchant status.
        merchant_name: Updated merchant name.

    Returns:
        dict: Event metadata when an update is captured.
        None: When no supplied values have changed.

    Raises:
        ValueError: If the merchant does not exist.
    """

    # ---------------------------------------------------------
    # 1. Retrieve and lock the existing merchant record.
    # ---------------------------------------------------------

    existing_merchant = conn.execute(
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
            FROM dbo.Merchants WITH (UPDLOCK, HOLDLOCK)
            WHERE merchant_id = :merchant_id
        """),
        {
            "merchant_id": merchant_id
        }
    ).mappings().one_or_none()

    if existing_merchant is None:
        raise ValueError(
            f"Merchant with merchant_id {merchant_id} does not exist."
        )

    # ---------------------------------------------------------
    # 2. Identify supplied fields.
    # ---------------------------------------------------------

    supplied_values = {
        "merchant_name": merchant_name,
        "category": category,
        "email": email,
        "phone_number": phone_number,
        "city": city,
        "state": state,
        "merchant_status": merchant_status
    }

    # ---------------------------------------------------------
    # 3. Identify fields whose values have actually changed.
    # ---------------------------------------------------------

    changed_values = {
        field: value
        for field, value in supplied_values.items()
        if value is not None
        and value != existing_merchant[field]
    }

    # ---------------------------------------------------------
    # 4. Return without creating an event if nothing changed.
    # ---------------------------------------------------------

    if not changed_values:
        return None

    # ---------------------------------------------------------
    # 5. Retrieve the latest event sequence from Production.
    # ---------------------------------------------------------

    latest_event_sequence = conn.execute(
        text("""
            SELECT MAX(event_sequence)
            FROM dbo.MerchantChangeEvents
            WHERE merchant_id = :merchant_id
        """),
        {
            "merchant_id": merchant_id
        }
    ).scalar_one()

    # Merchant creation captures an initial event at sequence 1.
    # Existing baseline merchants without event history have
    # sequence 0 as their starting point.
    if latest_event_sequence is None:
        latest_event_sequence = 0

    next_event_sequence = latest_event_sequence + 1

    # ---------------------------------------------------------
    # 6. Update the Production merchant record.
    # ---------------------------------------------------------

    update_assignments = ", ".join(
        f"{field} = :{field}"
        for field in changed_values
    )

    update_statement = text(f"""
        UPDATE dbo.Merchants
        SET {update_assignments}
        WHERE merchant_id = :merchant_id
    """)

    conn.execute(
        update_statement,
        {
            **changed_values,
            "merchant_id": merchant_id
        }
    )

    # ---------------------------------------------------------
    # 7. Retrieve the complete updated merchant snapshot.
    # ---------------------------------------------------------

    updated_merchant = conn.execute(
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

    # ---------------------------------------------------------
    # 8. Generate the event timestamp.
    # ---------------------------------------------------------

    event_timestamp = conn.execute(
        text("SELECT SYSUTCDATETIME()")
    ).scalar_one()

    # ---------------------------------------------------------
    # 9. Prepare the complete event snapshot.
    # ---------------------------------------------------------

    event_data = {
        **updated_merchant,
        "event_type": "merchant_update",
        "event_sequence": next_event_sequence,
        "effective_at": event_timestamp,
        "recorded_at": event_timestamp
    }

    # ---------------------------------------------------------
    # 10. Capture the event in Production.
    # ---------------------------------------------------------

    event_id = conn.execute(
        text("""
            INSERT INTO dbo.MerchantChangeEvents (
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
            )
            OUTPUT INSERTED.event_id
            VALUES (
                :merchant_id,
                :event_type,
                :effective_at,
                :event_sequence,
                :merchant_name,
                :category,
                :email,
                :phone_number,
                :city,
                :state,
                :account_number,
                :merchant_status,
                :created_at,
                :recorded_at
            )
        """),
        event_data
    ).scalar_one()

    # ---------------------------------------------------------
    # 11. Return event metadata.
    # ---------------------------------------------------------

    return {
        "merchant_id": merchant_id,
        "event_id": event_id,
        "event_type": "merchant_update",
        "event_sequence": next_event_sequence,
        "effective_at": event_timestamp,
        "recorded_at": event_timestamp
    }
