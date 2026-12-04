
import os
import sys

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from sqlalchemy import text

from gold_incremental_loader.customer_checkpoint_advancement import (
    advance_customer_checkpoint,
    CheckpointConflictError
)

# Use your existing Analytics database connection function.
from analytics_database.analytics_DB_connection import analytics_database_engine_connection


def test_successful_advancement(engine):
    with engine.connect() as conn:
        transaction = conn.begin()

        try:
            checkpoint = conn.execute(text("""
                SELECT TOP 1 customer_id, last_event_sequence
                FROM gold.customer_incremental_checkpoint
                ORDER BY customer_id
            """)).mappings().first()

            assert checkpoint is not None, "No checkpoint records available."

            customer_id = checkpoint["customer_id"]
            expected_sequence = checkpoint["last_event_sequence"]
            new_sequence = expected_sequence + 1

            actual = advance_customer_checkpoint(
                conn,
                customer_id,
                expected_sequence,
                new_sequence
            )

            assert actual == new_sequence

            updated_sequence = conn.execute(text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """), {"customer_id": customer_id}).scalar_one()

            assert updated_sequence == new_sequence

            print("PASS: Successful checkpoint advancement")

        finally:
            transaction.rollback()


def test_invalid_sequence_types(engine):
    invalid_values = [
        True,
        False,
        1.5,
        "1",
        None
    ]

    with engine.connect() as conn:
        for value in invalid_values:
            try:
                advance_customer_checkpoint(
                    conn, 1, value, 2
                )
            except TypeError:
                pass
            else:
                raise AssertionError(
                    f"Expected TypeError for expected_sequence={value!r}"
                )

            try:
                advance_customer_checkpoint(
                    conn, 1, 1, value
                )
            except TypeError:
                pass
            else:
                raise AssertionError(
                    f"Expected TypeError for new_sequence={value!r}"
                )

    print("PASS: Invalid sequence data types")


def test_negative_expected_sequence(engine):
    with engine.connect() as conn:
        try:
            advance_customer_checkpoint(conn, 1, -1, 0)
        except ValueError:
            pass
        else:
            raise AssertionError("Expected ValueError")

    print("PASS: Negative expected sequence rejected")


def test_invalid_sequence_progression(engine):
    invalid_progressions = [
        (0, 0),
        (0, 2),
        (1, 3),
        (2, 1),
        (5, 4)
    ]

    with engine.connect() as conn:
        for expected, new in invalid_progressions:
            try:
                advance_customer_checkpoint(
                    conn, 1, expected, new
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    f"Expected ValueError for {expected} -> {new}"
                )

    print("PASS: Invalid sequence progression rejected")


def test_missing_checkpoint(engine):
    missing_customer_id = 2147483647

    with engine.connect() as conn:
        try:
            advance_customer_checkpoint(
                conn,
                missing_customer_id,
                0,
                1
            )
        except CheckpointConflictError:
            pass
        else:
            raise AssertionError(
                "Expected CheckpointConflictError for missing checkpoint"
            )

    print("PASS: Missing checkpoint detected")


def test_stale_expected_sequence(engine):
    with engine.connect() as conn:
        transaction = conn.begin()

        try:
            checkpoint = conn.execute(text("""
                SELECT TOP 1 customer_id, last_event_sequence
                FROM gold.customer_incremental_checkpoint
                ORDER BY customer_id
            """)).mappings().first()

            assert checkpoint is not None

            customer_id = checkpoint["customer_id"]
            expected_sequence = checkpoint["last_event_sequence"]

            # First advancement succeeds.
            advance_customer_checkpoint(
                conn,
                customer_id,
                expected_sequence,
                expected_sequence + 1
            )

            # Second advancement uses the stale expected sequence.
            try:
                advance_customer_checkpoint(
                    conn,
                    customer_id,
                    expected_sequence,
                    expected_sequence + 1
                )
            except CheckpointConflictError:
                print("PASS: Stale expected sequence detected")
            else:
                raise AssertionError(
                    "Expected CheckpointConflictError for stale sequence"
                )

        finally:
            transaction.rollback()


def test_transaction_rollback(engine):
    with engine.connect() as conn:
        transaction = conn.begin()

        try:
            checkpoint = conn.execute(text("""
                SELECT TOP 1 customer_id, last_event_sequence
                FROM gold.customer_incremental_checkpoint
                ORDER BY customer_id
            """)).mappings().first()

            assert checkpoint is not None

            customer_id = checkpoint["customer_id"]
            original_sequence = checkpoint["last_event_sequence"]

            advance_customer_checkpoint(
                conn,
                customer_id,
                original_sequence,
                original_sequence + 1
            )

            transaction.rollback()

            actual_sequence = conn.execute(text("""
                SELECT last_event_sequence
                FROM gold.customer_incremental_checkpoint
                WHERE customer_id = :customer_id
            """), {"customer_id": customer_id}).scalar_one()

            assert actual_sequence == original_sequence

            print("PASS: Transaction rollback preserves checkpoint")

        except Exception:
            if transaction.is_active:
                transaction.rollback()
            raise


def test_rowcount_behaviour(engine):
    with engine.connect() as conn:
        transaction = conn.begin()

        try:
            checkpoint = conn.execute(text("""
                SELECT TOP 1 customer_id, last_event_sequence
                FROM gold.customer_incremental_checkpoint
                ORDER BY customer_id
            """)).mappings().first()

            assert checkpoint is not None

            customer_id = checkpoint["customer_id"]
            expected_sequence = checkpoint["last_event_sequence"]

            # Matching checkpoint should affect exactly one row.
            actual = advance_customer_checkpoint(
                conn,
                customer_id,
                expected_sequence,
                expected_sequence + 1
            )

            assert actual == expected_sequence + 1

            # Stale checkpoint should affect zero rows.
            try:
                advance_customer_checkpoint(
                    conn,
                    customer_id,
                    expected_sequence,
                    expected_sequence + 1
                )
            except CheckpointConflictError:
                pass
            else:
                raise AssertionError(
                    "Expected zero-row update to raise conflict"
                )

            print("PASS: SQL Server rowcount behaviour")

        finally:
            transaction.rollback()


def run_all_tests():
    engine = analytics_database_engine_connection()

    try:
        test_successful_advancement(engine)
        test_invalid_sequence_types(engine)
        test_negative_expected_sequence(engine)
        test_invalid_sequence_progression(engine)
        test_missing_checkpoint(engine)
        test_stale_expected_sequence(engine)
        test_transaction_rollback(engine)
        test_rowcount_behaviour(engine)

        print("\nALL CHECKPOINT ADVANCEMENT TESTS PASSED")

    finally:
        engine.dispose()


if __name__ == "__main__":
    run_all_tests()
