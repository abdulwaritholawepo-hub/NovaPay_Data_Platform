
import os
import sys
from unittest.mock import Mock, call

import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from gold_incremental_loader import (
    customer_event_pipeline_orchestrator as orchestrator
)


# ============================================================
# TEST HELPERS
# ============================================================

def make_event(
    customer_id=101,
    event_id=8001,
    event_sequence=1,
    event_type="INSERT",
):
    return {
        "transformed_customer": {
            "customer_id": customer_id,
            "first_name": "Test",
            "last_name": "Customer",
        },
        "event_metadata": {
            "customer_id": customer_id,
            "event_id": event_id,
            "event_sequence": event_sequence,
            "event_type": event_type,
        },
    }


def make_invalid_event(
    customer_id=101,
    event_id=8001,
    event_sequence=1,
):
    return {
        "event_metadata": {
            "customer_id": customer_id,
            "event_id": event_id,
            "event_sequence": event_sequence,
        },
        "invalid_reason": "Customer event validation failed.",
    }


def make_invalid_checkpoint(customer_id=101):
    return {
        "customer_id": customer_id,
        "last_event_sequence": -1,
        "invalid_reason": "Customer checkpoint is invalid.",
    }


def make_dbapi_error(error_code=1205):
    original_error = Exception(
        f"SQL Server error ({error_code})"
    )

    return DBAPIError(
        statement="SELECT 1",
        params=None,
        orig=original_error,
        connection_invalidated=False,
    )


def make_integrity_error():
    return IntegrityError(
        statement="INSERT INTO test_table VALUES (1)",
        params=None,
        orig=Exception("Integrity constraint violation"),
    )


def make_checkpoint_conflict():
    return orchestrator.CheckpointConflictError(
        "Customer checkpoint conflict."
    )


def assert_summary(
    result,
    valid=0,
    invalid=0,
    total=0,
    successful=0,
    unchanged=0,
    failed=0,
    retries=0,
    invalid_checkpoints=0,
    blocked=0,
    reconciliation_issues=None,
):
    if reconciliation_issues is None:
        reconciliation_issues = []

    assert result == (
        valid,
        invalid,
        total,
        successful,
        unchanged,
        failed,
        retries,
        invalid_checkpoints,
        blocked,
        reconciliation_issues,
    )


# ============================================================
# FIXTURE
# ============================================================

@pytest.fixture
def pipeline_mocks(monkeypatch):

    analytics_engine = Mock(name="analytics_engine")
    production_engine = Mock(name="production_engine")

    retrieval_mock = Mock()
    transform_mock = Mock()
    process_mock = Mock()

    failure_mock = Mock()
    retry_mock = Mock(side_effect=[1, 2])
    completion_mock = Mock()

    transient_classifier_mock = Mock(
        side_effect=lambda error: (
            isinstance(error, DBAPIError)
            and (
                "(1205)" in str(error.orig)
                or "(1222)" in str(error.orig)
            )
        )
    )

    sleep_mock = Mock()

    monkeypatch.setattr(
        orchestrator,
        "retrieve_and_validate_customer_events",
        retrieval_mock,
    )

    monkeypatch.setattr(
        orchestrator,
        "transform_customer_events",
        transform_mock,
    )

    monkeypatch.setattr(
        orchestrator,
        "process_customer_event_transaction",
        process_mock,
    )

    monkeypatch.setattr(
        orchestrator,
        "record_customer_event_failure",
        failure_mock,
    )

    monkeypatch.setattr(
        orchestrator,
        "record_customer_event_retry",
        retry_mock,
    )

    monkeypatch.setattr(
        orchestrator,
        "complete_customer_event_retry",
        completion_mock,
    )

    monkeypatch.setattr(
        orchestrator,
        "is_transient_sql_server_error",
        transient_classifier_mock,
    )

    monkeypatch.setattr(
        orchestrator.time,
        "sleep",
        sleep_mock,
    )

    def configure(
        valid_events=None,
        invalid_events=None,
        invalid_checkpoints=None,
    ):
        if valid_events is None:
            valid_events = []

        if invalid_events is None:
            invalid_events = []

        if invalid_checkpoints is None:
            invalid_checkpoints = []

        retrieval_mock.return_value = (
            valid_events,
            invalid_events,
            invalid_checkpoints,
        )

        transform_mock.return_value = valid_events

    def run():
        return orchestrator.run_customer_event_pipeline(
            analytics_engine=analytics_engine,
            production_engine=production_engine,
        )

    return {
        "analytics_engine": analytics_engine,
        "production_engine": production_engine,
        "retrieval": retrieval_mock,
        "transform": transform_mock,
        "process": process_mock,
        "failure": failure_mock,
        "retry": retry_mock,
        "completion": completion_mock,
        "transient": transient_classifier_mock,
        "sleep": sleep_mock,
        "configure": configure,
        "run": run,
    }


