
import os
import sys

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

import logging

from sqlalchemy import text

from production_database.production_DB_connection import (
    production_database_engine_connection,
)

logger = logging.getLogger(__name__)


def get_merchant_baseline_snapshot():
    """
    Retrieve a consistent snapshot of Production merchants
    together with their latest captured event sequence.

    Merchants without event history receive event_sequence 0.

    Returns:
        dict:
            snapshot_at: Timestamp defining the snapshot boundary.
            merchant_snapshot_list: List of merchant snapshots.
    """

    logger.info(
        "START | Merchant baseline snapshot retrieval started"
    )

    production_engine = production_database_engine_connection()

    with production_engine.connect() as connection:

        connection.execute(
            text("SET TRANSACTION ISOLATION LEVEL SNAPSHOT")
        )
        connection.commit()

        with connection.begin():

            merchant_snapshot = connection.execute(
                text("""
                    SELECT
                        snapshot_boundary.snapshot_at,
                        m.merchant_id,
                        COALESCE(e.event_sequence, 0) AS event_sequence,
                        m.merchant_name,
                        m.category,
                        m.email,
                        m.phone_number,
                        m.city,
                        m.state,
                        m.account_number,
                        m.merchant_status,
                        m.created_at
                    FROM dbo.Merchants AS m
                    CROSS JOIN (
                        SELECT SYSUTCDATETIME() AS snapshot_at
                    ) AS snapshot_boundary
                    LEFT JOIN (
                        SELECT
                            merchant_id,
                            MAX(event_sequence) AS event_sequence
                        FROM dbo.MerchantChangeEvents
                        GROUP BY merchant_id
                    ) AS e
                        ON m.merchant_id = e.merchant_id
                """)
            ).mappings().all()

    if not merchant_snapshot:
        raise ValueError(
            "Merchant baseline snapshot returned no records."
        )

    snapshot_at = merchant_snapshot[0]["snapshot_at"]

    merchant_snapshot_list = [
        {
            key: value
            for key, value in merchant.items()
            if key != "snapshot_at"
        }
        for merchant in merchant_snapshot
    ]

    logger.info(
        "SUCCESS | Merchant baseline snapshot retrieved | "
        "records=%d | snapshot_at=%s",
        len(merchant_snapshot_list),
        snapshot_at,
    )

    return {
        "snapshot_at": snapshot_at,
        "merchant_snapshot_list": merchant_snapshot_list,
    }
