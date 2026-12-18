from transform.pending_customer_event_retrieval_component import retrieve_and_validate_customer_events
from transform.customer_event_transformer import transform_customer_events

from gold_incremental_loader.customer_event_transaction_coordinator import process_customer_event_transaction

from gold_incremental_loader.customer_event_failure_logger import (
    record_customer_event_failure,
    record_customer_event_retry,
    complete_customer_event_retry
)
from sqlalchemy.exc import IntegrityError
from gold_incremental_loader.customer_checkpoint_advancement import CheckpointConflictError
from sqlalchemy.exc import DBAPIError
from gold_incremental_loader.customer_transient_error_classifier import (
    is_transient_sql_server_error
)
import time


def _process_customer_event_attempt(analytics_engine, snapshot, expected_sequence):
    customer_event_transaction = process_customer_event_transaction(analytics_engine=analytics_engine,
                                       transformed_event=snapshot,
                                       expected_sequence=expected_sequence)
    return customer_event_transaction


MAX_PROCESSING_ATTEMPTS = 3
RETRY_DELAYS = (1,2)


def run_customer_event_pipeline(analytics_engine, production_engine):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    PROCESSING_ERROR = "PROCESSING_ERROR"
    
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
        blocked_customer_ids.add(invalid_event.get(
            "event_metadata", {}).get("customer_id"))
        record_customer_event_failure(
            analytics_engine=analytics_engine,
            customer_id=invalid_event_metadata.get("customer_id"),
            event_id=invalid_event_metadata.get("event_id"),
            event_sequence=invalid_event_metadata.get("event_sequence"),
            error_category=VALIDATION_ERROR,
            error_message=invalid_event.get("invalid_reason"))
    for checkpoint in invalid_checkpoints:
        blocked_customer_ids.add(checkpoint.get("customer_id"))
    successfully_processed_count = 0
    unchanged_events_count = 0
    failed_events_count = 0 
    retry_log_reconciliation_issues = []
    
    
    for snapshot in transformed_events:
        event_metadata = snapshot.get("event_metadata")
        customer_id = event_metadata.get("customer_id")
        if customer_id in blocked_customer_ids:
            continue
        event_id = event_metadata.get("event_id")
        event_sequence = event_metadata.get("event_sequence")
        expected_sequence = event_sequence - 1

        retry_attempt_number = None
        second_retry_attempt_number = None
        processing_succeeded = False
        retry_log_reconciliation_issues_dict = {}

        for no_attempt in range(1,MAX_PROCESSING_ATTEMPTS+1,1):

            try:

                processing_outcome = _process_customer_event_attempt(
                    analytics_engine=analytics_engine,
                    snapshot=snapshot,
                    expected_sequence=expected_sequence)
                processing_succeeded = True
                
            except CheckpointConflictError as checkpointconflicterror:
                blocked_customer_ids.add(customer_id)
                record_customer_event_failure(
                    analytics_engine=analytics_engine,
                    customer_id=customer_id,
                    event_id=event_id,
                    event_sequence=event_sequence,
                    error_category= PROCESSING_ERROR,
                    error_message= str(checkpointconflicterror)
                )
                failed_events_count += 1
                break
            except IntegrityError as integrity_error:
                blocked_customer_ids.add(customer_id)
                record_customer_event_failure(
                    analytics_engine=analytics_engine,
                    customer_id=customer_id,
                    event_id=event_id,
                    event_sequence=event_sequence,
                    error_category= PROCESSING_ERROR,
                    error_message= str(integrity_error)
                )
                failed_events_count += 1
                break

            except DBAPIError as dbapierror: 
                transient_error = is_transient_sql_server_error(dbapierror)
                
                if transient_error:
                    if no_attempt == 1:
                        try:
                            record_customer_event_failure(analytics_engine=analytics_engine,
                                                          customer_id=customer_id,
                                                          event_id=event_id,
                                                          event_sequence=event_sequence,
                                                          error_category=PROCESSING_ERROR,
                                                          error_message=str(dbapierror))
                            retry_attempt_number = record_customer_event_retry(
                                                            analytics_engine=analytics_engine,
                                                            event_id=event_id
                                                            )
                        except Exception as error:
                            retry_log_reconciliation_issues_dict["customer_id"] = customer_id
                            retry_log_reconciliation_issues_dict["event_id"] = event_id
                            retry_log_reconciliation_issues_dict["event_sequence"] = event_sequence
                            retry_log_reconciliation_issues_dict["retry_attempt_number"] = no_attempt
                            retry_log_reconciliation_issues_dict["error_message"] = str(error)
                            retry_log_reconciliation_issues.append(retry_log_reconciliation_issues_dict)
                            blocked_customer_ids.add(customer_id)
                            failed_events_count += 1
                            break
                        time.sleep(RETRY_DELAYS[0])
                    if no_attempt == 2 :
                        try:
                            
                            complete_customer_event_retry(
                                    analytics_engine=analytics_engine,event_id=event_id,
                                    attempt_number=retry_attempt_number, retry_outcome="FAILED", 
                                    error_category=PROCESSING_ERROR, error_message=str(dbapierror))
                                
                        except Exception as error:
                            retry_log_reconciliation_issues_dict["customer_id"] = customer_id
                            retry_log_reconciliation_issues_dict["event_id"] = event_id
                            retry_log_reconciliation_issues_dict["event_sequence"] = event_sequence
                            retry_log_reconciliation_issues_dict["retry_attempt_number"] = retry_attempt_number
                            retry_log_reconciliation_issues_dict["error_message"] = str(error)
                            retry_log_reconciliation_issues.append(retry_log_reconciliation_issues_dict)
                            blocked_customer_ids.add(customer_id)
                            failed_events_count += 1
                            break
                        try:
                            second_retry_attempt_number = record_customer_event_retry(
                                analytics_engine=analytics_engine,
                                event_id=event_id
                                )
                        except Exception as error:
                            retry_log_reconciliation_issues_dict["customer_id"] = customer_id
                            retry_log_reconciliation_issues_dict["event_id"] = event_id
                            retry_log_reconciliation_issues_dict["event_sequence"] = event_sequence
                            retry_log_reconciliation_issues_dict["retry_attempt_number"] = no_attempt
                            retry_log_reconciliation_issues_dict["error_message"] = str(error)
                            retry_log_reconciliation_issues.append(retry_log_reconciliation_issues_dict)
                            blocked_customer_ids.add(customer_id)
                            failed_events_count += 1
                            break
                        time.sleep(RETRY_DELAYS[1])
                    if no_attempt == MAX_PROCESSING_ATTEMPTS:
                        try:

                            complete_customer_event_retry(
                                    analytics_engine=analytics_engine,
                                    event_id=event_id,
                                    attempt_number=second_retry_attempt_number,
                                    retry_outcome="FAILED", 
                                    error_category=PROCESSING_ERROR, 
                                    error_message=str(dbapierror),
                                    final_attempt=True
                                    )
                            blocked_customer_ids.add(customer_id)
                            failed_events_count += 1
                           
                            break
                        except Exception as error:
                            retry_log_reconciliation_issues_dict["customer_id"] = customer_id
                            retry_log_reconciliation_issues_dict["event_id"] = event_id
                            retry_log_reconciliation_issues_dict["event_sequence"] = event_sequence
                            retry_log_reconciliation_issues_dict["retry_attempt_number"] = second_retry_attempt_number
                            retry_log_reconciliation_issues_dict["error_message"] = str(error)
                            retry_log_reconciliation_issues.append(retry_log_reconciliation_issues_dict)
                            blocked_customer_ids.add(customer_id)
                            failed_events_count += 1
                            break
                    

                    continue
                else:
                    blocked_customer_ids.add(customer_id)
                    record_customer_event_failure(
                        analytics_engine=analytics_engine,
                        customer_id=customer_id,
                        event_id=event_id,
                        event_sequence=event_sequence,
                        error_category= PROCESSING_ERROR,
                        error_message= str(dbapierror)
                    )
                    failed_events_count += 1
                    break

            except Exception as error:
                blocked_customer_ids.add(customer_id)
                record_customer_event_failure(
                    analytics_engine=analytics_engine,
                    customer_id=customer_id,
                    event_id=event_id,
                    event_sequence=event_sequence,
                    error_category= PROCESSING_ERROR,
                    error_message= str(error)
                )
                failed_events_count += 1
                break
            if processing_succeeded:
                try:
                    if no_attempt == 2:
                        complete_customer_event_retry(
                            analytics_engine=analytics_engine,
                            event_id=event_id,
                            attempt_number=retry_attempt_number, 
                            retry_outcome="SUCCEEDED", 
                            error_category=None, 
                            error_message=None)
                    if no_attempt == MAX_PROCESSING_ATTEMPTS:
                        complete_customer_event_retry(
                            analytics_engine=analytics_engine,
                            event_id=event_id,
                            attempt_number=second_retry_attempt_number, 
                            retry_outcome="SUCCEEDED", 
                            error_category=None, 
                            error_message=None)
                except Exception as error:
                    if no_attempt == 2:
                        retry_log_reconciliation_issues_dict["customer_id"] = customer_id
                        retry_log_reconciliation_issues_dict["event_id"] = event_id
                        retry_log_reconciliation_issues_dict["event_sequence"] = event_sequence
                        retry_log_reconciliation_issues_dict["retry_attempt_number"] = retry_attempt_number
                        retry_log_reconciliation_issues_dict["error_message"] =  str(error)
                        
                    if no_attempt == MAX_PROCESSING_ATTEMPTS:
                        retry_log_reconciliation_issues_dict["customer_id"] = customer_id
                        retry_log_reconciliation_issues_dict["event_id"] = event_id
                        retry_log_reconciliation_issues_dict["event_sequence"] = event_sequence
                        retry_log_reconciliation_issues_dict["retry_attempt_number"] = second_retry_attempt_number
                        retry_log_reconciliation_issues_dict["error_message"] =  str(error)
                        
                    retry_log_reconciliation_issues.append(retry_log_reconciliation_issues_dict)
                    break
        if processing_succeeded:
            if processing_outcome in ("INSERTED", "UPDATED", "UNCHANGED"):
                successfully_processed_count += 1

            if processing_outcome == "UNCHANGED":
                unchanged_events_count += 1