# ============================================================
# TEST 1: EMPTY PIPELINE
# ============================================================

def test_empty_pipeline(pipeline_mocks):

    pipeline_mocks["configure"]()

    result = pipeline_mocks["run"]()

    assert_summary(result)

    pipeline_mocks["process"].assert_not_called()
    pipeline_mocks["failure"].assert_not_called()
    pipeline_mocks["retry"].assert_not_called()


# ============================================================
# TEST 2: VALID EVENTS ARE TRANSFORMED AND PROCESSED
# ============================================================

def test_valid_events_are_transformed_and_processed(
    pipeline_mocks,
):

    events = [
        make_event(customer_id=101, event_id=8001),
        make_event(customer_id=102, event_id=8002),
    ]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        "INSERTED",
        "UPDATED",
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=2,
        total=2,
        successful=2,
    )

    pipeline_mocks["transform"].assert_called_once_with(
        fully_validated_event_records=events
    )

    assert [
        item.kwargs["transformed_event"]["event_metadata"]["customer_id"]
        for item in pipeline_mocks["process"].call_args_list
    ] == [101, 102]


# ============================================================
# TEST 3: BOTH ENGINES ARE PASSED TO RETRIEVAL
# ============================================================

def test_pipeline_passes_both_engines_to_retrieval(
    pipeline_mocks,
):

    pipeline_mocks["configure"]()

    pipeline_mocks["run"]()

    pipeline_mocks["retrieval"].assert_called_once_with(
        analytics_engine=pipeline_mocks["analytics_engine"],
        production_engine=pipeline_mocks["production_engine"],
    )


# ============================================================
# TEST 4: INVALID EVENT BLOCKS SUBSEQUENT EVENTS
# FOR THE SAME CUSTOMER
# ============================================================

def test_invalid_event_blocks_subsequent_events_for_customer(
    pipeline_mocks,
):

    valid_events = [
        make_event(
            customer_id=101,
            event_id=8002,
            event_sequence=2,
        ),
        make_event(
            customer_id=102,
            event_id=8003,
            event_sequence=1,
        ),
    ]

    invalid_events = [
        make_invalid_event(
            customer_id=101,
            event_id=8001,
            event_sequence=1,
        )
    ]

    pipeline_mocks["configure"](
        valid_events=valid_events,
        invalid_events=invalid_events,
    )

    pipeline_mocks["process"].return_value = "INSERTED"

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=2,
        invalid=1,
        total=3,
        successful=1,
        failed=1,
        blocked=1,
    )

    pipeline_mocks["failure"].assert_called_once()

    assert pipeline_mocks["failure"].call_args.kwargs[
        "customer_id"
    ] == 101

    assert pipeline_mocks["failure"].call_args.kwargs[
        "event_id"
    ] == 8001

    assert pipeline_mocks["process"].call_count == 1

    processed_customer_id = (
        pipeline_mocks["process"].call_args.kwargs[
            "transformed_event"
        ]["event_metadata"]["customer_id"]
    )

    assert processed_customer_id == 102


# ============================================================
# TEST 5: INVALID CHECKPOINT IS RECORDED FOR RECONCILIATION
# AND BLOCKS CUSTOMER
# ============================================================

