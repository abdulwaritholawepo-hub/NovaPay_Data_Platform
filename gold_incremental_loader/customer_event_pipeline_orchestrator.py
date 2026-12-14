from transform.pending_customer_event_retrieval_component import retrieve_and_validate_customer_events
from transform.customer_event_transformer import transform_customer_events

from gold_incremental_loader.customer_event_transaction_coordinator import process_customer_event_transaction

from gold_incremental_loader.customer_event_failure_logger import (
    record_customer_event_failure,
    record_customer_event_retry,
    complete_customer_event_retry
)
def run_customer_event_pipeline(analytics_engine, production_engine):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    fully_validated_event_records, invalid_event_records, invalid_checkpoints = retrieve_and_validate_customer_events(
        analytics_engine=analytics_engine,
        production_engine=production_engine)
    valid_events_count = len(fully_validated_event_records)
    invalid_events_count = len(invalid_event_records)
    total_events_retrieved = valid_events_count + invalid_events_count
    transformed_events = transform_customer_events(
        fully_validated_event_records=fully_validated_event_records)
    blocked_customer_ids = set()
    for invalid_event in invalid_event_records:
        invalid_event_metadata = invalid_event["event_metadata"]

        blocked_customer_ids.add(invalid_event_metadata.get("customer_id"))
        
        record_customer_event_failure(
            analytics_engine=analytics_engine,
            customer_id=invalid_event_metadata.get("customer_id"),
            event_id=invalid_event_metadata.get("event_id"),
            event_sequence=invalid_event_metadata.get("event_sequence"),
            error_category=VALIDATION_ERROR,
            error_message=invalid_event.get("invalid_reason"))
    for checkpoint in invalid_checkpoints:
        blocked_customer_ids.add(checkpoint.get("customer_id"))

    