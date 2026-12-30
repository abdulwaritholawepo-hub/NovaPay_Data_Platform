
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

import logging
import uuid

from sqlalchemy import text

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection
)

from production_database.merchant_baseline_snapshot import (
    get_merchant_baseline_snapshot
)

from transform.merchants_transformation import (
    transform_merchants
)

from transform.merchant_transformer_helper import (
    MERCHANT_COLUMN_ORDER
)

from config import logging_config


logger = logging.getLogger(__name__)

analytics_engine = analytics_database_engine_connection()


# ---------------------------------------------------------
# 1. PREPARE MERCHANT BASELINE RECORDS
# ---------------------------------------------------------

def prepare_merchant_baseline_records(merchant_snapshot_list):
    """
    Separate merchant dimension records from baseline checkpoint records.

    The event sequence is retained in the checkpoint records and
    excluded from the records passed to the merchant transformer.
    """

    merchant_records = []
    checkpoint_records = []

    for merchant in merchant_snapshot_list:

        merchant_record = {
            key: value
            for key, value in merchant.items()
            if key != "event_sequence"
        }

        merchant_records.append(merchant_record)

        checkpoint_records.append({
            "merchant_id": merchant["merchant_id"],
            "baseline_event_sequence": merchant["event_sequence"]
        })

    logger.info(
        "PREPARATION | Merchant baseline records prepared | "
        "merchants=%d | checkpoints=%d",
        len(merchant_records),
        len(checkpoint_records)
    )

    return merchant_records, checkpoint_records


# ---------------------------------------------------------
# 2. TRANSFORM MERCHANT BASELINE RECORDS
# ---------------------------------------------------------

def transform_merchant_baseline(merchant_records):
    """
    Transform prepared merchant records using the existing
    merchant transformation component.
    """

    logger.info(
        "TRANSFORMATION | Starting merchant baseline transformation"
    )

    transformed_merchants = transform_merchants(
        merchant_data=merchant_records
    )

    logger.info(
        "TRANSFORMATION | Merchant baseline transformation completed | "
        "records=%d",
        len(transformed_merchants)
    )

    return transformed_merchants


# ---------------------------------------------------------
# 3. PREPARE MERCHANT DIMENSION RECORDS
# ---------------------------------------------------------

def prepare_merchant_dimension_records(
    transformed_merchants,
    baseline_valid_from
):
    """
    Prepare transformed merchants for insertion into gold.dim_merchant.

    SCD Type 2 fields are initialized at the baseline snapshot boundary.
    merchant_key is excluded because SQL Server generates it.
    """

    dimension_records = []

    for merchant in transformed_merchants:

        dimension_record = {
            column: merchant.get(column)
            for column in MERCHANT_COLUMN_ORDER
        }

        dimension_record.update({
            "valid_from": baseline_valid_from,
            "valid_to": None,
            "is_current": True
        })

        dimension_records.append(dimension_record)

    logger.info(
        "PREPARATION | Merchant dimension records prepared | records=%d",
        len(dimension_records)
    )

    return dimension_records


# ---------------------------------------------------------
# 4. VALIDATE MERCHANT BASELINE RECORDS
# ---------------------------------------------------------

def validate_merchant_baseline_records(
    dimension_records,
    expected_merchant_count
):
    """
    Validate baseline record count, uniqueness and initial SCD2 state.
    """

    if expected_merchant_count <= 0:
        raise ValueError(
            "Expected merchant count must be greater than zero."
        )

    if len(dimension_records) != expected_merchant_count:
        raise ValueError(
            "Merchant baseline record count mismatch. "
            f"Expected={expected_merchant_count}, "
            f"Actual={len(dimension_records)}"
        )

    merchant_ids = [
        merchant["merchant_id"]
        for merchant in dimension_records
    ]

    if len(merchant_ids) != len(set(merchant_ids)):
        raise ValueError(
            "Duplicate merchant IDs detected in baseline records."
        )

    valid_from_values = {
        merchant["valid_from"]
        for merchant in dimension_records
    }

    if len(valid_from_values) != 1:
        raise ValueError(
            "Merchant baseline records must share one valid_from timestamp."
        )

    for merchant in dimension_records:

        if merchant["valid_to"] is not None:
            raise ValueError(
                "Initial merchant baseline valid_to must be None."
            )

        if merchant["is_current"] is not True:
            raise ValueError(
                "Initial merchant baseline is_current must be True."
            )

        if merchant["merchant_id"] is None:
            raise ValueError(
                "Merchant baseline contains a missing merchant_id."
            )

        if merchant["account_number"] is None:
            raise ValueError(
                "Merchant baseline contains a missing account_number."
            )

    logger.info(
        "VALIDATION | Merchant baseline records passed validation"
    )


