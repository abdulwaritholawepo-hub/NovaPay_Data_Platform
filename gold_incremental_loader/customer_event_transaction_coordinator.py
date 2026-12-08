from datetime import datetime
from sqlalchemy import text
from gold_incremental_loader.customer_checkpoint_advancement import CheckpointConflictError
from gold_incremental_loader.customer_scd2_processor import apply_customer_scd2_change
from gold_incremental_loader.customer_checkpoint_advancement import advance_customer_checkpoint
def process_customer_event_transaction(
    analytics_engine,
    transformed_event,
    expected_sequence
):
    if not analytics_engine:
        raise ValueError
    if not isinstance(transformed_event, dict):
        raise TypeError
    
    if "transformed_customer" not in transformed_event or "event_metadata" not in transformed_event:
        raise ValueError
    
    transformed_customer = transformed_event["transformed_customer"]
    event_metadata = transformed_event["event_metadata"]
    
    if not isinstance( transformed_customer, dict) or not isinstance(event_metadata, dict):
        raise TypeError

    if "event_sequence" not in event_metadata:
        raise ValueError
    event_sequence = event_metadata["event_sequence"]

    if "customer_id" not in event_metadata:
        raise ValueError
    customer_id = event_metadata["customer_id"]
    
    if isinstance(customer_id, bool):
        raise TypeError
    if not isinstance(customer_id, int):
        raise TypeError
    if customer_id <= 0:
        raise ValueError
    

    if isinstance(event_sequence, bool):
        raise TypeError
    if not isinstance(event_sequence, int):
        raise TypeError
    if event_sequence <= 0:
        raise ValueError
     

    if isinstance(expected_sequence, bool):
        raise TypeError
    if not isinstance(expected_sequence, int):
        raise TypeError
    if expected_sequence < 0:
        raise ValueError
    if event_sequence != expected_sequence + 1:
        raise ValueError 

    if "event_type" not in event_metadata:
        raise ValueError("event_metadata must contain event_type.")


    event_type = event_metadata["event_type"]

    if not isinstance(event_type, str):
        raise TypeError("event_type must be a string.")

    if event_type not in ("customer_insert", "customer_update"):
        raise ValueError(
            "event_type must be either 'customer_insert' or 'customer_update'."
        )


    if "effective_at" not in event_metadata:
        raise ValueError("event_metadata must contain effective_at.")

    effective_at = event_metadata["effective_at"]

    if not isinstance(effective_at, datetime):
        raise TypeError("effective_at must be a datetime object.")

    if "customer_id" not in transformed_customer:
        raise ValueError
    customer_id_transformed_customer = transformed_customer["customer_id"]
    if isinstance(customer_id_transformed_customer, bool):
        raise TypeError
    if not isinstance(customer_id_transformed_customer, int):
        raise TypeError
    if customer_id_transformed_customer <= 0:
        raise ValueError

    if customer_id_transformed_customer != customer_id:
        raise ValueError
    

    
    with analytics_engine.begin() as conn:      
        
        last_event_sequence = conn.execute(text("""
            select last_event_sequence
            from gold.customer_incremental_checkpoint with (UPDLOCK,HOLDLOCK)
            where customer_id = :customer_id
        """), {"customer_id": customer_id}).scalar_one_or_none()
        if last_event_sequence is None:
            raise ValueError(
                f"Checkpoint record not found for customer_id {customer_id}."
            )
        else:
            if last_event_sequence != expected_sequence:
                raise CheckpointConflictError(
                    f"Checkpoint conflict for customer_id {customer_id}: "
                    f"expected sequence {expected_sequence}, "
                    f"but found {last_event_sequence}."
                )

        scd2_result = apply_customer_scd2_change(
            conn=conn,
            transformed_customer=transformed_customer,
            effective_at=effective_at,
            event_type=event_type)
        advance_customer_checkpoint(conn=conn,
                                    customer_id=customer_id,
                                    expected_sequence=expected_sequence,
                                    new_sequence=event_sequence)
    return scd2_result
            