from transform.merchant_event_retrieval_component import (
    retrieve_and_validate_merchant_events
)
from datetime import datetime
import pytest


# =========================================================
# MOCK DATABASE RESULT
# =========================================================

class MockResult:

    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def scalars(self):
        return self


# =========================================================
# MOCK DATABASE CONNECTION
# =========================================================

class MockConnection:

    def __init__(self, engine):
        self.engine = engine

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, parameters=None):

        query_text = str(query).lower()

        # Analytics incremental checkpoints
        if "gold.merchant_incremental_checkpoint" in query_text:
            return MockResult(self.engine.checkpoints)

        # Production merchant IDs with event history
        if (
            "select distinct merchant_id" in query_text
            and "dbo.merchantchangeevents" in query_text
        ):

            merchant_ids = sorted({
                event["merchant_id"]
                for event in self.engine.events
            })

            return MockResult(merchant_ids)

        # Pending Production merchant events
        if "dbo.merchantchangeevents" in query_text:

            merchant_id = parameters["merchant_id"]
            last_event_sequence = parameters[
                "last_event_sequence"
            ]

            matching_events = []

            for event in self.engine.events:

                if event["merchant_id"] != merchant_id:
                    continue

                event_sequence = event["event_sequence"]

                # A SQL BIGINT is represented by a Python int.
                # bool is deliberately allowed through here because
                # bool is an int subclass in Python. The component
                # must reject it explicitly during validation.
                if not isinstance(event_sequence, int):
                    continue

                if event_sequence > last_event_sequence:
                    matching_events.append(event.copy())

            matching_events.sort(
                key=lambda event: (
                    event["merchant_id"],
                    event["event_sequence"]
                )
            )

            return MockResult(matching_events)

        raise AssertionError(
            f"Unexpected SQL query: {query_text}"
        )


# =========================================================
# MOCK DATABASE ENGINE
# =========================================================

class MockEngine:

    def __init__(self, checkpoints=None, events=None):

        self.checkpoints = (
            checkpoints if checkpoints is not None else []
        )

        self.events = (
            events if events is not None else []
        )

    def begin(self):
        return MockConnection(self)


# =========================================================
# TEST DATA FACTORIES
# =========================================================

def valid_checkpoint(
    merchant_id=1,
    last_event_sequence=0
):

    return {
        "merchant_id": merchant_id,
        "last_event_sequence": last_event_sequence
    }


def valid_merchant_event(
    merchant_id=1,
    event_id=101,
    event_sequence=1,
    event_type="merchant_insert"
):

    timestamp = datetime(2026, 12, 30, 10, 0, 0)

    return {
        "merchant_id": merchant_id,
        "event_id": event_id,
        "event_type": event_type,
        "event_sequence": event_sequence,
        "effective_at": timestamp,
        "recorded_at": timestamp,
        "merchant_name": "NovaPay Merchant",
        "category": "Retail",
        "email": "merchant@example.com",
        "phone_number": "08012345678",
        "city": "Lagos",
        "state": "Lagos",
        "account_number": "1234567890",
        "merchant_status": "active",
        "created_at": timestamp
    }


def run_retrieval(checkpoints=None, events=None):

    analytics_engine = MockEngine(
        checkpoints=checkpoints
    )

    production_engine = MockEngine(
        events=events
    )

    return retrieve_and_validate_merchant_events(
        analytics_engine,
        production_engine
    )


# =========================================================
# 1. EMPTY BATCH
# =========================================================

def test_empty_batch_returns_empty_collections():

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval()
    )

    assert valid_events == []
    assert invalid_events == []
    assert invalid_checkpoints == []


# =========================================================
# 2. VALID MERCHANT EVENT
# =========================================================

def test_valid_merchant_event_is_retrieved():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert len(valid_events) == 1
    assert invalid_events == []
    assert invalid_checkpoints == []

    retrieved_event = valid_events[0]

    assert (
        retrieved_event["merchant_snapshot"]["merchant_id"]
        == 1
    )

    assert (
        retrieved_event["event_metadata"]["event_id"]
        == 101
    )

    assert (
        retrieved_event["event_metadata"]["event_sequence"]
        == 1
    )

    assert (
        retrieved_event["event_metadata"]["event_type"]
        == "merchant_insert"
    )


# =========================================================
# 3. EVENTS ALREADY COVERED BY CHECKPOINT
# =========================================================