def validate_merchant_dimension_schema(dimension_records):
    """
    Ensure every merchant dimension record contains exactly the
    expected insert columns.
    """

    expected_columns = set(MERCHANT_COLUMN_ORDER) | {
        "valid_from",
        "valid_to",
        "is_current"
    }

    for index, merchant in enumerate(dimension_records, start=1):

        actual_columns = set(merchant.keys())

        missing_columns = expected_columns - actual_columns
        unexpected_columns = actual_columns - expected_columns

        if missing_columns or unexpected_columns:

            raise ValueError(
                f"Merchant dimension schema mismatch at record {index}. "
                f"Missing={missing_columns}, "
                f"Unexpected={unexpected_columns}"
            )

    logger.info(
        "VALIDATION | Merchant dimension schema validation completed"
    )


# ---------------------------------------------------------
# 5. LOAD MERCHANT BASELINE
# ---------------------------------------------------------

def load_merchant_baseline(
    baseline_run_id,
    dimension_records,
    checkpoint_records,
    snapshot_at,
    expected_merchant_count
):
    """
    Load merchant dimension records and baseline checkpoints
    within one analytics database transaction.
    """

    if len(dimension_records) != expected_merchant_count:
        raise ValueError(
            "Dimension record count does not match expected merchant count."
        )

    if len(checkpoint_records) != expected_merchant_count:
        raise ValueError(
            "Checkpoint record count does not match expected merchant count."
        )

    dimension_merchant_ids = {
        record["merchant_id"]
        for record in dimension_records
    }

    checkpoint_merchant_ids = {
        record["merchant_id"]
        for record in checkpoint_records
    }

    if dimension_merchant_ids != checkpoint_merchant_ids:
        raise ValueError(
            "Merchant dimension and checkpoint IDs do not match."
        )

    if len(checkpoint_merchant_ids) != len(checkpoint_records):
        raise ValueError(
            "Duplicate merchant IDs detected in baseline checkpoints."
        )

    for checkpoint in checkpoint_records:

        sequence = checkpoint["baseline_event_sequence"]

        if (
            not isinstance(sequence, int)
            or isinstance(sequence, bool)
            or sequence < 0
        ):
            raise ValueError(
                "Baseline event sequence must be a non-negative integer."
            )

    for merchant in dimension_records:

        if merchant["valid_from"] != snapshot_at:
            raise ValueError(
                "Merchant valid_from must match the snapshot timestamp."
            )

    validate_merchant_dimension_schema(dimension_records)

    dimension_columns = list(dimension_records[0].keys())

    dimension_column_sql = ", ".join(dimension_columns)

    dimension_parameter_sql = ", ".join(
        f":{column}"
        for column in dimension_columns
    )

    insert_dimension_query = text(f"""
        INSERT INTO gold.dim_merchant (
            {dimension_column_sql}
        )
        VALUES (
            {dimension_parameter_sql}
        )
    """)

    insert_checkpoint_query = text("""
        INSERT INTO gold.merchant_baseline_checkpoint (
            baseline_run_id,
            merchant_id,
            baseline_event_sequence,
            captured_at
        )
        VALUES (
            :baseline_run_id,
            :merchant_id,
            :baseline_event_sequence,
            :captured_at
        )
    """)

    checkpoint_insert_records = [
        {
            "baseline_run_id": baseline_run_id,
            "merchant_id": checkpoint["merchant_id"],
            "baseline_event_sequence": checkpoint[
                "baseline_event_sequence"
            ],
            "captured_at": snapshot_at
        }
        for checkpoint in checkpoint_records
    ]

    with analytics_engine.begin() as conn:

        baseline_run = conn.execute(
            text("""
                SELECT
                    status,
                    expected_merchant_count
                FROM gold.merchant_baseline_run
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE baseline_run_id = :baseline_run_id
            """),
            {
                "baseline_run_id": baseline_run_id
            }
        ).mappings().one_or_none()

        if baseline_run is None:
            raise ValueError(
                "Merchant baseline run does not exist."
            )

        if baseline_run["status"] != "IN_PROGRESS":
            raise ValueError(
                "Merchant baseline run is not IN_PROGRESS."
            )

        if (
            baseline_run["expected_merchant_count"]
            != expected_merchant_count
        ):
            raise ValueError(
                "Merchant baseline expected count does not match run metadata."
            )

        existing_dimension_count = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM gold.dim_merchant WITH (TABLOCKX, HOLDLOCK)
            """)
        ).scalar_one()

        if existing_dimension_count != 0:
            raise ValueError(
                "gold.dim_merchant must be empty before initial baseline loading."
            )

        existing_checkpoint_count = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM gold.merchant_baseline_checkpoint
                    WITH (TABLOCKX, HOLDLOCK)
            """)
        ).scalar_one()

        if existing_checkpoint_count != 0:
            raise ValueError(
                "Merchant baseline checkpoints must be empty "
                "before initial baseline loading."
            )

        conn.execute(
            insert_dimension_query,
            dimension_records
        )

        conn.execute(
            insert_checkpoint_query,
            checkpoint_insert_records
        )

    logger.info(
        "LOAD | Merchant baseline loaded successfully | "
        "run_id=%s | merchants=%d | checkpoints=%d",
        baseline_run_id,
        expected_merchant_count,
        len(checkpoint_insert_records)
    )


