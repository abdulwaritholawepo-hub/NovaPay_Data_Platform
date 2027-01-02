
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from transform.merchant_transformer_helper import (
    INVALID_MERCHANT_ID,
    INVALID_ACCOUNT_NUMBER,
)


def apply_merchant_scd2_change(
    conn,
    transformed_merchant,
    effective_at,
    event_type,
):
    """
    Apply a merchant INSERT or UPDATE event to gold.dim_merchant
    using Slowly Changing Dimension Type 2.

    The caller is responsible for transaction management.
    """

    # --------------------------------------------------
    # 1. Define required and tracked attributes
    # --------------------------------------------------

    required_merchant_attributes = [
        "merchant_id",
        "merchant_name",
        "category",
        "segment",
        "email",
        "email_domain",
        "duplicate_email",
        "phone_number",
        "city",
        "state",
        "location",
        "account_number",
        "merchant_status",
        "is_active",
        "created_at",
        "merchant_tenure_days",
        "tenure_category",
    ]

    tracked_attributes = [
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "merchant_status",
    ]

    # --------------------------------------------------
    # 2. Validate inputs
    # --------------------------------------------------

    if not isinstance(conn, Connection):
        raise TypeError(
            "conn must be a valid SQLAlchemy Connection object."
        )

    if not isinstance(transformed_merchant, dict):
        raise TypeError(
            "transformed_merchant must be a dictionary."
        )

    if not isinstance(effective_at, datetime):
        raise TypeError(
            "effective_at must be a datetime object."
        )

    if not isinstance(event_type, str):
        raise TypeError(
            "event_type must be a string."
        )

    if event_type not in (
        "merchant_insert",
        "merchant_update",
    ):
        raise ValueError(
            "event_type must be either "
            "'merchant_insert' or 'merchant_update'."
        )

    # --------------------------------------------------
    # 3. Validate required transformed attributes
    # --------------------------------------------------

    missing_attributes = [
        attribute
        for attribute in required_merchant_attributes
        if attribute not in transformed_merchant
    ]

    if missing_attributes:
        raise ValueError(
            "transformed_merchant is missing required attributes: "
            f"{missing_attributes}"
        )

    # --------------------------------------------------
    # 4. Validate essential merchant identifiers
    # --------------------------------------------------

    merchant_id = transformed_merchant["merchant_id"]

    if (
        merchant_id is None
        or isinstance(merchant_id, bool)
        or not isinstance(merchant_id, int)
        or merchant_id <= 0
        or merchant_id == INVALID_MERCHANT_ID
    ):
        raise ValueError(
            "Merchant event contains an invalid merchant_id."
        )

    account_number = transformed_merchant["account_number"]

    if (
        account_number is None
        or not isinstance(account_number, str)
        or not account_number.strip()
        or account_number == INVALID_ACCOUNT_NUMBER
    ):
        raise ValueError(
            "Merchant event contains an invalid account_number."
        )

    # --------------------------------------------------
    # 5. Retrieve the current merchant Gold version
    # --------------------------------------------------

    current_merchant_records = conn.execute(
        text("""
            SELECT *
            FROM gold.dim_merchant WITH (UPDLOCK, HOLDLOCK)
            WHERE merchant_id = :merchant_id
              AND is_current = 1
        """),
        {
            "merchant_id": merchant_id,
        },
    ).mappings().all()

    if len(current_merchant_records) > 1:
        raise RuntimeError(
            "Multiple current Gold records found for "
            f"merchant_id {merchant_id}."
        )

    # --------------------------------------------------
    # 6. Validate event state
    # --------------------------------------------------

    if (
        event_type == "merchant_insert"
        and len(current_merchant_records) == 1
    ):
        raise ValueError(
            "A current Gold record already exists for this "
            "merchant_insert event."
        )

    if (
        event_type == "merchant_update"
        and len(current_merchant_records) == 0
    ):
        raise ValueError(
            "No current Gold record exists for this "
            "merchant_update event."
        )

    # --------------------------------------------------
    # 7. Prepare the complete transformed merchant snapshot
    # --------------------------------------------------

    merchant_values = {
        attribute: transformed_merchant[attribute]
        for attribute in required_merchant_attributes
    }

    # --------------------------------------------------
    # 8. Insert a new merchant Gold record
    # --------------------------------------------------

    if event_type == "merchant_insert":

        conn.execute(
            text("""
                INSERT INTO gold.dim_merchant (
                    merchant_id,
                    merchant_name,
                    category,
                    segment,
                    email,
                    email_domain,
                    duplicate_email,
                    phone_number,
                    city,
                    state,
                    location,
                    account_number,
                    merchant_status,
                    is_active,
                    created_at,
                    merchant_tenure_days,
                    tenure_category,
                    valid_from,
                    valid_to,
                    is_current
                )
                VALUES (
                    :merchant_id,
                    :merchant_name,
                    :category,
                    :segment,
                    :email,
                    :email_domain,
                    :duplicate_email,
                    :phone_number,
                    :city,
                    :state,
                    :location,
                    :account_number,
                    :merchant_status,
                    :is_active,
                    :created_at,
                    :merchant_tenure_days,
                    :tenure_category,
                    :valid_from,
                    NULL,
                    1
                )
            """),
            {
                **merchant_values,
                "valid_from": effective_at,
            },
        )

        return "INSERTED"

    # --------------------------------------------------
    # 9. Retrieve the existing current merchant version
    # --------------------------------------------------

    current_merchant = dict(current_merchant_records[0])

    # Account number is immutable and must never change.
    if current_merchant["account_number"] != account_number:
        raise ValueError(
            f"Account number cannot be changed for merchant "
            f"{merchant_id}."
        )

    # --------------------------------------------------
    # 10. Compare tracked attributes
    # --------------------------------------------------

    changed_attributes = [
        attribute
        for attribute in tracked_attributes
        if current_merchant[attribute] != merchant_values[attribute]
    ]

    if not changed_attributes:
        return "UNCHANGED"

    # --------------------------------------------------
    # 11. Expire the existing current merchant version
    # --------------------------------------------------

    expire_result = conn.execute(
        text("""
            UPDATE gold.dim_merchant
            SET
                valid_to = :valid_to,
                is_current = 0
            WHERE merchant_id = :merchant_id
              AND is_current = 1
        """),
        {
            "merchant_id": merchant_id,
            "valid_to": effective_at,
        },
    )

    if expire_result.rowcount != 1:
        raise RuntimeError(
            "Expected to expire exactly one current Gold record "
            f"for merchant_id {merchant_id}, but "
            f"{expire_result.rowcount} rows were affected."
        )

    # --------------------------------------------------
    # 12. Insert the new current merchant version
    # --------------------------------------------------

    conn.execute(
        text("""
            INSERT INTO gold.dim_merchant (
                merchant_id,
                merchant_name,
                category,
                segment,
                email,
                email_domain,
                duplicate_email,
                phone_number,
                city,
                state,
                location,
                account_number,
                merchant_status,
                is_active,
                created_at,
                merchant_tenure_days,
                tenure_category,
                valid_from,
                valid_to,
                is_current
            )
            VALUES (
                :merchant_id,
                :merchant_name,
                :category,
                :segment,
                :email,
                :email_domain,
                :duplicate_email,
                :phone_number,
                :city,
                :state,
                :location,
                :account_number,
                :merchant_status,
                :is_active,
                :created_at,
                :merchant_tenure_days,
                :tenure_category,
                :valid_from,
                NULL,
                1
            )
        """),
        {
            **merchant_values,
            "valid_from": effective_at,
        },
    )

    return "UPDATED"