def test_events_at_or_before_checkpoint_are_not_retrieved():

    checkpoint = valid_checkpoint(
        merchant_id=1,
        last_event_sequence=2
    )

    events = [
        valid_merchant_event(
            merchant_id=1,
            event_id=101,
            event_sequence=1
        ),
        valid_merchant_event(
            merchant_id=1,
            event_id=102,
            event_sequence=2
        )
    ]

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=events
        )
    )

    assert valid_events == []
    assert invalid_events == []
    assert invalid_checkpoints == []


# =========================================================
# 4. MULTIPLE EVENTS IN SEQUENCE ORDER
# =========================================================

def test_multiple_events_are_retrieved_in_sequence_order():

    checkpoint = valid_checkpoint()

    events = [
        valid_merchant_event(
            event_id=103,
            event_sequence=3,
            event_type="merchant_update"
        ),
        valid_merchant_event(
            event_id=101,
            event_sequence=1
        ),
        valid_merchant_event(
            event_id=102,
            event_sequence=2,
            event_type="merchant_update"
        )
    ]

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=events
        )
    )

    assert len(valid_events) == 3
    assert invalid_events == []
    assert invalid_checkpoints == []

    retrieved_sequences = [
        record["event_metadata"]["event_sequence"]
        for record in valid_events
    ]

    assert retrieved_sequences == [1, 2, 3]


# =========================================================
# 5. NULLABLE SNAPSHOT FIELDS ARE PRESERVED
# =========================================================

def test_nullable_snapshot_fields_are_preserved_as_none():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    nullable_fields = [
        "merchant_name",
        "category",
        "email",
        "phone_number",
        "city",
        "state",
        "merchant_status",
        "created_at"
    ]

    for field in nullable_fields:
        event[field] = None

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert len(valid_events) == 1
    assert invalid_events == []
    assert invalid_checkpoints == []

    snapshot = valid_events[0]["merchant_snapshot"]

    for field in nullable_fields:
        assert snapshot[field] is None


# =========================================================
# 6. INVALID CHECKPOINT MERCHANT ID
# =========================================================

@pytest.mark.parametrize(
    "merchant_id",
    [
        0,
        -1,
        "1",
        True,
        None
    ]
)
def test_invalid_checkpoint_merchant_id_is_reported(
    merchant_id
):

    checkpoint = valid_checkpoint(
        merchant_id=merchant_id
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint]
        )
    )

    assert valid_events == []
    assert invalid_events == []
    assert len(invalid_checkpoints) == 1

    assert (
        invalid_checkpoints[0]["merchant_id"]
        == merchant_id
    )

    assert (
        "merchant_id"
        in invalid_checkpoints[0]["invalid_reason"]
    )


# =========================================================
# 7. INVALID CHECKPOINT EVENT SEQUENCE
# =========================================================

@pytest.mark.parametrize(
    "last_event_sequence",
    [
        -1,
        "0",
        True,
        None
    ]
)
def test_invalid_checkpoint_sequence_is_reported(
    last_event_sequence
):

    checkpoint = valid_checkpoint(
        last_event_sequence=last_event_sequence
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint]
        )
    )

    assert valid_events == []
    assert invalid_events == []
    assert len(invalid_checkpoints) == 1

    assert (
        invalid_checkpoints[0]["last_event_sequence"]
        == last_event_sequence
    )

    assert (
        "last_event_sequence"
        in invalid_checkpoints[0]["invalid_reason"]
    )


# =========================================================
# 8. MERCHANT WITH EVENTS BUT NO CHECKPOINT
# =========================================================

def test_merchant_with_events_but_no_checkpoint_is_reported():

    event = valid_merchant_event(
        merchant_id=5,
        event_sequence=1
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[],
            events=[event]
        )
    )

    assert valid_events == []
    assert invalid_events == []
    assert len(invalid_checkpoints) == 1

    assert invalid_checkpoints[0]["merchant_id"] == 5

    assert (
        invalid_checkpoints[0]["last_event_sequence"]
        is None
    )

    assert (
        "No valid incremental checkpoint found"
        in invalid_checkpoints[0]["invalid_reason"]
    )


# =========================================================
# 9. SEQUENCE GAP INVALIDATES ALL EVENTS FOR THAT MERCHANT
# =========================================================

