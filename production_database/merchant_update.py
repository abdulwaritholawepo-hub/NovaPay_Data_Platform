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
    merchant_name=None,
):
    """
    Update supplied merchant fields and capture the resulting
    merchant snapshot in MerchantChangeEvents.

    Only supplied values that differ from the existing merchant
    record are updated. Fields supplied as None remain unchanged.

    The caller is responsible for committing or rolling back
    the transaction.

    Args:
        conn: Active SQLAlchemy database connection.
        merchant_id: ID of the merchant to update.
        category: Optional updated merchant category.
        email: Optional updated merchant email.
        phone_number: Optional updated merchant phone number.
        city: Optional updated merchant city.
        state: Optional updated merchant state.
        merchant_status: Optional updated merchant status.
        merchant_name: Optional updated merchant name.

    Returns:
        dict: Metadata for the newly captured merchant update event.
        None: No merchant fields were changed.

    Raises:
        ValueError: If the merchant does not exist, no active baseline
            checkpoint exists, or the update fails.
    """

    merchant_record = conn.execute(
        text("""
            SELECT
                merchant_id,
                merchant_name,
                category,
                email,
                phone_number,
                city,
                state,
                merchant_status,
                account_number,
                created_at
            FROM dbo.Merchants WITH (UPDLOCK, HOLDLOCK)
            WHERE merchant_id = :merchant_id
        """),
        {
            "merchant_id": merchant_id
        }
    ).mappings().one_or_none()

    if merchant_record is None:
        raise ValueError(
            f"Merchant with ID {merchant_id} does not exist"
        )

    supplied_fields = {
        "merchant_name": merchant_name,
        "category": category,
        "email": email,
        "phone_number": phone_number,
        "city": city,
        "state": state,
        "merchant_status": merchant_status
    }

    changed_fields = {}

    for field, supplied_value in supplied_fields.items():

        if supplied_value is None:
            continue

        if supplied_value != merchant_record[field]:
            changed_fields[field] = supplied_value

    if not changed_fields:
        return None

    baseline_event_sequence = conn.execute(
        text("""
            SELECT
                checkpoint.baseline_event_sequence
            FROM gold.merchant_baseline_control AS control
            INNER JOIN gold.merchant_baseline_checkpoint AS checkpoint
                WITH (UPDLOCK, HOLDLOCK)
                ON checkpoint.baseline_run_id =
                   control.active_baseline_run_id
            WHERE
                control.control_id = 1
                AND checkpoint.merchant_id = :merchant_id
        """),
        {
            "merchant_id": merchant_id
        }
    ).scalar_one_or_none()

    if baseline_event_sequence is None:
        raise ValueError(
            f"No active baseline checkpoint found for "
            f"merchant ID {merchant_id}"
        )

    max_event_sequence = conn.execute(
        text("""
            SELECT MAX(event_sequence)
            FROM dbo.MerchantChangeEvents
            WHERE merchant_id = :merchant_id
        """),
        {
            "merchant_id": merchant_id
        }
    ).scalar_one()

    latest_event_sequence = max(
        baseline_event_sequence,
        max_event_sequence
        if max_event_sequence is not None
        else baseline_event_sequence
    )

    next_event_sequence = latest_event_sequence + 1


    update_params = {
        **changed_fields,
        "merchant_id": merchant_id
    }

    field_list = [
        f"{field} = :{field}"
        for field in changed_fields
    ]

    update_query = text(f"""
        UPDATE dbo.Merchants
        SET {", ".join(field_list)}
        WHERE merchant_id = :merchant_id
    """)

    updated_rows = conn.execute(
        update_query,
        update_params
    ).rowcount

    if updated_rows != 1:
        raise ValueError(
            f"Merchant update failed: expected to update 1 row for "
            f"merchant_id {merchant_id}, but {updated_rows} rows were affected."
        )

    merchant_record_after_update = conn.execute(
        text("""
            SELECT
                merchant_id,
                merchant_name,
                category,
                email,
                phone_number,
                city,
                state,
                merchant_status,
                account_number,
                created_at
            FROM dbo.Merchants
            WHERE merchant_id = :merchant_id
        """),
        {
            "merchant_id": merchant_id
        }
    ).mappings().one()

    event_timestamp = conn.execute(
        text("""
            SELECT SYSUTCDATETIME()
        """)
    ).scalar_one()

    event_columns = [
        "merchant_id",
        "event_type",
        "effective_at",
        "event_sequence",
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "account_number",
        "merchant_status",
        "created_at",
        "recorded_at"
    ]

    event_data = {
        **merchant_record_after_update,
        "event_type": "merchant_update",
        "effective_at": event_timestamp,
        "event_sequence": next_event_sequence,
        "recorded_at": event_timestamp
    }

    columns = ", ".join(event_columns)

    parameters = ", ".join(
        f":{column}"
        for column in event_columns
    )

    insert_event_query = text(f"""
        INSERT INTO dbo.MerchantChangeEvents (
            {columns}
        )
        OUTPUT INSERTED.event_id
        VALUES (
            {parameters}
        )
    """)

    event_id = conn.execute(
        insert_event_query,
        event_data
    ).scalar_one()

    event_metadata = {
        "merchant_id": merchant_record_after_update["merchant_id"],
        "event_id": event_id,
        "event_type": "merchant_update",
        "event_sequence": next_event_sequence,
        "effective_at": event_timestamp,
        "recorded_at": event_timestamp
    }

    return event_metadata