def test_invalid_checkpoint_is_recorded_for_reconciliation(
    pipeline_mocks,
):

    valid_events = [
        make_event(customer_id=101),
        make_event(
            customer_id=102,
            event_id=8002,
        ),
    ]

    invalid_checkpoint = make_invalid_checkpoint(customer_id=101)

    invalid_checkpoints = [invalid_checkpoint]

    pipeline_mocks["configure"](
        valid_events=valid_events,
        invalid_checkpoints=invalid_checkpoints,
    )

    pipeline_mocks["process"].return_value = "INSERTED"

    result = pipeline_mocks["run"]()

    expected_issue = {
        "customer_id": 101,
        "last_event_sequence": -1,
        "error_message": "Customer checkpoint is invalid.",
        "reconciliation_stage": "CHECKPOINT_VALIDATION",
    }

    assert_summary(
        result,
        valid=2,
        total=2,
        successful=1,
        failed=0,
        invalid_checkpoints=1,
        blocked=1,
        reconciliation_issues=[expected_issue],
    )

    # The invalid checkpoint customer must not be processed.
    assert pipeline_mocks["process"].call_count == 1

    processed_customer_id = (
        pipeline_mocks["process"].call_args.kwargs[
            "transformed_event"
        ]["event_metadata"]["customer_id"]
    )

    assert processed_customer_id == 102

    # Checkpoint validation is not event failure logging.
    pipeline_mocks["failure"].assert_not_called()


# ============================================================
# TEST 6: SUCCESSFUL PROCESSING DOES NOT REGISTER FAILURE
# ============================================================

def test_successful_processing_does_not_register_failure(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].return_value = "INSERTED"

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        successful=1,
    )

    pipeline_mocks["failure"].assert_not_called()
    pipeline_mocks["retry"].assert_not_called()
    pipeline_mocks["completion"].assert_not_called()


# ============================================================
# TEST 7: UNCHANGED EVENT IS PROCESSED WITHOUT RETRY
# ============================================================

def test_unchanged_event_is_processed_without_retry(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].return_value = "UNCHANGED"

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        successful=1,
        unchanged=1,
    )

    pipeline_mocks["failure"].assert_not_called()
    pipeline_mocks["retry"].assert_not_called()


# ============================================================
# TEST 8: PROCESSING FAILURE DOES NOT STOP OTHER CUSTOMERS
# ============================================================

def test_processing_failure_does_not_stop_other_customers(
    pipeline_mocks,
):

    events = [
        make_event(customer_id=101, event_id=8001),
        make_event(customer_id=102, event_id=8002),
    ]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        Exception("Processing failed."),
        "INSERTED",
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=2,
        total=2,
        successful=1,
        failed=1,
        blocked=1,
    )

    assert pipeline_mocks["process"].call_count == 2

    pipeline_mocks["failure"].assert_called_once()

    assert pipeline_mocks["failure"].call_args.kwargs[
        "customer_id"
    ] == 101


# ============================================================
# TEST 9: CHECKPOINT CONFLICT RECORDS FAILURE
# ============================================================

def test_checkpoint_conflict_records_failure_and_blocks_customer(
    pipeline_mocks,
):

    events = [
        make_event(customer_id=101),
        make_event(customer_id=102, event_id=8002),
    ]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        make_checkpoint_conflict(),
        "INSERTED",
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=2,
        total=2,
        successful=1,
        failed=1,
        blocked=1,
    )

    pipeline_mocks["failure"].assert_called_once()

    assert pipeline_mocks["failure"].call_args.kwargs[
        "error_category"
    ] == "PROCESSING_ERROR"


# ============================================================
# TEST 10: INTEGRITY ERROR DOES NOT TRIGGER RETRY
# ============================================================

def test_integrity_error_records_failure_without_retry(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = make_integrity_error()

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        failed=1,
        blocked=1,
    )

    pipeline_mocks["failure"].assert_called_once()
    pipeline_mocks["retry"].assert_not_called()


# ============================================================
# TEST 11: NON-TRANSIENT DBAPI ERROR DOES NOT TRIGGER RETRY
# ============================================================

def test_non_transient_dbapi_error_records_failure_without_retry(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = make_dbapi_error(
        error_code=2627
    )

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        failed=1,
        blocked=1,
    )

    pipeline_mocks["failure"].assert_called_once()
    pipeline_mocks["retry"].assert_not_called()
    pipeline_mocks["sleep"].assert_not_called()