def test_sequence_gap_invalidates_all_events_for_merchant():

    checkpoint = valid_checkpoint(
        merchant_id=1,
        last_event_sequence=0
    )

    events = [
        valid_merchant_event(
            event_id=101,
            event_sequence=1
        ),
        valid_merchant_event(
            event_id=103,
            event_sequence=3,
            event_type="merchant_update"
        )
    ]

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=events
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 2
    assert invalid_checkpoints == []

    for record in invalid_events:
        assert (
            "Merchant event sequence gap detected"
            in record["invalid_reason"]
        )

    assert (
        "Expected sequence 2, but received 3."
        in invalid_events[0]["invalid_reason"]
    )


# =========================================================
# 10. INVALID ACCOUNT NUMBER
# =========================================================

@pytest.mark.parametrize(
    "account_number",
    [
        None,
        "",
        "   ",
        1234567890
    ]
)
def test_invalid_account_number_invalidates_event(
    account_number
):

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    event["account_number"] = account_number

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    if account_number is None:
        expected_reason = (
            "Merchant snapshot field 'account_number' "
            "cannot be None."
        )
    else:
        expected_reason = (
            "account_number must be a non-empty string."
        )

    assert (
        invalid_events[0]["invalid_reason"]
        == expected_reason
    )


# =========================================================
# 11. MERCHANT EVENT WITHOUT A MATCHING CHECKPOINT
# =========================================================

