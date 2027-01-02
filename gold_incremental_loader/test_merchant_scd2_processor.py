
import pytest

from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from analytics_database.analytics_DB_connection import (
    analytics_database_engine_connection,
)

from gold_incremental_loader.merchant_scd2_processor import (
    apply_merchant_scd2_change,
)


TEST_MERCHANT_IDS = [
    990001,
    990002,
    990003,
    990004,
    990005,
    990006,
    990007,
    990008,
    990009,
]


# --------------------------------------------------
# Test data helper
# --------------------------------------------------

def create_transformed_merchant(merchant_id):
    return {
        "merchant_id": merchant_id,
        "merchant_name": "Test Merchant",
        "category": "Supermarket",
        "segment": "Retail",
        "email": f"merchant{merchant_id}@example.com",
        "email_domain": "example.com",
        "duplicate_email": None,
        "phone_number": "08012345678",
        "city": "Lagos",
        "state": "Lagos",
        "location": "Lagos, Lagos",
        "account_number": str(1000000000 + merchant_id),
        "merchant_status": "Active",
        "is_active": True,
        "created_at": datetime(2025, 1, 1),
        "merchant_tenure_days": 365,
        "tenure_category": "Established",
    }


# --------------------------------------------------
# Seed helper
# --------------------------------------------------

def seed_current_merchant(conn, merchant):

    conn.execute(
        text("""
            INSERT INTO gold.dim_merchant (
                merchant_id,
                account_number,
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
                :account_number,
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
            **merchant,
            "valid_from": datetime(2025, 1, 1),
        },
    )


# --------------------------------------------------
# Database fixture
# --------------------------------------------------

@pytest.fixture(scope="module")
def analytics_engine():

    engine = analytics_database_engine_connection()

    with engine.connect() as conn:

        existing_ids = conn.execute(
            text("""
                SELECT merchant_id
                FROM gold.dim_merchant
                WHERE merchant_id IN (
                    990001, 990002, 990003,
                    990004, 990005, 990006,
                    990007, 990008, 990009
                )
            """)
        ).scalars().all()

    if existing_ids:

        engine.dispose()

        pytest.fail(
            "Test merchant IDs already exist in Gold. "
            "Choose unused IDs before running tests: "
            f"{existing_ids}"
        )

    yield engine

    engine.dispose()


# --------------------------------------------------
# Test 1: Initial merchant INSERT
# --------------------------------------------------

def test_merchant_insert_creates_current_version(
    analytics_engine,
):

    merchant = create_transformed_merchant(990001)

    effective_at = datetime(
        2026, 1, 1, tzinfo=timezone.utc
    )

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            result = apply_merchant_scd2_change(
                conn,
                merchant,
                effective_at,
                "merchant_insert",
            )

            assert result == "INSERTED"

            record = conn.execute(
                text("""
                    SELECT *
                    FROM gold.dim_merchant
                    WHERE merchant_id = 990001
                      AND is_current = 1
                """)
            ).mappings().one()

            assert record["merchant_name"] == "Test Merchant"
            assert record["account_number"] == merchant["account_number"]
            assert record["valid_to"] is None
            assert record["is_current"] is True

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 2: Merchant UPDATE creates a new version
# --------------------------------------------------

def test_merchant_update_creates_new_version(
    analytics_engine,
):

    merchant = create_transformed_merchant(990002)

    updated_merchant = merchant.copy()
    updated_merchant["phone_number"] = "08098765432"

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            seed_current_merchant(conn, merchant)

            result = apply_merchant_scd2_change(
                conn,
                updated_merchant,
                datetime(2026, 2, 1, tzinfo=timezone.utc),
                "merchant_update",
            )

            assert result == "UPDATED"

            records = conn.execute(
                text("""
                    SELECT *
                    FROM gold.dim_merchant
                    WHERE merchant_id = 990002
                    ORDER BY valid_from
                """)
            ).mappings().all()

            assert len(records) == 2

            assert records[0]["is_current"] is False
            assert records[0]["valid_to"] is not None

            assert records[1]["is_current"] is True
            assert records[1]["valid_to"] is None
            assert records[1]["phone_number"] == "08098765432"

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 3: Unchanged event does not create a version
# --------------------------------------------------

def test_unchanged_merchant_does_not_create_new_version(
    analytics_engine,
):

    merchant = create_transformed_merchant(990003)

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            seed_current_merchant(conn, merchant)

            result = apply_merchant_scd2_change(
                conn,
                merchant,
                datetime(2026, 3, 1, tzinfo=timezone.utc),
                "merchant_update",
            )

            assert result == "UNCHANGED"

            count = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM gold.dim_merchant
                    WHERE merchant_id = 990003
                """)
            ).scalar_one()

            assert count == 1

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 4: Duplicate INSERT is rejected
# --------------------------------------------------