# ============================================================
# TEST 12: TRANSIENT ERROR FOLLOWED BY SUCCESS ON ATTEMPT 2
# ============================================================

def test_transient_error_then_success_on_second_attempt(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        make_dbapi_error(1205),
        "INSERTED",
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        successful=1,
        retries=1,
    )

    pipeline_mocks["failure"].assert_called_once()
    pipeline_mocks["retry"].assert_called_once()

    pipeline_mocks["completion"].assert_called_once_with(
        analytics_engine=pipeline_mocks["analytics_engine"],
        event_id=8001,
        attempt_number=1,
        retry_outcome="SUCCEEDED",
        error_category=None,
        error_message=None,
    )

    pipeline_mocks["sleep"].assert_called_once_with(1)


# ============================================================
# TEST 13: TRANSIENT ERRORS FOLLOWED BY SUCCESS ON ATTEMPT 3
# ============================================================

def test_transient_errors_then_success_on_third_attempt(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        make_dbapi_error(1205),
        make_dbapi_error(1222),
        "INSERTED",
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        successful=1,
        retries=2,
    )

    assert pipeline_mocks["process"].call_count == 3
    assert pipeline_mocks["retry"].call_count == 2
    assert pipeline_mocks["completion"].call_count == 2

    assert pipeline_mocks["completion"].call_args_list == [
        call(
            analytics_engine=pipeline_mocks["analytics_engine"],
            event_id=8001,
            attempt_number=1,
            retry_outcome="FAILED",
            error_category="PROCESSING_ERROR",
            error_message=str(make_dbapi_error(1222)),
        ),
        call(
            analytics_engine=pipeline_mocks["analytics_engine"],
            event_id=8001,
            attempt_number=2,
            retry_outcome="SUCCEEDED",
            error_category=None,
            error_message=None,
        ),
    ]

    assert pipeline_mocks["sleep"].call_args_list == [
        call(1),
        call(2),
    ]


# ============================================================
# TEST 14: TRANSIENT ERRORS EXHAUST ALL PROCESSING ATTEMPTS
# ============================================================

def test_transient_errors_exhaust_all_processing_attempts(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        make_dbapi_error(1205),
        make_dbapi_error(1222),
        make_dbapi_error(1205),
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        failed=1,
        retries=2,
        blocked=1,
    )

    assert pipeline_mocks["process"].call_count == 3
    assert pipeline_mocks["retry"].call_count == 2

    assert pipeline_mocks["completion"].call_count == 2

    final_completion_call = (
        pipeline_mocks["completion"].call_args_list[-1]
    )

    assert final_completion_call.kwargs[
        "attempt_number"
    ] == 2

    assert final_completion_call.kwargs[
        "retry_outcome"
    ] == "FAILED"

    assert final_completion_call.kwargs[
        "final_attempt"
    ] is True

    assert pipeline_mocks["sleep"].call_args_list == [
        call(1),
        call(2),
    ]


# ============================================================
# TEST 15: RETRY COMPLETION FAILURE IS CAPTURED
# ============================================================

def test_retry_completion_failure_is_captured(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        make_dbapi_error(1205),
        "INSERTED",
    ]

    pipeline_mocks["completion"].side_effect = Exception(
        "Retry completion failed."
    )

    result = pipeline_mocks["run"]()

    expected_issue = {
        "customer_id": 101,
        "event_id": 8001,
        "event_sequence": 1,
        "retry_attempt_number": 1,
        "error_message": "Retry completion failed.",
        "reconciliation_stage": "RETRY_COMPLETION",
    }

    assert_summary(
        result,
        valid=1,
        total=1,
        successful=1,
        retries=1,
        reconciliation_issues=[expected_issue],
    )


# ============================================================
# TEST 16: RETRY REGISTRATION FAILURE BLOCKS CUSTOMER
# ============================================================

