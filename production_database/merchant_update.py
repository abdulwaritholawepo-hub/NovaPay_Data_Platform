
from sqlalchemy import text


def update_merchant(
    conn,
    merchant_id,
    category,
    email,
    phone_number,
    city,
    state,
    merchant_status
):
    """
    Update mutable merchant fields and capture the resulting snapshot
    in MerchantChangeEvents within the caller-managed transaction.

    The caller is responsible for committing or rolling back
    the transaction.

    Args:
        conn: Active SQLAlchemy database connection.
        merchant_id: ID of the merchant to update.
        category: Updated merchant category.
        email: Updated merchant email.
        phone_number: Updated merchant phone number.
        city: Updated merchant city.
        state: Updated merchant state.
        merchant_status: Updated merchant status.

    Returns:
        dict: Metadata for the newly captured merchant update event.
        None: No merchant fields were changed.
    
    Raises:
        ValueError: If the merchant does not exist or the update fails.
    """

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

    merchant_record = conn.execute(text("""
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
    """), {
        "merchant_id": merchant_id
    }).mappings().one_or_none()

    if not merchant_record:
        raise ValueError(
            f"Merchant with ID {merchant_id} does not exist"
        )

    changed_fields = {}

    if category != merchant_record.get("category") and category is not None:
        changed_fields["category"] = category

    if email != merchant_record.get("email") and email is not None:
        changed_fields["email"] = email

    if phone_number != merchant_record.get("phone_number") and phone_number is not None:
        changed_fields["phone_number"] = phone_number

    if city != merchant_record.get("city") and city is not None:
        changed_fields["city"] = city

    if state != merchant_record.get("state") and state is not None:
        changed_fields["state"] = state

    if merchant_status != merchant_record.get("merchant_status") and merchant_status is not None:
        changed_fields["merchant_status"] = merchant_status

    has_changes = bool(changed_fields)

    if has_changes:

        max_event_sequence = conn.execute(text("""
            SELECT MAX(event_sequence)
            FROM dbo.MerchantChangeEvents
            WHERE merchant_id = :merchant_id
        """), {
            "merchant_id": merchant_id
        }).scalar()

        if max_event_sequence is None:
            raise ValueError(
                f"No existing event sequence found for merchant ID {merchant_id}"
            )

        next_event_sequence = max_event_sequence + 1

        update_params = changed_fields.copy()
        update_params["merchant_id"] = merchant_id

        field_list = []

        for field in changed_fields:
            set_assignment = f"{field} = :{field}"
            field_list.append(set_assignment)

        update_query = text(f"""
            UPDATE dbo.Merchants
            SET {",".join(field_list)}
            WHERE merchant_id = :merchant_id
        """)

        update_field = conn.execute(
            update_query,
            update_params
        ).rowcount

        if update_field != 1:
            raise ValueError(
                f"Merchant update failed: expected to update 1 row for "
                f"merchant_id {merchant_id}, but {update_field} rows were affected."
            )

        merchant_record_after_update = conn.execute(text("""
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
        """), {
            "merchant_id": merchant_id
        }).mappings().one()

        sysutcdatetime = conn.execute(text("""
            SELECT SYSUTCDATETIME()
        """)).scalar()

        event_data = {
            "merchant_id": merchant_record_after_update.get("merchant_id"),
            "event_type": "merchant_update",
            "event_sequence": next_event_sequence,
            "effective_at": sysutcdatetime,
            "merchant_name": merchant_record_after_update.get("merchant_name"),
            "category": merchant_record_after_update.get("category"),
            "email": merchant_record_after_update.get("email"),
            "phone_number": merchant_record_after_update.get("phone_number"),
            "city": merchant_record_after_update.get("city"),
            "state": merchant_record_after_update.get("state"),
            "account_number": merchant_record_after_update.get("account_number"),
            "merchant_status": merchant_record_after_update.get("merchant_status"),
            "created_at": merchant_record_after_update.get("created_at"),
            "recorded_at": sysutcdatetime
        }

        columns = ", ".join(event_columns)
        parameters = ", ".join(
            f":{column}" for column in event_columns
        )

        insert_event_data = text(f"""
            INSERT INTO dbo.MerchantChangeEvents ({columns})
            OUTPUT INSERTED.event_id
            VALUES ({parameters})
        """)

        event_id = conn.execute(
            insert_event_data,
            event_data
        ).scalar_one()

        event_metadata = {
            "merchant_id": merchant_record_after_update.get("merchant_id"),
            "event_id": event_id,
            "event_type": "merchant_update",
            "event_sequence": next_event_sequence,
            "effective_at": sysutcdatetime,
            "recorded_at": sysutcdatetime
        }

        return event_metadata

    return None