def test_duplicate_merchant_insert_is_rejected(
    analytics_engine,
):

    merchant = create_transformed_merchant(990004)

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            seed_current_merchant(conn, merchant)

            with pytest.raises(ValueError):

                apply_merchant_scd2_change(
                    conn,
                    merchant,
                    datetime(2026, 4, 1, tzinfo=timezone.utc),
                    "merchant_insert",
                )

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 5: UPDATE without current record is rejected
# --------------------------------------------------

def test_update_without_current_merchant_is_rejected(
    analytics_engine,
):

    merchant = create_transformed_merchant(990005)

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            with pytest.raises(ValueError):

                apply_merchant_scd2_change(
                    conn,
                    merchant,
                    datetime(2026, 5, 1, tzinfo=timezone.utc),
                    "merchant_update",
                )

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 6: Invalid merchant ID is rejected
# --------------------------------------------------

def test_invalid_merchant_id_is_rejected(
    analytics_engine,
):

    merchant = create_transformed_merchant(990006)
    merchant["merchant_id"] = None

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            with pytest.raises(ValueError):

                apply_merchant_scd2_change(
                    conn,
                    merchant,
                    datetime(2026, 6, 1, tzinfo=timezone.utc),
                    "merchant_insert",
                )

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 7: Account number cannot be changed
# --------------------------------------------------

def test_changed_account_number_is_rejected(
    analytics_engine,
):

    merchant = create_transformed_merchant(990007)

    updated_merchant = merchant.copy()
    updated_merchant["account_number"] = "99999999999999999999"

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            seed_current_merchant(conn, merchant)

            with pytest.raises(ValueError):

                apply_merchant_scd2_change(
                    conn,
                    updated_merchant,
                    datetime(2026, 7, 1, tzinfo=timezone.utc),
                    "merchant_update",
                )

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 8: Missing required attribute is rejected
# --------------------------------------------------

def test_missing_required_attribute_is_rejected(
    analytics_engine,
):

    merchant = create_transformed_merchant(990008)
    merchant.pop("merchant_name")

    with analytics_engine.connect() as conn:

        transaction = conn.begin()

        try:

            with pytest.raises(ValueError):

                apply_merchant_scd2_change(
                    conn,
                    merchant,
                    datetime(2026, 8, 1, tzinfo=timezone.utc),
                    "merchant_insert",
                )

        finally:
            transaction.rollback()


# --------------------------------------------------
# Test 9: Failed new version insert rolls back expiry
# --------------------------------------------------

def test_failed_new_version_insert_preserves_current_version(
    analytics_engine,
):

    merchant = create_transformed_merchant(990009)

    updated_merchant = merchant.copy()

    # Exceeds gold.dim_merchant.merchant_name VARCHAR(150).
    updated_merchant["merchant_name"] = "M" * 200

    with analytics_engine.connect() as conn:

        # The entire test uses one outer transaction.
        transaction = conn.begin()

        try:

            seed_current_merchant(conn, merchant)

            # Create a savepoint after seeding.
            savepoint = conn.begin_nested()

            try:

                with pytest.raises(SQLAlchemyError):

                    apply_merchant_scd2_change(
                        conn,
                        updated_merchant,
                        datetime(2026, 9, 1, tzinfo=timezone.utc),
                        "merchant_update",
                    )

            finally:

                # Undo the failed update and restore the seeded version.
                if savepoint.is_active:
                    savepoint.rollback()

            # Confirm the original version remains current.
            record = conn.execute(
                text("""
                    SELECT *
                    FROM gold.dim_merchant
                    WHERE merchant_id = 990009
                      AND is_current = 1
                """)
            ).mappings().one_or_none()

            assert record is not None
            assert record["merchant_name"] == "Test Merchant"
            assert record["valid_to"] is None
            assert record["is_current"] is True

            # Confirm no additional version was created.
            count = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM gold.dim_merchant
                    WHERE merchant_id = 990009
                """)
            ).scalar_one()

            assert count == 1

        finally:

            # Roll back both the seeded record and all test changes.
            transaction.rollback()
