import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import text
from datetime import date, datetime
from decimal import Decimal

def retrieve_and_validate_customer_events(analytics_engine, 
                                          production_engine):
    valid_checkpoints = []
    invalid_checkpoints = []
    def retrieve_customer_incremental_checkpoints():
        with analytics_engine.begin() as analytics_conn:
            retrieved_checkpoints = analytics_conn.execute(
                text("""
                        select customer_id, last_event_sequence
                        from gold.customer_incremental_checkpoint
                        order by customer_id, last_event_sequence 
                    
                    """)).mappings().all()
            
        if retrieved_checkpoints:
            for checkpoints in retrieved_checkpoints:
                invalid_reason = None
                checkpoint_validation_dict = {}
                if not isinstance(checkpoints.get("customer_id"), int) or isinstance(
                    checkpoints.get("customer_id"), bool):
                    invalid_reason = "customer_id must be an integer and cannot be a boolean."
                if isinstance(checkpoints.get("customer_id"), int) and not isinstance(
                        checkpoints.get("customer_id"), bool):
                    if checkpoints.get("customer_id") <= 0:
                        invalid_reason = "customer_id must be a positive integer"
                    
                if not invalid_reason:
                    if not isinstance(checkpoints.get("last_event_sequence"), int) or isinstance(
                        checkpoints.get("last_event_sequence"), bool):
                        invalid_reason = "last event sequence must an integer and cannot be a boolean"
                    if isinstance(checkpoints.get("last_event_sequence"), int) and not isinstance(
                        checkpoints.get("last_event_sequence"), bool):
                        if checkpoints.get("last_event_sequence") < 0:
                            invalid_reason = "last event sequence must be equal or greater than zero"

                if invalid_reason:
                    checkpoint_validation_dict["customer_id"] = checkpoints.get(
                        "customer_id")
                    checkpoint_validation_dict["last_event_sequence"] = checkpoints.get(
                        "last_event_sequence")
                    checkpoint_validation_dict["invalid_reason"] = invalid_reason
                    invalid_checkpoints.append(checkpoint_validation_dict)
                else:
                    checkpoint_validation_dict["customer_id"] = checkpoints.get(
                        "customer_id")
                    checkpoint_validation_dict["last_event_sequence"] = checkpoints.get(
                        "last_event_sequence")
                    valid_checkpoints.append(checkpoint_validation_dict)
                

            return valid_checkpoints

        else:
            return []

    valid_checkpoints = retrieve_customer_incremental_checkpoints()
    def pending_customer_retrieval():
        
        unprocessed_event_list = []
        if valid_checkpoints:
            with production_engine.begin() as production_conn:
                for checkpoint in valid_checkpoints:
            
                
                    unprocessed_event = production_conn.execute(
                            text("""
                                    select customer_id, event_id, event_type,
                                    event_sequence, effective_at, recorded_at,
                                    first_name, last_name, gender, 
                                    date_of_birth, phone_number,email,
                                    wallet_balance,account_status,
                                    created_at, account_number
                                    from dbo.CustomerChangeEvents
                                    where customer_id = :customer_id and 
                                    event_sequence > :last_event_sequence
                                    order by customer_id, event_sequence
                                """),{"customer_id": checkpoint.get("customer_id"),
                                    "last_event_sequence": checkpoint.get(
                                        "last_event_sequence")}
                                    ).mappings().all()
                    for unprocessed in unprocessed_event:
                        unprocessed_event_list.append(unprocessed)
        if unprocessed_event_list:
            return unprocessed_event_list
        else:
            return []

    event_metadata_keys = [
        "event_id",
        "event_type",
        "event_sequence",
        "effective_at",
        "recorded_at",
        "customer_id"
    ]

    customer_snapshot_keys = [
        "customer_id",
        "first_name",
        "last_name",
        "gender",
        "date_of_birth",
        "phone_number",
        "email",
        "wallet_balance",
        "account_number",
        "account_status",
        "created_at"
    ]
    pending_customer = pending_customer_retrieval()
    batch_size = 5
    batch_len = len(pending_customer)
    start = 0
    batch_no = 0
    customer_snapshot_list = []
    event_metadata_list = []
    event_record_list = []
    if pending_customer is not None and pending_customer:
        for customers in range(start, batch_len, batch_size):
            batch_no += 1
            batch_retrieved_customers = pending_customer[customers:customers + batch_size]

            for one_batch in batch_retrieved_customers:
                event_id_batch = one_batch.get('event_id')
                customer_id_batch = one_batch.get('customer_id')
                event_sequence_batch = one_batch.get('event_sequence')
                print(
                    f"event_id {event_id_batch}, customer_id {customer_id_batch}, event_sequence {event_sequence_batch} for batch {batch_no}")
                customer_snapshot = {
                    "customer_id": one_batch.get("customer_id"),
                    "first_name": one_batch.get("first_name"),
                    "last_name": one_batch.get("last_name"),
                    "gender": one_batch.get("gender"),
                    "date_of_birth": one_batch.get("date_of_birth"),
                    "phone_number": one_batch.get("phone_number"),
                    "email": one_batch.get("email"),
                    "wallet_balance": one_batch.get("wallet_balance"),
                    "account_number": one_batch.get("account_number"),
                    "account_status": one_batch.get("account_status"),
                    "created_at": one_batch.get("created_at")
                }
                customer_snapshot_list.append(customer_snapshot)
                event_metadata = {
                    "event_id": one_batch.get("event_id"),
                    "event_type": one_batch.get("event_type"),
                    "event_sequence": one_batch.get("event_sequence"),
                    "effective_at": one_batch.get("effective_at"),
                    "recorded_at":one_batch.get("recorded_at"),
                    "customer_id": one_batch.get("customer_id")
                }
                event_metadata_list.append(event_metadata)
                event_record = {
                    "customer_snapshot": customer_snapshot,
                    "event_metadata": event_metadata
                }
                event_record_list.append(event_record)

    else:
        print("batch is empty")
    event_metadata_len = len(event_metadata_list)
    customer_snapshot_len = len(customer_snapshot_list)
    if event_metadata_len == customer_snapshot_len:
        print("equal")
    else:
        print("not equal")

    text_fields = [
        "first_name",
        "last_name",
        "gender",
        "phone_number",
        "email",
        "account_number",
        "account_status"
    ]

    event_sequence_dict = {}
    gap_ids = set()
    sequence_gap_reason_dict = {}
    
    for snapshot in event_record_list:
        customer_snapshot = snapshot.get("customer_snapshot")
        event_metadata = snapshot.get("event_metadata")
        customer_id = customer_snapshot.get("customer_id")
        event_sequence = event_metadata.get("event_sequence")
        invalid_reason = None

        checkpoint_found = False
        
        for checkpoints in valid_checkpoints:
           
            if checkpoints.get("customer_id") == customer_id:
                checkpoint_found = True

                last_event_sequence = checkpoints.get("last_event_sequence")
               
                expected_number = last_event_sequence + 1

                if customer_id not in event_sequence_dict:
                    event_sequence_dict[customer_id] = expected_number

                dict_expected_number = event_sequence_dict.get(customer_id)

                if dict_expected_number != event_sequence:
                    gap_ids.add(customer_id)
                    inner_sequence_gap_reason_dict = {}
                    invalid_reason = f"Customer event sequence gap detected. Expected sequence {dict_expected_number}, but received {event_sequence}."
                    if customer_id not in sequence_gap_reason_dict:
                        sequence_gap_reason_dict[customer_id] = inner_sequence_gap_reason_dict
                        inner_sequence_gap_reason_dict["customer_id"] = customer_id
                        inner_sequence_gap_reason_dict["invalid_reason"] = invalid_reason
                        inner_sequence_gap_reason_dict["event_sequence"] = event_sequence
                        inner_sequence_gap_reason_dict["expected_number"] = dict_expected_number
                    break
                else:
                    event_sequence_dict[customer_id] += 1


                break

        if not checkpoint_found:
            gap_ids.add(customer_id)
            inner_checkpoint_gap_reason_dict = {}
            invalid_reason = f"No incremental checkpoint found for customer_id {customer_id}."
            if customer_id not in sequence_gap_reason_dict:
                sequence_gap_reason_dict[customer_id] = inner_checkpoint_gap_reason_dict
                inner_checkpoint_gap_reason_dict["customer_id"] = customer_id
                inner_checkpoint_gap_reason_dict["invalid_reason"] = invalid_reason
                inner_checkpoint_gap_reason_dict["event_sequence"] = event_sequence
                inner_checkpoint_gap_reason_dict["expected_number"] = None
    fully_validated_event_records = []
    invalid_event_records = []
    for snapshot in event_record_list:
        is_invalid = False
        invalid_reason = None
        customer_snapshot = snapshot.get("customer_snapshot")
        event_metadata = snapshot.get("event_metadata")
        customer_id = customer_snapshot.get("customer_id")
        if customer_id != event_metadata.get("customer_id"):
            is_invalid = True
            invalid_reason = "Customer snapshot customer_id does not match event metadata customer_id."
        if is_invalid != True:
            for key in customer_snapshot_keys:
                value = customer_snapshot.get(key)

                if value is None:
                    is_invalid = True
                    invalid_reason = f"Customer snapshot field '{key}' cannot be None."
                    break

                if key in text_fields:
                    if not isinstance(value, str) or not value.strip():
                        is_invalid = True
                        invalid_reason = f"{key} value is not a string or {key} value is empty"
                        break

                elif key == "customer_id":
                    if not isinstance(value, int) or isinstance(value, bool):
                        is_invalid = True
                        invalid_reason = "customer_id must be an integer and cannot be a boolean."
                        break

                elif key == "wallet_balance":
                    if not isinstance(value, (int, float, Decimal)) or isinstance(value, bool):
                        is_invalid = True
                        invalid_reason = "wallet_balance must be numeric and cannot be a boolean."
                        break

                elif key == "date_of_birth":
                    if not isinstance(value, date):
                        is_invalid = True
                        invalid_reason = "date_of_birth must be a valid date."
                        break
                elif key == "created_at":
                    if not isinstance(value, datetime):
                        is_invalid = True
                        invalid_reason = "created_at must be a valid datetime."
                        break
        if is_invalid != True:

            for key in event_metadata_keys:
                value = event_metadata.get(key)

                if value is None:
                    is_invalid = True
                    invalid_reason = f"Event metadata field '{key}' cannot be None."
                    break
                if key == "event_id":
                    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                        is_invalid = True
                        invalid_reason = "event_id must be a positive integer and cannot be a boolean."
                        break
                elif key == "event_type":
                    if not  isinstance(value, str):
                        is_invalid = True
                        invalid_reason = "event_type must be a string."
                        break
                    value = value.lower()
                    if value !=  "customer_insert" and value != "customer_update":
                        is_invalid = True
                        invalid_reason = "event_type must be either 'customer_insert' or 'customer_update'."
                        break
                elif key == "event_sequence":
                    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                        is_invalid = True
                        invalid_reason = "event_sequence must be a positive integer and cannot be a boolean."
                        break
                elif key == "effective_at":
                    if not isinstance(value, datetime):
                        is_invalid = True
                        invalid_reason = "effective_at must be a valid datetime."
                        break
                elif key == "recorded_at":
                    if not isinstance(value, datetime):
                        is_invalid = True
                        invalid_reason = "recorded_at must be a valid datetime."
                        break
                elif key == "customer_id":
                    if not isinstance(value, int) or isinstance(value, bool):
                        is_invalid = True
                        invalid_reason = "event_metadata.customer_id must be an integer and cannot be a boolean."
                        break
                    if value <= 0:
                        is_invalid = True
                        invalid_reason = "event_metadata.customer_id must be a positive integer and cannot be a boolean."
                        break
        if not invalid_reason:
            if customer_id in gap_ids:
                invalid_reason = sequence_gap_reason_dict.get(customer_id).get("invalid_reason")

        if is_invalid or customer_snapshot.get("customer_id") in gap_ids:
            invalid_event_records.append({"customer_snapshot": customer_snapshot,
                                        "event_metadata": event_metadata,
                                        "invalid_reason": invalid_reason})

        else:
            fully_validated_event_records.append({"customer_snapshot": customer_snapshot,
                                        "event_metadata": event_metadata})

    print(f"Total event records retrived {len(event_record_list)}")
    print(f"fully validated records {len(fully_validated_event_records)}")
    print(f"invalid records {len(invalid_event_records)}")
    return (
        fully_validated_event_records,
        invalid_event_records,
        invalid_checkpoints
    )
