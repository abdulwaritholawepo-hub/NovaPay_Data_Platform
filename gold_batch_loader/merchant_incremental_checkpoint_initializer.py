
import os
import sys

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from sqlalchemy import text


def initialize_merchant_incremental_checkpoints(
    production_engine,
    analytics_engine,
    before_insert=None
):
    """
    Initialize missing merchant incremental checkpoints using the
    active completed merchant baseline.

    Baseline merchants start from their captured baseline event sequence.
    Merchants created after the baseline start from sequence zero so
    their initial merchant_insert event can be retrieved.

    Existing incremental checkpoints are preserved and never reset.

    Production and Analytics are accessed through their respective engines.

    Args:
        production_engine: Engine connected to NovaPayDB.
        analytics_engine: Engine connected to NovaPay_Analytics.
        before_insert: Optional test callback executed before insertion.

    Returns:
        dict: Initialization summary.
    """

    # ---------------------------------------------------------
    # 1. Retrieve current Production merchant IDs.
    # ---------------------------------------------------------

    with production_engine.connect() as production_conn:

        production_merchants = production_conn.execute(
            text("""
                SELECT merchant_id
                FROM dbo.Merchants
                ORDER BY merchant_id
            """)
        ).mappings().all()

    production_merchant_ids = {
        merchant["merchant_id"]
        for merchant in production_merchants
    }

    if not production_merchant_ids:
        raise ValueError(
            "No Production merchants were found."
        )

    # ---------------------------------------------------------
    # 2. Retrieve the active completed baseline and checkpoints.
    # ---------------------------------------------------------

    with analytics_engine.begin() as analytics_conn:

        active_baseline = analytics_conn.execute(
            text("""
                SELECT
                    run.baseline_run_id,
                    run.status
                FROM gold.merchant_baseline_control AS control
                INNER JOIN gold.merchant_baseline_run AS run
                    ON run.baseline_run_id =
                       control.active_baseline_run_id
                WHERE control.control_id = 1
            """)
        ).mappings().one_or_none()

        if active_baseline is None:
            raise ValueError(
                "No active merchant baseline was found."
            )

        if active_baseline["status"] != "COMPLETED":
            raise ValueError(
                "The active merchant baseline is not COMPLETED."
            )

        baseline_run_id = active_baseline["baseline_run_id"]

        baseline_checkpoints = analytics_conn.execute(
            text("""
                SELECT
                    merchant_id,
                    baseline_event_sequence
                FROM gold.merchant_baseline_checkpoint
                WHERE baseline_run_id = :baseline_run_id
                ORDER BY merchant_id
            """),
            {
                "baseline_run_id": baseline_run_id
            }
        ).mappings().all()

        if not baseline_checkpoints:
            raise ValueError(
                "The active merchant baseline contains no checkpoints."
            )

        # -----------------------------------------------------
        # 3. Validate baseline checkpoint records.
        # -----------------------------------------------------

        baseline_checkpoint_map = {}

        for checkpoint in baseline_checkpoints:

            merchant_id = checkpoint["merchant_id"]
            sequence = checkpoint["baseline_event_sequence"]

            if (
                not isinstance(merchant_id, int)
                or isinstance(merchant_id, bool)
                or merchant_id <= 0
            ):
                raise ValueError(
                    "Baseline merchant_id must be a positive integer."
                )

            if (
                not isinstance(sequence, int)
                or isinstance(sequence, bool)
                or sequence < 0
            ):
                raise ValueError(
                    "Baseline event sequence must be a "
                    "non-negative integer."
                )

            if merchant_id in baseline_checkpoint_map:
                raise ValueError(
                    f"Duplicate baseline checkpoint for merchant "
                    f"{merchant_id}."
                )

            baseline_checkpoint_map[merchant_id] = sequence

        # Every baseline merchant must still exist in Production.
        missing_production_merchants = (
            set(baseline_checkpoint_map)
            - production_merchant_ids
        )

        if missing_production_merchants:
            raise ValueError(
                "Baseline merchants are missing from Production: "
                f"{missing_production_merchants}"
            )

        # -----------------------------------------------------
        # 4. Retrieve existing incremental checkpoints.
        # -----------------------------------------------------

        existing_checkpoints = analytics_conn.execute(
            text("""
                SELECT
                    merchant_id,
                    last_event_sequence
                FROM gold.merchant_incremental_checkpoint
                    WITH (UPDLOCK, HOLDLOCK)
                ORDER BY merchant_id
            """)
        ).mappings().all()

        existing_checkpoint_map = {}

        for checkpoint in existing_checkpoints:

            merchant_id = checkpoint["merchant_id"]
            sequence = checkpoint["last_event_sequence"]

            if (
                not isinstance(merchant_id, int)
                or isinstance(merchant_id, bool)
                or merchant_id <= 0
            ):
                raise ValueError(
                    "Existing checkpoint merchant_id must be "
                    "a positive integer."
                )

            if (
                not isinstance(sequence, int)
                or isinstance(sequence, bool)
                or sequence < 0
            ):
                raise ValueError(
                    f"Invalid existing event sequence for "
                    f"merchant {merchant_id}."
                )

            if merchant_id in existing_checkpoint_map:
                raise ValueError(
                    f"Duplicate incremental checkpoint for "
                    f"merchant {merchant_id}."
                )

            existing_checkpoint_map[merchant_id] = sequence

        # Existing checkpoints must correspond to Production merchants.
        invalid_existing_merchants = (
            set(existing_checkpoint_map)
            - production_merchant_ids
        )

        if invalid_existing_merchants:
            raise ValueError(
                "Existing incremental checkpoints reference "
                "merchants missing from Production: "
                f"{invalid_existing_merchants}"
            )

        # -----------------------------------------------------
        # 5. Identify merchants requiring initialization.
        # -----------------------------------------------------

        merchants_without_checkpoints = (
            production_merchant_ids
            - set(existing_checkpoint_map)
        )

        checkpoint_records = []

        for merchant_id in sorted(merchants_without_checkpoints):

            if merchant_id in baseline_checkpoint_map:

                initial_sequence = baseline_checkpoint_map[merchant_id]

            else:

                # Merchant created after the baseline.
                # Its initial merchant_insert event is sequence 1.
                # Starting at zero ensures that event is retrieved.
                initial_sequence = 0

            checkpoint_records.append({
                "merchant_id": merchant_id,
                "last_event_sequence": initial_sequence
            })

        # -----------------------------------------------------
        # 6. Insert missing checkpoints without resetting existing ones.
        # -----------------------------------------------------

        if checkpoint_records:

            if before_insert is not None:
                before_insert()

            analytics_conn.execute(
                text("""
                    INSERT INTO gold.merchant_incremental_checkpoint (
                        merchant_id,
                        last_event_sequence
                    )
                    SELECT
                        :merchant_id,
                        :last_event_sequence
                    WHERE NOT EXISTS (
                        SELECT 1
                        FROM gold.merchant_incremental_checkpoint
                            WITH (UPDLOCK, HOLDLOCK)
                        WHERE merchant_id = :merchant_id
                    )
                """),
                checkpoint_records
            )

        # -----------------------------------------------------
        # 7. Verify final checkpoint state.
        # -----------------------------------------------------

        final_checkpoints = analytics_conn.execute(
            text("""
                SELECT
                    merchant_id,
                    last_event_sequence
                FROM gold.merchant_incremental_checkpoint
                ORDER BY merchant_id
            """)
        ).mappings().all()

        final_checkpoint_map = {
            checkpoint["merchant_id"]:
                checkpoint["last_event_sequence"]
            for checkpoint in final_checkpoints
        }

        missing_final_checkpoints = (
            production_merchant_ids
            - set(final_checkpoint_map)
        )

        if missing_final_checkpoints:
            raise RuntimeError(
                "Merchant checkpoint initialization incomplete. "
                f"Missing merchants: {missing_final_checkpoints}"
            )

        # Existing checkpoint values must remain unchanged.
        for merchant_id, previous_sequence in existing_checkpoint_map.items():

            if final_checkpoint_map.get(merchant_id) != previous_sequence:
                raise RuntimeError(
                    f"Existing checkpoint was unexpectedly changed "
                    f"for merchant {merchant_id}."
                )

        # Newly initialized baseline merchants must match the baseline.
        for merchant_id in merchants_without_checkpoints:

            expected_sequence = (
                baseline_checkpoint_map.get(merchant_id, 0)
            )

            if final_checkpoint_map[merchant_id] != expected_sequence:
                raise RuntimeError(
                    f"Incorrect initialized sequence for merchant "
                    f"{merchant_id}. Expected={expected_sequence}, "
                    f"Actual={final_checkpoint_map[merchant_id]}."
                )

    # ---------------------------------------------------------
    # 8. Return initialization summary.
    # ---------------------------------------------------------

    initialized_baseline_count = sum(
        1
        for record in checkpoint_records
        if record["merchant_id"] in baseline_checkpoint_map
    )

    initialized_post_baseline_count = (
        len(checkpoint_records) - initialized_baseline_count
    )

    return {
        "baseline_run_id": baseline_run_id,
        "production_merchant_count": len(production_merchant_ids),
        "existing_checkpoint_count": len(existing_checkpoint_map),
        "initialized_checkpoint_count": len(checkpoint_records),
        "initialized_baseline_merchant_count": initialized_baseline_count,
        "initialized_post_baseline_merchant_count": initialized_post_baseline_count,
        "total_checkpoint_count": len(final_checkpoint_map)
    }


if __name__ == "__main__":

    from production_database.production_DB_connection import (
        production_database_engine_connection
    )

    from analytics_database.analytics_DB_connection import (
        analytics_database_engine_connection
    )

    production_engine = production_database_engine_connection()
    analytics_engine = analytics_database_engine_connection()

    try:

        result = initialize_merchant_incremental_checkpoints(
            production_engine=production_engine,
            analytics_engine=analytics_engine
        )

        print("\nMERCHANT INCREMENTAL CHECKPOINT INITIALIZATION")
        print("----------------------------------------------")

        for key, value in result.items():
            print(f"{key}: {value}")

    finally:

        production_engine.dispose()
        analytics_engine.dispose()
