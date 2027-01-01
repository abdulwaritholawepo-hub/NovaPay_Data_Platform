
import os
import sys
import uuid

import pytest
from sqlalchemy import text

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from production_database.merchant_update import update_merchant
from production_database.production_DB_connection import (
    production_database_engine_connection
)


@pytest.fixture(scope="module")
def engine():

    database_engine = production_database_engine_connection()

    yield database_engine

    database_engine.dispose()


@pytest.fixture
def merchant_id(engine):
    """
    Select an existing Production merchant.

    No Analytics baseline tables are queried here.
    """

    with engine.connect() as conn:

        merchant_id = conn.execute(text("""
            SELECT TOP (1)
                merchant_id
            FROM dbo.Merchants
            ORDER BY merchant_id
        """)).scalar_one_or_none()

    if merchant_id is None:
        pytest.skip("No merchant records exist in Production.")

    return merchant_id


def get_merchant(conn, merchant_id):

    return conn.execute(text("""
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
    }).mappings().one_or_none()


def get_event_count(conn, merchant_id):

    return conn.execute(text("""
        SELECT COUNT(*)
        FROM dbo.MerchantChangeEvents
        WHERE merchant_id = :merchant_id
    """), {
        "merchant_id": merchant_id
    }).scalar_one()


def get_max_event_sequence(conn, merchant_id):

    return conn.execute(text("""
        SELECT MAX(event_sequence)
        FROM dbo.MerchantChangeEvents
        WHERE merchant_id = :merchant_id
    """), {
        "merchant_id": merchant_id
    }).scalar_one()


def get_event(conn, event_id):

    return conn.execute(text("""
        SELECT *
        FROM dbo.MerchantChangeEvents
        WHERE event_id = :event_id
    """), {
        "event_id": event_id
    }).mappings().one_or_none()


def test_successful_merchant_update_captures_complete_snapshot(
    engine,
    merchant_id
):
    """Test multiple field updates and complete event capture."""

    with engine.connect() as conn:

        transaction = conn.begin()

        try:

            merchant_before = get_merchant(conn, merchant_id)

            assert merchant_before is not None

            previous_sequence = get_max_event_sequence(
                conn,
                merchant_id
            )

            expected_sequence = (
                previous_sequence + 1
                if previous_sequence is not None
                else 1
            )

            new_email = (
                f"merchant_{uuid.uuid4().hex[:12]}@test.com"
            )

            new_phone_number = (
                "+234" + uuid.uuid4().hex[:10]
            )

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                merchant_name="Updated Merchant Name",
                category="Transport",
                email=new_email,
                phone_number=new_phone_number,
                city="Abuja",
                state="FCT",
                merchant_status="Active"
            )

            assert event_metadata is not None

            assert event_metadata["merchant_id"] == merchant_id
            assert event_metadata["event_id"] is not None
            assert event_metadata["event_type"] == "merchant_update"
            assert (
                event_metadata["event_sequence"]
                == expected_sequence
            )

            assert event_metadata["effective_at"] is not None

            assert (
                event_metadata["effective_at"]
                == event_metadata["recorded_at"]
            )

            merchant_after = get_merchant(conn, merchant_id)

            assert merchant_after["merchant_name"] == "Updated Merchant Name"
            assert merchant_after["category"] == "Transport"
            assert merchant_after["email"] == new_email
            assert merchant_after["phone_number"] == new_phone_number
            assert merchant_after["city"] == "Abuja"
            assert merchant_after["state"] == "FCT"
            assert merchant_after["merchant_status"] == "Active"

            # Account number must never be updated.
            assert (
                merchant_after["account_number"]
                == merchant_before["account_number"]
            )

            event_record = get_event(
                conn,
                event_metadata["event_id"]
            )

            assert event_record is not None

            snapshot_columns = [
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

            for column in snapshot_columns:

                assert event_record[column] == merchant_after[column], (
                    f"Snapshot mismatch for {column}"
                )

            assert event_record["event_type"] == "merchant_update"

            assert (
                event_record["event_sequence"]
                == expected_sequence
            )

            assert event_record["effective_at"] is not None
            assert event_record["recorded_at"] is not None

        finally:

            transaction.rollback()


def test_first_update_without_event_history_starts_at_sequence_one(
    engine
):
    """
    Test that a baseline merchant without Production event history
    receives event sequence 1 on its first update.
    """

    with engine.connect() as conn:

        # The SELECT starts SQLAlchemy's transaction automatically.
        # Reuse that transaction instead of calling conn.begin() again.

        try:

            merchant_id = conn.execute(text("""
                SELECT TOP (1)
                    m.merchant_id
                FROM dbo.Merchants AS m
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM dbo.MerchantChangeEvents AS e
                    WHERE e.merchant_id = m.merchant_id
                )
                ORDER BY m.merchant_id
            """)).scalar_one_or_none()

            if merchant_id is None:
                pytest.skip(
                    "No merchant without event history is available."
                )

            merchant_before = get_merchant(conn, merchant_id)

            assert merchant_before is not None

            assert (
                get_max_event_sequence(conn, merchant_id)
                is None
            )

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                category="First Event Test"
            )

            assert event_metadata is not None

            assert event_metadata["event_sequence"] == 1

            assert (
                get_max_event_sequence(conn, merchant_id)
                == 1
            )

            event_record = get_event(
                conn,
                event_metadata["event_id"]
            )

            assert event_record is not None
            assert event_record["event_sequence"] == 1
            assert event_record["category"] == "First Event Test"

        finally:
            conn.rollback()



def test_existing_event_sequence_is_incremented(
    engine,
    merchant_id
):
    """
    Test that an existing merchant event sequence is incremented.
    """

    with engine.connect() as conn:

        transaction = conn.begin()

        try:

            previous_sequence = get_max_event_sequence(
                conn,
                merchant_id
            )

            if previous_sequence is None:
                pytest.skip(
                    "Selected merchant has no existing event history."
                )

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                category="Sequence Increment Test"
            )

            assert event_metadata is not None

            assert (
                event_metadata["event_sequence"]
                == previous_sequence + 1
            )

            assert (
                get_max_event_sequence(conn, merchant_id)
                == previous_sequence + 1
            )

        finally:

            transaction.rollback()


def test_none_values_do_not_change_merchant_or_create_event(
    engine,
    merchant_id
):
    """Test that supplying None for every field causes no update."""

    with engine.connect() as conn:

        transaction = conn.begin()

        try:

            merchant_before = get_merchant(conn, merchant_id)

            event_count_before = get_event_count(
                conn,
                merchant_id
            )

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                merchant_name=None,
                category=None,
                email=None,
                phone_number=None,
                city=None,
                state=None,
                merchant_status=None
            )

            assert event_metadata is None

            merchant_after = get_merchant(conn, merchant_id)

            assert dict(merchant_after) == dict(merchant_before)

            event_count_after = get_event_count(
                conn,
                merchant_id
            )

            assert event_count_after == event_count_before

        finally:

            transaction.rollback()


def test_unchanged_values_do_not_create_event(
    engine,
    merchant_id
):
    """Test that identical supplied values do not create events."""

    with engine.connect() as conn:

        transaction = conn.begin()

        try:

            merchant_before = get_merchant(conn, merchant_id)

            event_count_before = get_event_count(
                conn,
                merchant_id
            )

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                merchant_name=merchant_before["merchant_name"],
                category=merchant_before["category"],
                email=merchant_before["email"],
                phone_number=merchant_before["phone_number"],
                city=merchant_before["city"],
                state=merchant_before["state"],
                merchant_status=merchant_before["merchant_status"]
            )

            assert event_metadata is None

            assert (
                get_event_count(conn, merchant_id)
                == event_count_before
            )

        finally:

            transaction.rollback()


def test_mixed_none_and_new_values(
    engine,
    merchant_id
):
    """Test that only changed supplied values are updated and captured."""

    with engine.connect() as conn:

        transaction = conn.begin()

        try:

            merchant_before = get_merchant(conn, merchant_id)

            event_count_before = get_event_count(
                conn,
                merchant_id
            )

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                merchant_name=None,
                category="Telecom",
                email=None,
                phone_number=None,
                city="Ibadan",
                state=None,
                merchant_status=None
            )

            assert event_metadata is not None

            merchant_after = get_merchant(conn, merchant_id)

            assert merchant_after["category"] == "Telecom"
            assert merchant_after["city"] == "Ibadan"

            unchanged_fields = [
                "merchant_name",
                "email",
                "phone_number",
                "state",
                "account_number",
                "merchant_status",
                "created_at"
            ]

            for field in unchanged_fields:

                assert (
                    merchant_after[field]
                    == merchant_before[field]
                ), f"{field} should remain unchanged"

            event_record = get_event(
                conn,
                event_metadata["event_id"]
            )

            assert event_record is not None

            assert event_record["category"] == "Telecom"
            assert event_record["city"] == "Ibadan"

            for field in unchanged_fields:

                assert (
                    event_record[field] == merchant_before[field]
                ), f"Event snapshot should preserve {field}"

            assert (
                get_event_count(conn, merchant_id)
                == event_count_before + 1
            )

        finally:

            transaction.rollback()


def test_missing_merchant_raises_value_error(engine):

    with engine.connect() as conn:

        transaction = conn.begin()

        try:

            with pytest.raises(ValueError):

                update_merchant(
                    conn=conn,
                    merchant_id=-999999,
                    category="Transport"
                )

        finally:

            transaction.rollback()


def test_merchant_update_and_event_insert_roll_back_together(
    engine,
    merchant_id
):
    """Test transaction atomicity for merchant update and event capture."""

    with engine.connect() as conn:

        merchant_before = get_merchant(conn, merchant_id)

        event_count_before = get_event_count(
            conn,
            merchant_id
        )

    event_id = None

    try:

        with engine.begin() as conn:

            event_metadata = update_merchant(
                conn=conn,
                merchant_id=merchant_id,
                category="Transport",
                city="Kano"
            )

            assert event_metadata is not None

            event_id = event_metadata["event_id"]

            merchant_during_transaction = get_merchant(
                conn,
                merchant_id
            )

            assert merchant_during_transaction["category"] == "Transport"
            assert merchant_during_transaction["city"] == "Kano"

            raise RuntimeError(
                "Intentional merchant rollback test"
            )

    except RuntimeError as error:

        assert str(error) == "Intentional merchant rollback test"

    else:

        raise AssertionError(
            "Expected the transaction to roll back"
        )

    with engine.connect() as conn:

        merchant_after_rollback = get_merchant(
            conn,
            merchant_id
        )

        event_count_after = get_event_count(
            conn,
            merchant_id
        )

        rolled_back_event = conn.execute(text("""
            SELECT event_id
            FROM dbo.MerchantChangeEvents
            WHERE event_id = :event_id
        """), {
            "event_id": event_id
        }).scalar_one_or_none()

        assert (
            dict(merchant_after_rollback)
            == dict(merchant_before)
        )

        assert event_count_after == event_count_before

        assert rolled_back_event is None