def test_event_for_merchant_without_checkpoint_is_reported():

    checkpoint = valid_checkpoint(
        merchant_id=1
    )

    event = valid_merchant_event(
        merchant_id=0
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert invalid_events == []
    assert len(invalid_checkpoints) == 1

    assert invalid_checkpoints[0]["merchant_id"] == 0

    assert (
        "No valid incremental checkpoint found"
        in invalid_checkpoints[0]["invalid_reason"]
    )


# =========================================================
# 12. INVALID EVENT TYPE
# =========================================================

def test_invalid_event_type_is_rejected():

    checkpoint = valid_checkpoint()

    event = valid_merchant_event(
        event_type="merchant_delete"
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    assert (
        invalid_events[0]["invalid_reason"]
        == (
            "event_type must be either "
            "'merchant_insert' or 'merchant_update'."
        )
    )


# =========================================================
# 13. INVALID EVENT ID
# =========================================================

@pytest.mark.parametrize(
    "event_id",
    [
        0,
        -1,
        "101",
        True,
        None
    ]
)
def test_invalid_event_id_is_rejected(event_id):

    checkpoint = valid_checkpoint()

    event = valid_merchant_event(
        event_id=event_id
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    if event_id is None:
        expected_reason = (
            "Event metadata field 'event_id' cannot be None."
        )
    else:
        expected_reason = (
            "event_id must be a positive integer "
            "and cannot be a boolean."
        )

    assert (
        invalid_events[0]["invalid_reason"]
        == expected_reason
    )


# =========================================================
# 14. BOOLEAN EVENT SEQUENCE IS REJECTED
# =========================================================

def test_boolean_event_sequence_is_rejected():

    checkpoint = valid_checkpoint()

    event = valid_merchant_event(
        event_sequence=True
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    assert (
        invalid_events[0]["invalid_reason"]
        == (
            "event_sequence must be a positive integer "
            "and cannot be a boolean."
        )
    )


# =========================================================
# 15. INVALID SNAPSHOT TEXT FIELD
# =========================================================

def test_invalid_snapshot_text_field_is_rejected():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    event["merchant_name"] = 12345

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    assert (
        invalid_events[0]["invalid_reason"]
        == "merchant_name must be a string when provided."
    )


# =========================================================
# 16. INVALID EFFECTIVE TIMESTAMP
# =========================================================

def test_invalid_effective_at_is_rejected():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    event["effective_at"] = "2026-12-30"

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    assert (
        invalid_events[0]["invalid_reason"]
        == "effective_at must be a valid datetime."
    )


# =========================================================
# 17. INVALID RECORDED TIMESTAMP
# =========================================================

def test_invalid_recorded_at_is_rejected():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    event["recorded_at"] = "invalid timestamp"

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    assert (
        invalid_events[0]["invalid_reason"]
        == "recorded_at must be a valid datetime."
    )


# =========================================================
# 18. DIFFERENT MERCHANTS ARE VALIDATED INDEPENDENTLY
# =========================================================

def test_invalid_event_for_one_merchant_does_not_affect_another():

    checkpoints = [
        valid_checkpoint(merchant_id=1),
        valid_checkpoint(merchant_id=2)
    ]

    merchant_one_event = valid_merchant_event(
        merchant_id=1,
        event_id=101,
        event_sequence=1
    )

    merchant_two_event = valid_merchant_event(
        merchant_id=2,
        event_id=201,
        event_sequence=1
    )

    merchant_two_event["event_type"] = "invalid_event"

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=checkpoints,
            events=[
                merchant_one_event,
                merchant_two_event
            ]
        )
    )

    assert len(valid_events) == 1
    assert len(invalid_events) == 1
    assert invalid_checkpoints == []

    assert (
        valid_events[0]["merchant_snapshot"]["merchant_id"]
        == 1
    )

    assert (
        invalid_events[0]["merchant_snapshot"]["merchant_id"]
        == 2
    )


# =========================================================
# 19. MERCHANT UPDATE EVENT IS ACCEPTED
# =========================================================

def test_merchant_update_event_is_valid():

    checkpoint = valid_checkpoint(
        merchant_id=1,
        last_event_sequence=1
    )

    event = valid_merchant_event(
        merchant_id=1,
        event_id=102,
        event_sequence=2,
        event_type="merchant_update"
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert len(valid_events) == 1
    assert invalid_events == []
    assert invalid_checkpoints == []

    assert (
        valid_events[0]["event_metadata"]["event_type"]
        == "merchant_update"
    )


# =========================================================
# 20. CHECKPOINT WITHOUT PENDING EVENTS
# =========================================================

def test_checkpoint_without_pending_events_returns_empty_batch():

    checkpoint = valid_checkpoint(
        merchant_id=1,
        last_event_sequence=5
    )

    event = valid_merchant_event(
        merchant_id=1,
        event_sequence=5
    )

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert valid_events == []
    assert invalid_events == []
    assert invalid_checkpoints == []


# =========================================================
# 21. SOURCE SNAPSHOT VALUES ARE PRESERVED
# =========================================================

def test_event_snapshot_preserves_source_values():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    event["category"] = None

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=[checkpoint],
            events=[event]
        )
    )

    assert len(valid_events) == 1
    assert invalid_events == []
    assert invalid_checkpoints == []

    snapshot = valid_events[0]["merchant_snapshot"]

    assert snapshot["account_number"] == "1234567890"
    assert snapshot["category"] is None
    assert snapshot["merchant_id"] == 1


# =========================================================
# 22. RETURN STRUCTURE
# =========================================================

def test_function_returns_three_collections():

    checkpoint = valid_checkpoint()
    event = valid_merchant_event()

    result = run_retrieval(
        checkpoints=[checkpoint],
        events=[event]
    )

    assert isinstance(result, tuple)
    assert len(result) == 3

    valid_events, invalid_events, invalid_checkpoints = result

    assert isinstance(valid_events, list)
    assert isinstance(invalid_events, list)
    assert isinstance(invalid_checkpoints, list)


# =========================================================
# 23. MULTIPLE MERCHANTS WITH VALID EVENTS
# =========================================================

def test_multiple_merchants_with_valid_events():

    checkpoints = [
        valid_checkpoint(merchant_id=1),
        valid_checkpoint(merchant_id=2),
        valid_checkpoint(merchant_id=3)
    ]

    events = [
        valid_merchant_event(
            merchant_id=1,
            event_id=101,
            event_sequence=1
        ),
        valid_merchant_event(
            merchant_id=2,
            event_id=201,
            event_sequence=1
        ),
        valid_merchant_event(
            merchant_id=3,
            event_id=301,
            event_sequence=1
        )
    ]

    valid_events, invalid_events, invalid_checkpoints = (
        run_retrieval(
            checkpoints=checkpoints,
            events=events
        )
    )

    assert len(valid_events) == 3
    assert invalid_events == []
    assert invalid_checkpoints == []

    retrieved_merchant_ids = [
        record["merchant_snapshot"]["merchant_id"]
        for record in valid_events
    ]

    assert retrieved_merchant_ids == [1, 2, 3]


# =========================================================
# 24. MULTIPLE EVENTS FOR DIFFERENT MERCHANTS
# =========================================================

def test_multiple_events_for_different_merchants():

    checkpoints = [
        valid_checkpoint(merchant_id=1),
        valid_checkpoint(merchant_id=2)
    ]