def test_retry_registration_failure_blocks_customer(
    pipeline_mocks,
):

    events = [
        make_event(customer_id=101),
        make_event(customer_id=102, event_id=8002),
    ]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        make_dbapi_error(1205),
        "INSERTED",
    ]

    pipeline_mocks["retry"].side_effect = Exception(
        "Retry registration failed."
    )

    result = pipeline_mocks["run"]()

    expected_issue = {
        "customer_id": 101,
        "event_id": 8001,
        "event_sequence": 1,
        "retry_attempt_number": 1,
        "error_message": "Retry registration failed.",
    }

    assert_summary(
        result,
        valid=2,
        total=2,
        successful=1,
        failed=1,
        retries=0,
        blocked=1,
        reconciliation_issues=[expected_issue],
    )

    assert pipeline_mocks["process"].call_count == 2


# ============================================================
# TEST 17: GENERIC EXCEPTION IS LOGGED WITH ORIGINAL ERROR
# ============================================================

def test_generic_exception_is_logged_with_original_error(
    pipeline_mocks,
):

    events = [make_event()]

    pipeline_mocks["configure"](valid_events=events)

    original_error = Exception("Unexpected processing error.")

    pipeline_mocks["process"].side_effect = original_error

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=1,
        total=1,
        failed=1,
        blocked=1,
    )

    pipeline_mocks["failure"].assert_called_once()

    assert pipeline_mocks["failure"].call_args.kwargs[
        "error_message"
    ] == str(original_error)


# ============================================================
# TEST 18: FAILURE LOGGER ERROR DOES NOT STOP OTHER CUSTOMERS
# ============================================================

def test_failure_logger_error_does_not_stop_other_customers(
    pipeline_mocks,
):

    events = [
        make_event(customer_id=101),
        make_event(customer_id=102, event_id=8002),
    ]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        Exception("Processing failed."),
        "INSERTED",
    ]

    pipeline_mocks["failure"].side_effect = Exception(
        "Failure logger unavailable."
    )

    result = pipeline_mocks["run"]()

    expected_issue = {
        "customer_id": 101,
        "event_id": 8001,
        "event_sequence": 1,
        "retry_attempt_number": 1,
        "error_message": "Processing failed.",
        "logging_error": "Failure logger unavailable.",
    }

    assert_summary(
        result,
        valid=2,
        total=2,
        successful=1,
        failed=1,
        blocked=1,
        reconciliation_issues=[expected_issue],
    )

    assert pipeline_mocks["process"].call_count == 2


# ============================================================
# TEST 19: EVENTS ARE PROCESSED IN ORDER WITH CORRECT SEQUENCES
# ============================================================

def test_events_are_processed_in_order_with_correct_expected_sequences(
    pipeline_mocks,
):

    events = [
        make_event(
            customer_id=101,
            event_id=8001,
            event_sequence=1,
        ),
        make_event(
            customer_id=101,
            event_id=8002,
            event_sequence=2,
        ),
        make_event(
            customer_id=101,
            event_id=8003,
            event_sequence=3,
        ),
    ]

    pipeline_mocks["configure"](valid_events=events)

    pipeline_mocks["process"].side_effect = [
        "INSERTED",
        "UPDATED",
        "UPDATED",
    ]

    result = pipeline_mocks["run"]()

    assert_summary(
        result,
        valid=3,
        total=3,
        successful=3,
    )

    assert pipeline_mocks["process"].call_count == 3

    processed_events = (
        pipeline_mocks["process"].call_args_list
    )

    assert [
        item.kwargs["transformed_event"]["event_metadata"][
            "event_sequence"
        ]
        for item in processed_events
    ] == [1, 2, 3]

    assert [
        item.kwargs["expected_sequence"]
        for item in processed_events
    ] == [0, 1, 2]


# ============================================================
# TEST 20: RETRY CONFIGURATION ALLOWS THREE ATTEMPTS
# ============================================================

def test_retry_configuration_is_three_attempts():

    assert orchestrator.MAX_PROCESSING_ATTEMPTS == 3


# ============================================================
# TEST 21: RETRY DELAYS ARE ONE AND TWO SECONDS
# ============================================================

def test_retry_delays_are_one_and_two_seconds():

    assert orchestrator.RETRY_DELAYS == (1, 2)
