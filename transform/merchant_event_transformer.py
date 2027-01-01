
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from datetime import datetime

from transform.merchant_transformer_helper import (
    MERCHANT_COLUMN_ORDER,
    INVALID_MERCHANT_ID,
    INVALID_ACCOUNT_NUMBER,
    cleaning_key_value,
    transform_event_email,
    transform_segment,
    transform_location,
    transform_is_active,
    transform_merchant_tenure
)


def transform_merchant_events(fully_validated_event_records):
    """
    Transform fully validated merchant events.

    Each input event contains:
        merchant_snapshot
        event_metadata

    Each output event contains:
        transformed_merchant
        event_metadata

    The function:
    - Cleans merchant snapshot fields.
    - Preserves nullable merchant fields as None.
    - Derives merchant attributes.
    - Calculates historical merchant tenure using effective_at.
    - Preserves event metadata.
    - Does not modify the input records.
    - Does not perform database operations.
    """

    transformed_event_list = []

    # Track email ownership across different merchants in this batch.
    seen_email_owners = {}

    for records in fully_validated_event_records:

        merchant_snapshot = records.get("merchant_snapshot")
        event_metadata = records.get("event_metadata")

        if not isinstance(merchant_snapshot, dict):
            raise ValueError(
                "Merchant event is missing a valid merchant_snapshot."
            )

        if not isinstance(event_metadata, dict):
            raise ValueError(
                "Merchant event is missing valid event_metadata."
            )

        effective_at = event_metadata.get("effective_at")

        if not isinstance(effective_at, datetime):
            raise ValueError(
                "Merchant event metadata contains an invalid effective_at."
            )

        # Retrieve and clean source snapshot fields.
        merchant_id = cleaning_key_value(
            key="merchant_id",
            value=merchant_snapshot.get("merchant_id")
        )

        merchant_name = cleaning_key_value(
            key="merchant_name",
            value=merchant_snapshot.get("merchant_name")
        )

        category = cleaning_key_value(
            key="category",
            value=merchant_snapshot.get("category")
        )

        email = cleaning_key_value(
            key="email",
            value=merchant_snapshot.get("email")
        )

        phone_number = cleaning_key_value(
            key="phone_number",
            value=merchant_snapshot.get("phone_number")
        )

        city = cleaning_key_value(
            key="city",
            value=merchant_snapshot.get("city")
        )

        state = cleaning_key_value(
            key="state",
            value=merchant_snapshot.get("state")
        )

        account_number = cleaning_key_value(
            key="account_number",
            value=merchant_snapshot.get("account_number")
        )

        merchant_status = cleaning_key_value(
            key="merchant_status",
            value=merchant_snapshot.get("merchant_status")
        )

        created_at = cleaning_key_value(
            key="created_at",
            value=merchant_snapshot.get("created_at")
        )

        # Merchant ID and account number are essential fields.
        if (
            merchant_id is None
            or merchant_id == INVALID_MERCHANT_ID
        ):
            raise ValueError(
                "Merchant event contains an invalid merchant_id."
            )

        if (
            account_number is None
            or account_number == INVALID_ACCOUNT_NUMBER
        ):
            raise ValueError(
                "Merchant event contains an invalid account_number."
            )

        # Normalize email and derive email attributes.
        (
            email,
            email_domain,
            duplicate_email
        ) = transform_event_email(
            email=email,
            merchant_id=merchant_id,
            seen_email_owners=seen_email_owners
        )

        # Derive merchant segment.
        segment = transform_segment(category)

        # Derive merchant location.
        location = transform_location(
            city=city,
            state=state
        )

        # Derive active status.
        is_active = transform_is_active(
            merchant_status
        )

        # Calculate historical merchant tenure.
        (
            merchant_tenure_days,
            tenure_category
        ) = transform_merchant_tenure(
            created_at=created_at,
            reference_date=effective_at
        )

        # Build the transformed merchant using the established
        # Gold dimension column order.
        merchant_values = {
            "merchant_id": merchant_id,
            "merchant_name": merchant_name,
            "category": category,
            "segment": segment,
            "email": email,
            "email_domain": email_domain,
            "duplicate_email": duplicate_email,
            "phone_number": phone_number,
            "city": city,
            "state": state,
            "location": location,
            "account_number": account_number,
            "merchant_status": merchant_status,
            "is_active": is_active,
            "created_at": created_at,
            "merchant_tenure_days": merchant_tenure_days,
            "tenure_category": tenure_category
        }

        transformed_merchant = {
            column: merchant_values.get(column)
            for column in MERCHANT_COLUMN_ORDER
        }

        # Keep event metadata separate from the merchant snapshot.
        transformed_event = {
            "transformed_merchant": transformed_merchant,
            "event_metadata": event_metadata
        }

        transformed_event_list.append(transformed_event)

    return transformed_event_list
