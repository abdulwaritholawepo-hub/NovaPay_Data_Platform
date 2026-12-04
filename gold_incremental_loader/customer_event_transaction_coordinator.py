from sqlalchemy import text
from gold_incremental_loader.customer_checkpoint_advancement import CheckpointConflictError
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

    with analytics_engine.begin() as conn:      
        
        last_event_sequence = conn.execute(text("""
            select last_event_sequence
            from gold.customer_incremental_checkpoint with (UPDLOCK,HOLDLOCK)
            where customer_id = :customer_id
        """), {"customer_id": customer_id}).scalar_one_or_none()
        if last_event_sequence is None:
            raise ValueError("last event sequence can not be None")
        else:
            if last_event_sequence != expected_sequence:
                raise CheckpointConflictError(
                    f"Checkpoint conflict for customer_id {customer_id}: "
                    f"expected sequence {expected_sequence}, "
                    f"but found {last_event_sequence}."
                )
            