# ---------------------------------------------------------
# 6. FINALIZE MERCHANT BASELINE
# ---------------------------------------------------------

def finalize_merchant_baseline(
    baseline_run_id,
    expected_merchant_count
):
    """
    Verify the completed merchant baseline and update the
    active baseline control record.
    """

    with analytics_engine.begin() as conn:

        baseline_run = conn.execute(
            text("""
                SELECT
                    status,
                    expected_merchant_count
                FROM gold.merchant_baseline_run
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE baseline_run_id = :baseline_run_id
            """),
            {
                "baseline_run_id": baseline_run_id
            }
        ).mappings().one_or_none()

        if baseline_run is None:
            raise ValueError(
                "Merchant baseline run does not exist."
            )

        if baseline_run["status"] != "IN_PROGRESS":
            raise ValueError(
                "Merchant baseline run cannot be finalized."
            )

        if (
            baseline_run["expected_merchant_count"]
            != expected_merchant_count
        ):
            raise ValueError(
                "Expected merchant count does not match baseline run."
            )

        checkpoint_summary = conn.execute(
            text("""
                SELECT
                    COUNT(*) AS checkpoint_count,
                    COUNT(DISTINCT merchant_id) AS distinct_checkpoint_count
                FROM gold.merchant_baseline_checkpoint
                WHERE baseline_run_id = :baseline_run_id
            """),
            {
                "baseline_run_id": baseline_run_id
            }
        ).mappings().one()

        dimension_summary = conn.execute(
            text("""
                SELECT
                    COUNT(*) AS dimension_count,
                    COUNT(DISTINCT merchant_id) AS distinct_dimension_count,
                    SUM(
                        CASE WHEN is_current = 1 THEN 1 ELSE 0 END
                    ) AS current_dimension_count,
                    SUM(
                        CASE WHEN is_current = 1
                             AND valid_to IS NULL
                             THEN 1 ELSE 0 END
                    ) AS valid_current_dimension_count
                FROM gold.dim_merchant
            """)
        ).mappings().one()

        if (
            checkpoint_summary["checkpoint_count"]
            != expected_merchant_count
            or checkpoint_summary["distinct_checkpoint_count"]
            != expected_merchant_count
        ):
            raise ValueError(
                "Merchant baseline checkpoint verification failed."
            )

        if (
            dimension_summary["dimension_count"]
            != expected_merchant_count
            or dimension_summary["distinct_dimension_count"]
            != expected_merchant_count
            or dimension_summary["current_dimension_count"]
            != expected_merchant_count
            or dimension_summary["valid_current_dimension_count"]
            != expected_merchant_count
        ):
            raise ValueError(
                "Merchant baseline dimension verification failed."
            )

        conn.execute(
            text("""
                UPDATE gold.merchant_baseline_run
                SET
                    status = 'COMPLETED',
                    completed_at = SYSUTCDATETIME(),
                    loaded_merchant_count = :loaded_merchant_count
                WHERE baseline_run_id = :baseline_run_id
            """),
            {
                "baseline_run_id": baseline_run_id,
                "loaded_merchant_count": expected_merchant_count
            }
        )

        control_exists = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM gold.merchant_baseline_control
                WHERE control_id = 1
            """)
        ).scalar_one()

        if control_exists:

            conn.execute(
                text("""
                    UPDATE gold.merchant_baseline_control
                    SET
                        active_baseline_run_id = :baseline_run_id,
                        updated_at = SYSUTCDATETIME()
                    WHERE control_id = 1
                """),
                {
                    "baseline_run_id": baseline_run_id
                }
            )

        else:

            conn.execute(
                text("""
                    INSERT INTO gold.merchant_baseline_control (
                        control_id,
                        active_baseline_run_id,
                        updated_at
                    )
                    VALUES (
                        1,
                        :baseline_run_id,
                        SYSUTCDATETIME()
                    )
                """),
                {
                    "baseline_run_id": baseline_run_id
                }
            )

    logger.info(
        "SUCCESS | Merchant baseline finalized | run_id=%s",
        baseline_run_id
    )


# ---------------------------------------------------------
# 7. CREATE MERCHANT BASELINE RUN
# ---------------------------------------------------------

def create_merchant_baseline_run(expected_merchant_count):
    """
    Create a new merchant baseline run and prevent concurrent
    baseline runs.
    """

    if expected_merchant_count <= 0:
        raise ValueError(
            "Expected merchant count must be greater than zero."
        )

    baseline_run_id = str(uuid.uuid4())

    with analytics_engine.begin() as conn:

        existing_run = conn.execute(
            text("""
                SELECT TOP (1)
                    baseline_run_id
                FROM gold.merchant_baseline_run
                    WITH (UPDLOCK, HOLDLOCK)
                WHERE status = 'IN_PROGRESS'
            """)
        ).mappings().first()

        if existing_run is not None:
            raise ValueError(
                "Another merchant baseline run is already IN_PROGRESS."
            )

        started_at = conn.execute(
            text("""
                SELECT SYSUTCDATETIME()
            """)
        ).scalar_one()

        conn.execute(
            text("""
                INSERT INTO gold.merchant_baseline_run (
                    baseline_run_id,
                    status,
                    started_at,
                    expected_merchant_count,
                    loaded_merchant_count
                )
                VALUES (
                    :baseline_run_id,
                    'IN_PROGRESS',
                    :started_at,
                    :expected_merchant_count,
                    0
                )
            """),
            {
                "baseline_run_id": baseline_run_id,
                "started_at": started_at,
                "expected_merchant_count": expected_merchant_count
            }
        )

    logger.info(
        "BASELINE RUN | Created | run_id=%s | expected_merchants=%d",
        baseline_run_id,
        expected_merchant_count
    )

    return baseline_run_id, started_at


# ---------------------------------------------------------
# 8. MARK MERCHANT BASELINE RUN AS FAILED
# ---------------------------------------------------------

def fail_merchant_baseline_run(
    baseline_run_id,
    failure_reason
):
    """
    Mark an unsuccessful baseline run as FAILED.
    """

    with analytics_engine.begin() as conn:

        conn.execute(
            text("""
                UPDATE gold.merchant_baseline_run
                SET
                    status = 'FAILED',
                    failed_at = SYSUTCDATETIME(),
                    failure_reason = :failure_reason
                WHERE baseline_run_id = :baseline_run_id
                  AND status = 'IN_PROGRESS'
            """),
            {
                "baseline_run_id": baseline_run_id,
                "failure_reason": str(failure_reason)[:2000]
            }
        )

    logger.error(
        "BASELINE RUN | Failed | run_id=%s | reason=%s",
        baseline_run_id,
        failure_reason
    )


# ---------------------------------------------------------
# 9. EXECUTE MERCHANT BASELINE PIPELINE
# ---------------------------------------------------------

def run_merchant_baseline_pipeline():

    baseline_run_id = None

    try:

        logger.info(
            "START | Merchant baseline pipeline started"
        )

        # Retrieve consistent production snapshot.
        snapshot_result = get_merchant_baseline_snapshot()

        snapshot_at = snapshot_result["snapshot_at"]

        merchant_snapshot_list = snapshot_result[
            "merchant_snapshot_list"
        ]

        expected_merchant_count = len(merchant_snapshot_list)

        if expected_merchant_count <= 0:
            raise ValueError(
                "Merchant baseline snapshot returned no merchants."
            )

        # Create baseline run.
        baseline_run_id, started_at = create_merchant_baseline_run(
            expected_merchant_count
        )

        # Prepare dimension and checkpoint records.
        (
            merchant_records,
            checkpoint_records
        ) = prepare_merchant_baseline_records(
            merchant_snapshot_list
        )

        # Transform merchant records.
        transformed_merchants = transform_merchant_baseline(
            merchant_records
        )

        # Prepare dimension records.
        dimension_records = prepare_merchant_dimension_records(
            transformed_merchants,
            snapshot_at
        )

        # Validate dimension records.
        validate_merchant_baseline_records(
            dimension_records,
            expected_merchant_count
        )

        validate_merchant_dimension_schema(
            dimension_records
        )

        # Load dimension and checkpoints.
        load_merchant_baseline(
            baseline_run_id=baseline_run_id,
            dimension_records=dimension_records,
            checkpoint_records=checkpoint_records,
            snapshot_at=snapshot_at,
            expected_merchant_count=expected_merchant_count
        )

        # Verify and finalize baseline.
        finalize_merchant_baseline(
            baseline_run_id=baseline_run_id,
            expected_merchant_count=expected_merchant_count
        )

        result = {
            "baseline_run_id": baseline_run_id,
            "status": "COMPLETED",
            "snapshot_at": snapshot_at,
            "expected_merchant_count": expected_merchant_count,
            "loaded_merchant_count": len(dimension_records),
            "checkpoint_count": len(checkpoint_records)
        }

        logger.info(
            "SUCCESS | Merchant baseline pipeline completed | %s",
            result
        )

        return result

    except Exception as error:

        logger.exception(
            "FAILURE | Merchant baseline pipeline failed"
        )

        if baseline_run_id is not None:

            try:
                fail_merchant_baseline_run(
                    baseline_run_id,
                    error
                )

            except Exception:
                logger.exception(
                    "FAILURE | Unable to mark merchant baseline run as FAILED"
                )

        raise


# ---------------------------------------------------------
# 10. MAIN EXECUTION
# ---------------------------------------------------------

if __name__ == "__main__":

    try:

        baseline_result = run_merchant_baseline_pipeline()

        print("\nMERCHANT BASELINE RESULT")
        print("-----------------------")

        for key, value in baseline_result.items():
            print(f"{key}: {value}")

    finally:

        analytics_engine.dispose()
