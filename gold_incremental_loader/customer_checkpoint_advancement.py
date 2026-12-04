from sqlalchemy import text
class CheckpointConflictError(Exception):
    """Raised when a checkpoint conflict occurs."""
    pass


def advance_customer_checkpoint(conn, customer_id, expected_sequence,
                                new_sequence):
    if isinstance(expected_sequence, bool) or isinstance(new_sequence, bool):
        raise TypeError("invalid data type")
    elif not isinstance(expected_sequence, int) or not isinstance(new_sequence, int):
        raise TypeError("invalid data type")
    elif expected_sequence < 0:
        raise ValueError("invalid value")
    elif new_sequence != expected_sequence + 1:
        raise ValueError("invalid value")
    update_last_event_sequence = text("""
        UPDATE gold.customer_incremental_checkpoint
        SET last_event_sequence = :new_sequence,
            updated_at = SYSUTCDATETIME()
        WHERE customer_id = :customer_id
        AND last_event_sequence = :expected_sequence;
    
    """)
    
    count_affected_rows = conn.execute(update_last_event_sequence,
                 {"customer_id": customer_id,
                  "expected_sequence":expected_sequence,
                  "new_sequence": new_sequence}).rowcount
    if count_affected_rows == 0:
        raise CheckpointConflictError(
            "Checkpoint conflict: no row was updated. "
            "The customer's checkpoint may have changed."
        )
    elif count_affected_rows > 1:
        raise CheckpointConflictError(
            "Checkpoint integrity error: more than one row was updated "
            "for a single customer."
        )
    elif count_affected_rows == 1:
        return new_sequence
    else:
        raise RuntimeError("unexpected error")