from sqlalchemy import text
from datetime import datetime
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)


def retrieve_and_validate_merchant_events(
    analytics_engine,
    production_engine
):
    """
    Retrieve and validate pending merchant events using
    Analytics incremental checkpoints.

    Production:
        dbo.MerchantChangeEvents

    Analytics:
        gold.merchant_incremental_checkpoint

    Returns:
        tuple:
            fully_validated_event_records:
                Merchant event records that pass all validations.

            invalid_event_records:
                Merchant event records that fail validation.

            invalid_checkpoints:
                Invalid checkpoint records, including merchants
                with events but no incremental checkpoint.

    This function does not modify Production events or
    Analytics checkpoints.
    """

    valid_checkpoints = []
    invalid_checkpoints = []

    # ---------------------------------------------------------
    # 1. Retrieve and validate incremental checkpoints
    # ---------------------------------------------------------

    def retrieve_merchant_incremental_checkpoints():

        with analytics_engine.begin() as analytics_conn:

            retrieved_checkpoints = analytics_conn.execute(
                text("""
                    SELECT
                        merchant_id,
                        last_event_sequence
                    FROM gold.merchant_incremental_checkpoint
                    ORDER BY merchant_id
                """)
            ).mappings().all()

        for checkpoint in retrieved_checkpoints:

            merchant_id = checkpoint.get("merchant_id")
            last_event_sequence = checkpoint.get(
                "last_event_sequence"
            )

            invalid_reason = None

            if (
                not isinstance(merchant_id, int)
                or isinstance(merchant_id, bool)
            ):
                invalid_reason = (
                    "merchant_id must be an integer "
                    "and cannot be a boolean."
                )

            elif merchant_id <= 0:
                invalid_reason = (
                    "merchant_id must be a positive integer."
                )

            elif (
                not isinstance(last_event_sequence, int)
                or isinstance(last_event_sequence, bool)
            ):
                invalid_reason = (
                    "last_event_sequence must be an integer "
                    "and cannot be a boolean."
                )

            elif last_event_sequence < 0:
                invalid_reason = (
                    "last_event_sequence must be equal to "
                    "or greater than zero."
                )

            checkpoint_record = {
                "merchant_id": merchant_id,
                "last_event_sequence": last_event_sequence
            }

            if invalid_reason:

                checkpoint_record["invalid_reason"] = (
                    invalid_reason
                )

                invalid_checkpoints.append(
                    checkpoint_record
                )

            else:

                valid_checkpoints.append(
                    checkpoint_record
                )

        return valid_checkpoints

    valid_checkpoints = (
        retrieve_merchant_incremental_checkpoints()
    )

    # ---------------------------------------------------------
    # 2. Detect merchants with events but no checkpoint
    # ---------------------------------------------------------

    def identify_merchants_without_checkpoints():

        valid_checkpoint_ids = {
            checkpoint["merchant_id"]
            for checkpoint in valid_checkpoints
        }

        invalid_checkpoint_ids = {
            checkpoint.get("merchant_id")
            for checkpoint in invalid_checkpoints
        }

        with production_engine.begin() as production_conn:

            production_merchant_ids = production_conn.execute(
                text("""
                    SELECT DISTINCT merchant_id
                    FROM dbo.MerchantChangeEvents
                """)
            ).scalars().all()

        for merchant_id in production_merchant_ids:

            if (
                merchant_id not in valid_checkpoint_ids
                and merchant_id not in invalid_checkpoint_ids
            ):

                invalid_checkpoints.append({
                    "merchant_id": merchant_id,
                    "last_event_sequence": None,
                    "invalid_reason": (
                        f"No valid incremental checkpoint found "
                        f"for merchant_id {merchant_id}."
                    )
                })

    identify_merchants_without_checkpoints()

    # ---------------------------------------------------------
    # 3. Retrieve pending Production merchant events
    # ---------------------------------------------------------

    def pending_merchant_event_retrieval():

        unprocessed_event_list = []

        if not valid_checkpoints:
            return []

        with production_engine.begin() as production_conn:

            for checkpoint in valid_checkpoints:

                unprocessed_events = production_conn.execute(
                    text("""
                        SELECT
                            merchant_id,
                            event_id,
                            event_type,
                            event_sequence,
                            effective_at,
                            recorded_at,
                            merchant_name,
                            category,
                            email,
                            phone_number,
                            city,
                            state,
                            account_number,
                            merchant_status,
                            created_at
                        FROM dbo.MerchantChangeEvents
                        WHERE
                            merchant_id = :merchant_id
                            AND event_sequence > :last_event_sequence
                        ORDER BY
                            merchant_id,
                            event_sequence
                    """),
                    {
                        "merchant_id": checkpoint["merchant_id"],
                        "last_event_sequence": (
                            checkpoint["last_event_sequence"]
                        )
                    }
                ).mappings().all()

                for event in unprocessed_events:

                    unprocessed_event_list.append(
                        dict(event)
                    )

        return unprocessed_event_list

    pending_merchants = pending_merchant_event_retrieval()

    # ---------------------------------------------------------
    # 4. Define merchant snapshot and metadata structures
    # ---------------------------------------------------------

    merchant_snapshot_keys = [
        "merchant_id",
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "account_number",
        "merchant_status",
        "created_at"
    ]

    event_metadata_keys = [
        "event_id",
        "event_type",
        "event_sequence",
        "effective_at",
        "recorded_at",
        "merchant_id"
    ]

    nullable_snapshot_fields = [
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "merchant_status",
        "created_at"
    ]

    text_snapshot_fields = [
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "account_number",
        "merchant_status"
    ]

    # ---------------------------------------------------------
    # 5. Construct merchant event records
    # ---------------------------------------------------------

    event_record_list = []

    for event in pending_merchants:

        merchant_snapshot = {
            key: event.get(key)
            for key in merchant_snapshot_keys
        }

        event_metadata = {
            "event_id": event.get("event_id"),
            "event_type": event.get("event_type"),
            "event_sequence": event.get("event_sequence"),
            "effective_at": event.get("effective_at"),
            "recorded_at": event.get("recorded_at"),
            "merchant_id": event.get("merchant_id")
        }

        event_record_list.append({
            "merchant_snapshot": merchant_snapshot,
            "event_metadata": event_metadata
        })

    # ---------------------------------------------------------
    # 6. Detect merchant event sequence gaps
    # ---------------------------------------------------------

    checkpoint_sequence_map = {
        checkpoint["merchant_id"]:
            checkpoint["last_event_sequence"]
        for checkpoint in valid_checkpoints
    }

    expected_sequence_map = {
        merchant_id: last_sequence + 1
        for merchant_id, last_sequence
        in checkpoint_sequence_map.items()
    }

    sequence_gap_reason_dict = {}

    for event_record in event_record_list:

        merchant_snapshot = event_record.get(
            "merchant_snapshot"
        )

        event_metadata = event_record.get(
            "event_metadata"
        )

        merchant_id = merchant_snapshot.get("merchant_id")
        event_sequence = event_metadata.get("event_sequence")

        if merchant_id not in expected_sequence_map:
            continue

        if merchant_id in sequence_gap_reason_dict:
            continue

        if (
            not isinstance(event_sequence, int)
            or isinstance(event_sequence, bool)
        ):
            continue

        expected_number = expected_sequence_map[merchant_id]

        if event_sequence != expected_number:

            sequence_gap_reason_dict[merchant_id] = {
                "merchant_id": merchant_id,
                "event_sequence": event_sequence,
                "expected_number": expected_number,
                "invalid_reason": (
                    "Merchant event sequence gap detected. "
                    f"Expected sequence {expected_number}, "
                    f"but received {event_sequence}."
                )
            }

        else:

            expected_sequence_map[merchant_id] += 1

    # ---------------------------------------------------------
    # 7. Validate merchant snapshots and event metadata
    # ---------------------------------------------------------

    fully_validated_event_records = []
    invalid_event_records = []

    for event_record in event_record_list:

        merchant_snapshot = event_record.get(
            "merchant_snapshot"
        )

        event_metadata = event_record.get(
            "event_metadata"
        )

        merchant_id = merchant_snapshot.get("merchant_id")

        is_invalid = False
        invalid_reason = None

        # -----------------------------------------------------
        # 7A. Validate snapshot and metadata merchant IDs
        # -----------------------------------------------------

        if merchant_id != event_metadata.get("merchant_id"):

            is_invalid = True

            invalid_reason = (
                "Merchant snapshot merchant_id does not match "
                "event metadata merchant_id."
            )

        # -----------------------------------------------------
        # 7B. Validate merchant snapshot fields
        # -----------------------------------------------------

        if not is_invalid:

            for key in merchant_snapshot_keys:

                value = merchant_snapshot.get(key)

                if key in nullable_snapshot_fields and value is None:
                    continue

                if value is None:

                    is_invalid = True

                    invalid_reason = (
                        f"Merchant snapshot field '{key}' "
                        "cannot be None."
                    )

                    break

                if key == "merchant_id":

                    if (
                        not isinstance(value, int)
                        or isinstance(value, bool)
                        or value <= 0
                    ):

                        is_invalid = True

                        invalid_reason = (
                            "merchant_id must be a positive integer "
                            "and cannot be a boolean."
                        )

                        break

                elif key == "account_number":

                    if (
                        not isinstance(value, str)
                        or not value.strip()
                    ):

                        is_invalid = True

                        invalid_reason = (
                            "account_number must be a non-empty string."
                        )

                        break

                elif key in text_snapshot_fields:

                    if not isinstance(value, str):

                        is_invalid = True

                        invalid_reason = (
                            f"{key} must be a string when provided."
                        )

                        break

                elif key == "created_at":

                    if not isinstance(value, datetime):

                        is_invalid = True

                        invalid_reason = (
                            "created_at must be a valid datetime "
                            "when provided."
                        )

                        break

        # -----------------------------------------------------
        # 7C. Validate event metadata fields
        # -----------------------------------------------------

        if not is_invalid:

            for key in event_metadata_keys:

                value = event_metadata.get(key)

                if value is None:

                    is_invalid = True

                    invalid_reason = (
                        f"Event metadata field '{key}' "
                        "cannot be None."
                    )

                    break

                if key == "event_id":

                    if (
                        not isinstance(value, int)
                        or isinstance(value, bool)
                        or value <= 0
                    ):

                        is_invalid = True

                        invalid_reason = (
                            "event_id must be a positive integer "
                            "and cannot be a boolean."
                        )

                        break

                elif key == "event_type":

                    if not isinstance(value, str):

                        is_invalid = True

                        invalid_reason = (
                            "event_type must be a string."
                        )

                        break

                    if value.lower() not in (
                        "merchant_insert",
                        "merchant_update"
                    ):

                        is_invalid = True

                        invalid_reason = (
                            "event_type must be either "
                            "'merchant_insert' or 'merchant_update'."
                        )

                        break

                elif key == "event_sequence":

                    if (
                        not isinstance(value, int)
                        or isinstance(value, bool)
                        or value <= 0
                    ):

                        is_invalid = True

                        invalid_reason = (
                            "event_sequence must be a positive integer "
                            "and cannot be a boolean."
                        )

                        break

                elif key in ("effective_at", "recorded_at"):

                    if not isinstance(value, datetime):

                        is_invalid = True

                        invalid_reason = (
                            f"{key} must be a valid datetime."
                        )

                        break

                elif key == "merchant_id":

                    if (
                        not isinstance(value, int)
                        or isinstance(value, bool)
                        or value <= 0
                    ):

                        is_invalid = True

                        invalid_reason = (
                            "event_metadata.merchant_id must be "
                            "a positive integer and cannot be "
                            "a boolean."
                        )

                        break

        # -----------------------------------------------------
        # 7D. Apply sequence gap validation
        # -----------------------------------------------------

        if not invalid_reason:

            if merchant_id in sequence_gap_reason_dict:

                invalid_reason = (
                    sequence_gap_reason_dict[merchant_id][
                        "invalid_reason"
                    ]
                )

        # -----------------------------------------------------
        # 7E. Separate valid and invalid event records
        # -----------------------------------------------------

        if is_invalid or merchant_id in sequence_gap_reason_dict:

            invalid_event_records.append({
                "merchant_snapshot": merchant_snapshot,
                "event_metadata": event_metadata,
                "invalid_reason": invalid_reason
            })

        else:

            fully_validated_event_records.append({
                "merchant_snapshot": merchant_snapshot,
                "event_metadata": event_metadata
            })

    # ---------------------------------------------------------
    # 8. Retrieval summary
    # ---------------------------------------------------------

    print(
        f"Total merchant events retrieved: "
        f"{len(event_record_list)}"
    )

    print(
        f"Fully validated merchant events: "
        f"{len(fully_validated_event_records)}"
    )

    print(
        f"Invalid merchant events: "
        f"{len(invalid_event_records)}"
    )

    print(
        f"Invalid merchant checkpoints: "
        f"{len(invalid_checkpoints)}"
    )

    return (
        fully_validated_event_records,
        invalid_event_records,
        invalid_checkpoints
    )

